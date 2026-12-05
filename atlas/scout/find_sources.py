"""C: "Find more sources" (stage 4, task R3).

Owner: Ragini. One button: run a few searches (results only, saved, credit-counted), drop websites we already know
and the kinds we never want, rank the rest by tier (config/site_priority.yaml), vet the best 6 with the normal vetter
(which uses the Compliance Gate: robots.txt, terms, 3 s between requests), and keep the best 2 or 3 that pass every
automatic rule. Nothing is added to the sources without a click: `add_to_sources` does that and is safe to repeat.

Writes scout/shortlist.json (the Shortlist shape) and scout/shortlist_candidates.json (the full vetted candidates, so
Add can store them). Nothing else, and nothing on local disk except through atlas.storage.
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

import yaml

from atlas.compliance import ComplianceGate
from atlas.models import Candidate, CandidateDecision, ScoutSettings, SearchResponse, Shortlist, ShortlistCandidate
from atlas.scout.discover import _region_for_domain, _type_for_link, make_candidate_id, registered_domain
from atlas.scout.search import SearchBudgetExceeded, SearchClient, SearchUnavailable
from atlas.scout.vet import vet_candidate

log = logging.getLogger("atlas.scout.find_sources")

ROOT = Path(__file__).resolve().parent.parent.parent
SHORTLIST_PATH = "scout/shortlist.json"
SHORTLIST_CANDIDATES_PATH = "scout/shortlist_candidates.json"
CANDIDATES_PATH = "scout/candidates.json"
DECISIONS_PATH = "scout/decisions.json"
VET_TOP = 6

TIER_TEXT = {1: "government or regulator", 2: "a competitor's own website", 3: "trade magazine",
             4: "business news or press-release service", 5: "other website"}


class _Store:
    def read_json_or_none(self, path: str) -> Any:
        from atlas import storage
        return storage.read_json_or_none(path)

    def write_json(self, path: str, obj: Any) -> None:
        from atlas import storage
        storage.write_json(path, obj)


def load_yaml(name: str) -> dict:
    with open(ROOT / "config" / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- the drop list and the tiers ----------

def is_dropped(domain: str, titles: list[str], rules: dict) -> bool:
    """True for the kinds we never suggest: by website, or when EVERY result from it has a drop-list title."""
    drop = rules.get("drop", {})
    if domain.split(".")[0] in set(drop.get("labels", [])):
        return True
    if any(domain == d or domain.endswith("." + d) for d in drop.get("domains", [])):
        return True
    if any(word in domain for word in drop.get("domain_contains", [])):
        return True
    patterns = drop.get("title_regex", [])
    return bool(titles) and all(any(re.search(p, t, re.I) for p in patterns) for t in titles)


def company_words(settings: ScoutSettings, register_names: list[str]) -> dict[str, str]:
    """Lower-case word -> company name, for watchlist companies and register competitors (first word, 4+ letters)."""
    words: dict[str, str] = {}
    for name in [e.name for e in settings.watchlist if e.kind == "company"] + register_names:
        first = re.sub(r"[^a-z0-9]", "", name.lower().split()[0]) if name.split() else ""
        if len(first) >= 4:
            words.setdefault(first, name)
    return words


def tier_of(domain: str, text: str, rules: dict, companies: dict[str, str]) -> int:
    t1, t2, t3 = rules.get("tier1", {}), rules.get("tier2", {}), rules.get("tier3", {})
    if any(domain.endswith(s) for s in t1.get("suffixes", [])) or any(s in domain for s in t1.get("domain_contains", [])):
        return 1
    label = domain.split(".")[0]
    if any(word in label for word in companies) or any(w in domain for w in t2.get("newsroom_words", [])):
        return 2
    if any(domain == d or domain.endswith("." + d) for d in rules.get("tier4", {}).get("domains", [])):
        return 4
    hay = f"{domain} {text}".lower()
    name_part = f"{domain} {text[:120]}".lower()  # the website name or the first title, not the whole page text
    if any(k in name_part for k in t3.get("kind_words", [])) and any(k in hay for k in t3.get("topic_words", [])):
        return 3
    return 5


# ---------- the pipeline ----------

def _queries(settings: ScoutSettings, queries: Optional[list[str]]) -> list[str]:
    pool = queries if queries is not None else load_yaml("search_queries.yaml").get("queries", [])
    return list(pool)[: settings.find_sources_queries]


def find_sources(settings: ScoutSettings, gate: ComplianceGate, client: SearchClient, known_domains: set[str],
                 max_valid: int = 3, *, queries: Optional[list[str]] = None, rules: Optional[dict] = None,
                 register_names: Optional[list[str]] = None, store: Any = None,
                 vet: Callable[[Candidate, ComplianceGate, ScoutSettings], Candidate] = vet_candidate) -> dict:
    store = store or _Store()
    rules = rules if rules is not None else load_yaml("site_priority.yaml")
    companies = company_words(settings, register_names or [])
    known = {d.lower() for d in known_domains}
    notes: list[str] = []
    ran: list[str] = []
    credits = 0

    # 1. search; collect result websites with how many queries returned them
    found: "OrderedDict[str, dict]" = OrderedDict()
    for q in _queries(settings, queries):
        try:
            res: SearchResponse = client.search(q, limit=10, purpose="find_sources")
        except (SearchBudgetExceeded, SearchUnavailable) as exc:
            notes.append(f"Stopped searching: {exc}")
            break
        ran.append(q)
        credits += res.credits_used
        for r in res.results:
            d = r.domain.lower()
            if not d or d in known:
                continue
            entry = found.setdefault(d, {"queries": set(), "results": [], "first": q})
            entry["queries"].add(q)
            entry["results"].append(r)

    # 2. drop the unwanted kinds, rank by tier then by how many queries returned the website
    ranked: list[tuple[int, int, int, str]] = []
    for order, (d, e) in enumerate(found.items()):
        titles = " ".join(r.title for r in e["results"])
        if is_dropped(d, [r.title for r in e["results"]], rules):
            continue
        text = f"{titles} {' '.join(r.description for r in e['results'])}"
        ranked.append((tier_of(d, text, rules, companies), -len(e["queries"]), order, d))
    ranked.sort()

    # 3. vet the best few and keep the usable ones
    chosen: list[ShortlistCandidate] = []
    vetted: dict[str, dict] = {}
    for tier, _neg, _order, d in ranked[:VET_TOP]:
        if len(chosen) >= max_valid:
            break
        e = found[d]
        first = e["results"][0]
        parts = urlsplit(first.url)
        home = f"{parts.scheme}://{parts.netloc}/"
        cand = Candidate(
            candidate_id=make_candidate_id(d), name=_name_for(d, e["results"]), url=home, domain=d,
            type_guess=_type_for_link(d), region=_region_for_domain(d), discovered_via="search_api",
            discovered_from=f"firecrawl: {e['first']}", access_method="html",
            notes=f"found by the search API for {e['first']!r}; not yet vetted")
        try:
            result = vet(cand, gate, settings)
        except Exception as exc:  # one broken website must not stop the button
            log.warning("vetting %s failed: %s", d, type(exc).__name__)
            continue
        if not result.usable:
            continue
        mentioned = sorted({name for w, name in companies.items()
                            for r in e["results"] if w in f"{r.title} {r.description}".lower()})
        why = TIER_TEXT[tier] + (f", mentions {_join(mentioned[:3])}" if mentioned else "")
        chosen.append(ShortlistCandidate(
            candidate_id=result.candidate_id, name=result.name, url=result.url, domain=d, tier=tier,
            why_wanted=why, access="allowed", trust_score=result.trust_score, sample_headline=first.title[:200]))
        vetted[result.candidate_id] = result.model_dump(mode="json")

    if not chosen:
        notes.append("No new website passed every check this time." if ran else "No search was made.")
    shortlist = Shortlist(generated_at=_now_iso(), queries=ran, credits_used=credits, candidates=chosen).model_dump(mode="json")
    shortlist["notes"] = notes
    store.write_json(SHORTLIST_PATH, shortlist)
    store.write_json(SHORTLIST_CANDIDATES_PATH, vetted)
    return shortlist


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _name_for(domain: str, results: list) -> str:
    """The website's name: the domain, because page titles name articles, not websites."""
    return domain


# ---------- Add ----------

def add_to_sources(candidate_id: str, decided_by: str, *, store: Any = None) -> None:
    """Store the candidate in scout/candidates.json and an `accepted` decision. Safe to call twice."""
    store = store or _Store()
    sidecar = store.read_json_or_none(SHORTLIST_CANDIDATES_PATH) or {}
    existing = store.read_json_or_none(CANDIDATES_PATH) or []
    if not isinstance(existing, list):
        raise ValueError("scout/candidates.json must hold a JSON list")
    if not any(isinstance(c, dict) and c.get("candidate_id") == candidate_id for c in existing):
        if candidate_id not in sidecar:
            raise KeyError(f"candidate {candidate_id} is not on the shortlist")
        existing.append(Candidate.model_validate(sidecar[candidate_id]).model_dump(mode="json"))
        store.write_json(CANDIDATES_PATH, existing)
    decisions = store.read_json_or_none(DECISIONS_PATH) or []
    kept = [d for d in decisions if isinstance(d, dict) and d.get("candidate_id") != candidate_id]
    kept.append(CandidateDecision(candidate_id=candidate_id, decision="accepted", decided_by=decided_by,
                                  note="added from Find more sources").model_dump(mode="json"))
    store.write_json(DECISIONS_PATH, kept)
