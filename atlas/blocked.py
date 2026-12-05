"""The blocked-website pipeline (B).

For a company whose own website refuses us we never open that website, its archive, its cache or a proxy of it. Instead we ask the
search service what other websites say about the company, check each result website with the access check, read the ones we may read,
and keep only the headline and link of the rest. Copies of one story are merged, every story shows where it came from, and a person
marks it Correct or Wrong.

    python -m atlas.blocked [--run-id ID] [--company NAME] [--search-again] [--no-search]

    group  meaning
    A      the owner says no (robots.txt or terms)
    B      bot wall (403) or we were refused from our first request
    C      rate limited (429 or 503)
    D      technical failure
    E      login or paywall

Output: blocked/<run_id>/<company_id>.json in the Volume (the shape in parent4.md 6.4). Nothing is written to the laptop.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import date
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

import yaml
from rapidfuzz import fuzz, utils

from atlas.channels import ChannelHit, load_tickers, sec_filings
from atlas.clean import normalise_url
from atlas.compliance import ComplianceGate
from atlas.models import (
    BlockedReport, BlockedStory, GatheredFrom, Item, RunLog, ScoutSettings, SearchResult, Source, WatchEntry,
    make_fingerprint, make_item_id, utc_now_iso,
)
from atlas.scout.fallback import _GuardedGate, find_matches, forbidden_reason
from atlas.scout.stories import build_stories

ROOT = Path(__file__).resolve().parent.parent
SITE_PRIORITY = "config/site_priority.yaml"
COPY_SIMILARITY = 90  # token_set_ratio of title plus first fact: at or above this, two items are copies of one story

GROUP_NAMES = {
    "A": "The owner refuses automated access", "B": "A bot wall blocks us", "C": "We were rate limited",
    "D": "Technical failure", "E": "Content behind a login or paywall",
}
NEXT_STEP = {
    "A": "Gather coverage from other websites we may read. Re-check the site's terms next month.",
    "B": "Do not retry or disguise the client. Gather coverage from other websites.",
    "C": "Try again on the next scheduled run with a longer delay, never within the same run.",
    "D": "Try again on the next run; if it keeps failing, fix the fetch (only where robots.txt and terms allow).",
    "E": "Use it only under a licence. Gather coverage from other websites.",
}
SOCIAL_DOMAINS = {
    "linkedin.com", "facebook.com", "x.com", "twitter.com", "instagram.com", "youtube.com", "tiktok.com", "reddit.com",
    "pinterest.com", "threads.net", "t.me", "whatsapp.com",
}
MAX_HEADLINE_CHARS = 200


# ---------- classification (kept from the first version) ----------

def classify(source: Source, reasons: list[str]) -> str:
    """The strictest matching group wins: A, then E, B, C, and D for everything else."""
    codes = " ".join(reasons).lower()
    notes = source.notes.lower()
    if (source.terms_status == "forbids_automation" or "terms_forbid" in codes
            or "robots_disallow" in codes or source.robots_status == "disallowed"):
        return "A"
    if re.search(r"http_40[12]\b", codes) or re.search(r"\b(paywall|log-?in required|subscribers only)\b", notes):
        return "E"
    if "http_403" in codes or re.search(r"\b403\b", notes):
        return "B"
    if source.status == "needs_permission" and source.vetting_status != "working":
        return "B"  # refused from our very first request (even with a 429) and recorded as needing permission
    if re.search(r"rate_limited|http_429|http_503", codes) or re.search(r"\b429\b", notes):
        return "C"
    if "status_blocked" in codes and source.vetting_status == "blocked":
        return "A"
    return "D"


def company_of(source: Source, watchlist: list[WatchEntry]) -> Optional[str]:
    """The company a blocked competitor source (or a watched company) is about; None for publishers."""
    for entry in watchlist:
        for term in [entry.name, *entry.aliases]:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", source.name, re.IGNORECASE):
                return entry.name
    if source.type != "competitor":
        return None
    from atlas.extract import company_from_source_name
    return company_from_source_name(source.name)


def blocked_sources(register: list[Source], log: Optional[RunLog]) -> list[tuple[Source, list[str]]]:
    """Every source that was not read: refused on its record, refused by the gate, or stopped with nothing."""
    reasons: dict[str, list[str]] = {}
    for s in register:
        why = []
        if s.status in ("blocked", "needs_permission"):
            why.append(f"status_{s.status}")
        if s.vetting_status != "working":
            why.append(f"vetting_{s.vetting_status}")
        if s.terms_status == "forbids_automation":
            why.append("terms_forbid_automation")
        if why:
            reasons[s.source_id] = why
    if log is not None:
        for d in log.gate_decisions:
            if not d.allowed:
                reasons.setdefault(d.source_id, []).extend(d.reasons)
        for r in log.refusals:
            nothing = log.counts.get(r.source_id, {}).get("collected", 0) == 0
            if r.reason == "rate_limited_stop" or (nothing and r.source_id in log.counts):
                reasons.setdefault(r.source_id, []).append(r.reason)
    return [(s, list(dict.fromkeys(reasons[s.source_id]))) for s in register if s.source_id in reasons]


# ---------- small helpers ----------

def company_id_of(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "company"


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _same_or_sub(host: str, base: str) -> bool:
    return bool(base) and (host == base or host.endswith("." + base))


def load_drop_domains(path: str = SITE_PRIORITY) -> Optional[dict]:
    """The drop list in config/site_priority.yaml (Ragini's file, the same one "Find more sources" uses): the whole file as a dict,
    or None when it does not exist (the caller says so in the report's notes)."""
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not p.exists():
        return None
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def make_dropper(drop) -> Callable[[str, str], bool]:
    """(host, title) -> True for a website we never read. `drop` is the site_priority rules dict, a plain set of domains, or None."""
    if drop is None:
        return lambda host, title: False
    if isinstance(drop, (set, frozenset)):
        return lambda host, title: host in drop
    from atlas.scout.discover import registered_domain
    from atlas.scout.find_sources import is_dropped
    return lambda host, title: is_dropped(registered_domain(host), [title], drop)


def search_failure(exc: Exception) -> Optional[str]:
    """'budget' or 'unavailable' for the search layer's own errors (by name, so this file needs no import of it), else None."""
    name = type(exc).__name__
    return {"SearchBudgetExceeded": "budget", "SearchUnavailable": "unavailable"}.get(name)


def _default_reader(source: Source, url: str, gate) -> Optional["object"]:
    """Read one page through the normal collector's polite fetch (gate check, delay, redirects re-checked)."""
    from atlas import collect as col
    from atlas.models import FetchedPage

    try:
        resp = col._fetch(source, url, gate, gate.client, [])
    except col._RateLimited:
        return None
    if resp is None or "html" not in resp.content_type:
        return None
    return FetchedPage(source_id=source.source_id, url=url, final_url=resp.url, status_code=resp.status,
                       html=col._decode(resp.body, resp.content_type), via="html")


def _probe(url: str, today: date) -> Source:
    domain = _host(url)
    return Source(source_id=f"found_{hashlib.sha1(domain.encode()).hexdigest()[:10]}", name=domain, url=url, type="trade_news",
                  access_method="html", robots_status="unknown", terms_status="unknown", vetting_status="working",
                  status="proposed", review_date=today)


def why_not_read(verdict) -> str:
    """The plain reason a website was not read, in the vocabulary of the report."""
    if verdict.robots == "disallowed":
        return "robots"
    if verdict.terms in ("forbids_automation", "no_terms_page"):
        return verdict.terms
    return "error"


def _blocked_reason(source: Source, reasons: list[str]) -> str:
    """Why the blocked website itself was not read, in the report's vocabulary."""
    codes = " ".join(reasons).lower()
    if source.terms_status == "forbids_automation" or "terms_forbid" in codes:
        return "forbids_automation"
    if "robots" in codes or source.robots_status == "disallowed":
        return "robots"
    return "error"


def _mention_probe(result: SearchResult, company: str) -> Item:
    """A throwaway Item so the existing whole-word matcher can look at a search result's title and description."""
    text = result.title.strip()[:MAX_HEADLINE_CHARS]
    return Item(id="probe", source_id="probe", source_name="probe", source_type="trade_news", source_url=result.url, licence_note="",
                collected_at="", title=text, key_facts=[(result.description or "")[:MAX_HEADLINE_CHARS]], page_fingerprint="")


def probe_sources(items: list[Item], today: Optional[date] = None) -> dict[str, Source]:
    """The throwaway Source of every website a found item came from, by source id, so the filter can judge those items."""
    today = today or date.today()
    return {i.source_id: _probe(i.source_url, today) for i in items if i.source_id.startswith("found_")}


def source_summaries(result: dict, items_passed: dict[str, int]) -> list:
    """One row per company in the run's source list: kind 'fallback', standing in for the blocked source."""
    from atlas.models import SourceSummary
    rows = []
    for c in result["companies"]:
        sites = {g["domain"] for s in c["stories"] for g in s["gathered_from"]}
        rows.append(SourceSummary(
            source_id=f"blocked_{c['company_id']}", name=f"{c['company']} (gathered from other websites)", status="blocked",
            items_collected=sum(len(s["item_ids"]) for s in c["stories"]), items_passed=items_passed.get(c["company_id"], 0),
            note=f"gathered from {len(sites)} website(s); {c['company']}'s own website was not opened",
            kind="fallback", fallback_for=c["blocked_source_id"]))
    return rows


def _headline_only(result: SearchResult, company: str, source_id: str, blocked_original: Optional[str], now: str) -> Item:
    title = result.title.strip()[:MAX_HEADLINE_CHARS]
    return Item(
        id=make_item_id(result.url), source_id=f"found_{result.domain}", source_name=result.domain, source_type="trade_news",
        source_url=result.url, licence_note="Headline and link only; the page was not read", collected_at=now,
        published_at=(result.date_hint or None), title=title, company=company, key_facts=[], label="claim",
        page_fingerprint=make_fingerprint(title), via_fallback=True, fallback_for=source_id, watch_matches=[company],
        evidence_grade="headline_only", blocked_original_url=blocked_original)


def _official_item(hit: ChannelHit, company: str, source_id: str, now: str) -> Item:
    title = hit.title[:MAX_HEADLINE_CHARS]
    return Item(
        id=make_item_id(hit.url), source_id="sec_edgar", source_name="SEC EDGAR", source_type="government", source_url=hit.url,
        licence_note="Public filing; facts and links only", collected_at=now, published_at=hit.date, title=title, company=company,
        key_facts=[title], label="fact", page_fingerprint=make_fingerprint(title), via_fallback=True, fallback_for=source_id,
        watch_matches=[company], evidence_grade="official")


def _copy_key(item: Item) -> str:
    return " ".join([item.title or "", item.key_facts[0] if item.key_facts else ""])


def _copy_groups(items: list[Item]) -> list[list[Item]]:
    """Items that are copies of one another (same text on several websites) grouped together."""
    groups: list[list[Item]] = []
    for item in items:
        for group in groups:
            if fuzz.token_set_ratio(_copy_key(item), _copy_key(group[0]), processor=utils.default_process) >= COPY_SIMILARITY:
                group.append(item)
                break
        else:
            groups.append([item])
    return groups


def _grade(items: list[Item]) -> str:
    grades = {i.evidence_grade for i in items}
    return "official" if "official" in grades else "read" if "read" in grades else "headline_only"


# ---------- the pipeline ----------

def run_blocked(register: list[Source], items: list[Item], log: Optional[RunLog], settings: ScoutSettings,
                gate: ComplianceGate, client, access: Callable, run_id: str, *,
                collect: Optional[Callable] = None, extract: Optional[Callable] = None, sec: Optional[Callable] = None,
                search_again: bool = False, today: Optional[date] = None, only_company: Optional[str] = None,
                tickers: Optional[dict[str, str]] = None, drop_domains=None,
                reviews: Optional[dict[str, dict]] = None, no_search: bool = False) -> dict:
    """Gather coverage for every company whose own website refused us.

    client   search client (`.search(query, limit, purpose, use_saved)`), or None for "no search"
    access   callable (url, gate) -> AccessVerdict; decides whether a result website may be read
    collect  callable (probe_source, url, gate) -> FetchedPage | None   (default: the collector's polite single-page read)
    extract  callable (page, probe_source) -> Item                       (default: atlas.extract.extract_item)

    Returns {"run_id", "generated_at", "companies": [BlockedReport dicts], "publishers": [...], "items": [Item], "credits_used": int}.
    """
    today = today or date.today()
    now = utc_now_iso()
    if extract is None:
        from atlas.extract import extract_item as extract
    collect = collect or _default_reader
    sec = sec or sec_filings
    tickers = load_tickers() if tickers is None else tickers
    drop = load_drop_domains() if drop_domains is None else drop_domains
    reviews = reviews or {}

    by_company: dict[str, list[tuple[Source, list[str]]]] = {}
    publishers: list[dict] = []
    for source, why in blocked_sources(register, log):
        company = company_of(source, settings.watchlist)
        if company is None:
            publishers.append({"source_id": source.source_id, "name": source.name, "url": source.url,
                               "group": classify(source, why), "reasons": why,
                               "note": "A publisher, not one company's site: listed as blocked, not searched."})
            continue
        if only_company and company.casefold() != only_company.casefold():
            continue
        by_company.setdefault(company, []).append((source, why))

    all_items: list[Item] = []
    companies: list[dict] = []
    credits_total = 0
    stop_search = False
    for company, blocked_list in by_company.items():
        primary, primary_why = blocked_list[0]
        groups = sorted({classify(s, w) for s, w in blocked_list})
        blocked_hosts = sorted({h for s, _ in blocked_list for u in (s.url, s.feed_url) if u for h in [_host(u)] if h})
        notes: list[str] = []
        queries: list[str] = []
        credits = 0
        company_items: list[Item] = []
        # (title, url, domain, read?, item id, why_not_read) for every website that told us something
        trail: list[dict] = []
        guarded = _GuardedGate(gate, blocked_hosts, set())

        def entry_for(name: str) -> WatchEntry:
            return next((e for e in settings.watchlist if e.name == name), WatchEntry(name=name))

        if drop is None:
            notes.append(f"{SITE_PRIORITY} was not found, so the drop list of unwanted websites was not applied.")
        dropped = make_dropper(drop)

        # 1. official filings
        filings = sec(company, tickers.get(company), gate, today=today)
        for hit in filings.hits:
            company_items.append(_official_item(hit, company, primary.source_id, now))
        notes.append(f"SEC filings: {filings.status}" + (f" ({len(filings.hits)} found)" if filings.hits else ""))

        # 2. search other websites
        results: list[tuple[SearchResult, Optional[str]]] = []
        if no_search or client is None or not settings.search_enabled:
            why = "turned off in this run" if no_search else "no search client" if client is None else "search is switched off in the settings"
            notes.append(f"Search not run: {why}. Only official filings were gathered.")
        elif stop_search:
            notes.append("Search not run: the search service was unavailable or over budget earlier in this run.")
        else:
            seen_urls: set[str] = set()
            original_for_title: dict[str, str] = {}

            def do_search(query: str) -> list[SearchResult]:
                nonlocal credits, stop_search
                if stop_search:
                    return []
                try:
                    response = client.search(query, limit=10, purpose="blocked", use_saved=not search_again)
                except Exception as exc:
                    kind = search_failure(exc)
                    if kind is None:
                        raise
                    stop_search = True
                    notes.append("Search stopped: the credit limit would be passed." if kind == "budget"
                                 else f"Search stopped: the service is unavailable ({exc}).")
                    return []
                queries.append(query)
                credits += 0 if response.from_cache else response.credits_used
                return response.results

            first: list[SearchResult] = []
            for query in (f'"{company}" news', f'"{company}" announces', f'"{company}" press release'):
                first += do_search(query)

            def collect_results(batch: list[SearchResult]) -> None:
                for r in batch:
                    key = normalise_url(r.url)
                    if key in seen_urls:
                        continue
                    seen_urls.add(key)
                    results.append((r, None))

            headlines: list[SearchResult] = []
            for r in first:
                host = _host(r.url)
                if any(_same_or_sub(host, b) for b in blocked_hosts):
                    original_for_title.setdefault(r.title.strip().lower(), r.url)  # the blocked page itself: never opened
                    continue
                if dropped(host, r.title) or _same_or_sub(host, "web.archive.org"):
                    continue
                headlines.append(r)
            collect_results(first)
            for r in headlines[:settings.blocked_headlines_per_company]:
                collect_results(do_search(r.title))
            results = [(r, original_for_title.get(r.title.strip().lower())) for r, _ in results]
        credits_total += credits

        # 3. judge each result website, read the allowed ones
        pages_read = 0
        own_results: list[SearchResult] = []
        for r, original in results:
            host = _host(r.url)
            if any(_same_or_sub(host, b) for b in blocked_hosts):
                own_results.append(r)  # the blocked website's own page: never opened; only its title and link are kept (see below)
                continue
            if forbidden_reason(r.url, blocked_hosts):
                continue  # an archive, cache or proxy route to it
            if dropped(host, r.title):
                continue
            if any(_same_or_sub(host, s) for s in SOCIAL_DOMAINS):
                company_items.append(_headline_only(r, company, primary.source_id, original, now))
                trail.append({"title": r.title, "url": r.url, "domain": host, "item_id": company_items[-1].id,
                              "read": False, "why": "social_media"})
                continue
            if not find_matches(_mention_probe(r, company), [entry_for(company)]):
                continue  # the result does not even mention the company
            verdict = access(r.url, gate)
            if verdict.allowed and pages_read < settings.blocked_pages_per_company:
                probe = _probe(r.url, today)
                page = collect(probe, r.url, guarded)
                pages_read += 1
                if page is None:
                    company_items.append(_headline_only(r, company, primary.source_id, original, now))
                    trail.append({"title": r.title, "url": r.url, "domain": host, "item_id": company_items[-1].id,
                                  "read": False, "why": "error"})
                    continue
                try:
                    item = extract(page, probe)
                except Exception:
                    company_items.append(_headline_only(r, company, primary.source_id, original, now))
                    trail.append({"title": r.title, "url": r.url, "domain": host, "item_id": company_items[-1].id,
                                  "read": False, "why": "error"})
                    continue
                if not find_matches(item, [entry_for(company)]):
                    continue  # the page does not name the company: not about it
                item = item.model_copy(update={
                    "via_fallback": True, "fallback_for": primary.source_id, "watch_matches": [company],
                    "evidence_grade": "read", "blocked_original_url": original, "company": item.company or company})
                company_items.append(item)
                trail.append({"title": item.title or r.title, "url": r.url, "domain": host, "item_id": item.id, "read": True, "why": None})
            else:
                why = why_not_read(verdict)
                if verdict.allowed:
                    notes.append(f"Page limit reached ({settings.blocked_pages_per_company}); the rest are headline and link only.")
                company_items.append(_headline_only(r, company, primary.source_id, original, now))
                trail.append({"title": r.title, "url": r.url, "domain": host, "item_id": company_items[-1].id,
                              "read": False, "why": why})

        # 3b. Nothing official or read exists: show the headlines of the blocked website's own pages, as the search service
        # reported them (title and link only). The pages themselves were never opened.
        if own_results and not any(i.evidence_grade in ("official", "read") for i in company_items):
            reason = _blocked_reason(primary, primary_why)
            shown = 0
            for r in own_results:
                if shown >= settings.blocked_headlines_per_company or len(r.title.split()) < 3:
                    continue
                item = _headline_only(r, company, primary.source_id, r.url, now).model_copy(
                    update={"source_name": primary.name, "licence_note": "Headline and link only; the page was never opened"})
                company_items.append(item)
                trail.append({"title": r.title, "url": r.url, "domain": _host(r.url), "item_id": item.id, "read": False, "why": reason})
                shown += 1
            if shown:
                notes.append(f"No other website or filing covered this: {shown} headline(s) from {company}'s own website are shown as the "
                             "search service listed them. The website was not opened.")

        # 4. build stories; copies of one article (same text on several websites) always share one story
        company_items, clusters = build_stories(company_items)
        for group in _copy_groups(company_items):
            lead_story = group[0].story_id
            for member in group[1:]:
                member.story_id = lead_story
        trail_by_item = {t["item_id"]: t for t in trail}
        members_of: dict[str, list[Item]] = {}
        for item in company_items:
            members_of.setdefault(item.story_id, []).append(item)
        order = [c.story_id for c in clusters if c.story_id in members_of]
        order += [sid for sid in members_of if sid not in order]
        headlines = {c.story_id: c.headline for c in clusters}
        stories: list[BlockedStory] = []
        for story_id in order:
            members = sorted(members_of[story_id], key=lambda i: (i.published_at or "9999-99-99", i.id))
            copy_groups = _copy_groups(members)
            lead = members[0]
            domains = list(dict.fromkeys(_host(i.source_url) for i in members))
            gathered: list[GatheredFrom] = []
            for m in members:
                t = trail_by_item.get(m.id)
                readable = m.evidence_grade in ("official", "read")
                gathered.append(GatheredFrom(
                    name=m.source_name, url=m.source_url, domain=_host(m.source_url), read=readable,
                    item_id=m.id if readable else None, why_not_read=None if readable else (t or {}).get("why")))
            review = reviews.get(story_id)
            stories.append(BlockedStory(
                story_id=story_id, headline=lead.title or headlines.get(story_id) or "(no title)", headline_url=lead.source_url,
                grade=_grade(members), gathered_from=gathered, also_reported_by=[d for d in domains if d != _host(lead.source_url)],
                independent_sites=len(copy_groups), item_ids=[i.id for i in members],
                **({"review": review} if review else {})))
        if not stories:
            notes.append("No coverage found: the searches returned nothing we may use.")
        report = BlockedReport(
            company=company, company_id=company_id_of(company), blocked_source_id=primary.source_id,
            blocked_group=groups[0], original_url=primary.url, searched_at=now,
            queries=queries, credits_used=credits, notes=notes, stories=stories)
        companies.append(report.model_dump(mode="json"))
        all_items.extend(company_items)

    return {"run_id": run_id, "generated_at": now, "companies": companies, "publishers": publishers,
            "items": all_items, "credits_used": credits_total}


def report_path(run_id: str, company_id: str) -> str:
    return f"blocked/{run_id}/{company_id}.json"


def write_reports(result: dict, write: Callable[[str, object], None]) -> list[str]:
    """Write one file per company; returns the paths."""
    paths = []
    for report in result["companies"]:
        path = report_path(result["run_id"], report["company_id"])
        write(path, report)
        paths.append(path)
    return paths


def summary_lines(result: dict) -> list[str]:
    lines = []
    for c in result["companies"]:
        grades = [s["grade"] for s in c["stories"]]
        parts = ", ".join(f"{grades.count(g)} {g.replace('_', ' ')}" for g in ("official", "read", "headline_only") if grades.count(g))
        lines.append(f"Blocked: {c['company']} -> {len(grades)} stories" + (f" ({parts})" if parts else "") + f", {c['credits_used']} credits")
    return lines


# ---------- command line ----------

def _no_access(url, gate):
    raise RuntimeError("the access check is not available, so no search result can be judged")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atlas.blocked")
    parser.add_argument("--run-id", help="the run whose refusals and items to use (default: the latest)")
    parser.add_argument("--company", help="only this company")
    parser.add_argument("--search-again", action="store_true", help="search again instead of using saved results (uses credits)")
    parser.add_argument("--no-search", action="store_true", help="official filings and classification only; no search")
    parser.add_argument("--with-search", action="store_true",
                        help="search for this command only, even though search_enabled is off in the saved settings (uses credits)")
    args = parser.parse_args(argv)

    from atlas import storage
    from atlas.compliance import load_register
    from atlas.models import OutputEnvelope
    from atlas.review import load_blocked_reviews
    from atlas.scout.settings_store import load_settings
    from atlas.storage_check import _local_files

    before = _local_files()
    run_id = args.run_id
    if not run_id:
        runs = sorted(n[4:-5] for n in storage.list_dir("output") if n.startswith("poc_"))
        if not runs:
            print("No run found in output/. Run python -m atlas.run first.", file=sys.stderr)
            return 1
        run_id = runs[-1]
    envelope = OutputEnvelope.model_validate(storage.read_json(f"output/poc_{run_id}.json"))
    raw_log = storage.read_json_or_none(f"logs/{run_id}.json")
    log = RunLog.model_validate(raw_log) if raw_log else None
    settings = load_settings()
    if args.with_search:
        settings = settings.model_copy(update={"search_enabled": True})
    register = load_register()
    gate = ComplianceGate(register)

    client = None
    if settings.search_enabled and not args.no_search:
        try:
            from atlas.scout.search import SearchClient
            client = SearchClient(per_run_cap=settings.search_credits_per_run, per_month_cap=settings.search_credits_per_month)
        except ImportError:
            print("The search client (atlas/scout/search.py) is not in this copy of the repository yet.", file=sys.stderr)
    try:
        from atlas.scout.access import access_verdict as access
    except ImportError:
        access = None
    if client is not None and access is None:
        print("The access check (atlas/scout/access.py) is not in this copy of the repository yet; no search results can be judged.",
              file=sys.stderr)
        client = None

    print(f"Blocked-website pipeline for run {run_id}...", flush=True)
    result = run_blocked(register, envelope.items, log, settings, gate, client, access or _no_access, run_id,
                         search_again=args.search_again, only_company=args.company, reviews=load_blocked_reviews(),
                         no_search=args.no_search or client is None)
    for path in write_reports(result, storage.write_json):
        print("written:", path)
    for line in summary_lines(result):
        print(line)
    for p in result["publishers"]:
        print(f"Blocked publisher (not searched): {p['name']} (group {p['group']})")
    new_local = sorted(_local_files() - before)
    print(f"local data check: {'PASS' if not new_local else 'FAIL ' + str(new_local)}")
    return 0 if not new_local else 1


if __name__ == "__main__":
    sys.exit(main())
