"""The separate pipeline for blocked websites.

    python -m atlas.blocked [--run-id RUN_ID] [--no-network]

For every source that was not read it runs a small rule-based agent: observe why it was refused, pick the
allowed actions for that kind of refusal, carry them out, and record each step (the trace). No language model;
the rules are the plan. It follows docs/research_blocked_sites_and_agents.md.

    group  meaning                    allowed actions
    A      the owner says no          coverage elsewhere, official channels, permission request, monthly re-check
    B      bot wall (403)             coverage elsewhere, official channels, permission request, monthly re-check
    C      rate limited (429/503)     coverage elsewhere, retry on the next run (slower), monthly re-check
    D      technical failure          coverage elsewhere, retry on the next run, monthly re-check
    E      login or paywall           coverage elsewhere, official channels, licence / permission request

The refused site is never contacted again here: no proxies, archives, caches, CAPTCHA solving or disguise.
Output: blocked/<run_id>.json in the Volume. Nothing is written to the laptop.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from typing import Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from atlas.channels import ChannelResult, gdelt_mentions, load_tickers, sec_filings
from atlas.compliance import ComplianceGate
from atlas.models import Item, RunLog, ScoutSettings, Source, WatchEntry, utc_now_iso
from atlas.scout.fallback import find_matches

RECHECK_DAYS = 30
STOPPED = ("stopped",)  # cache key: channels that asked us to slow down in this run (never a company name)
GROUP_NAMES = {
    "A": "The owner refuses automated access", "B": "A bot wall blocks us", "C": "We were rate limited",
    "D": "Technical failure", "E": "Content behind a login or paywall",
}
NEXT_STEP = {
    "A": "Ask the owner for written permission. Until then use other allowed channels.",
    "B": "Do not retry or disguise the client. Ask for access, and use official channels.",
    "C": "Try again on the next scheduled run with a longer delay, never within the same run.",
    "D": "Try again on the next run; if it keeps failing, fix the fetch (only where robots.txt and terms allow).",
    "E": "Use it only under a licence. Ask whether Atlas Copco already holds one.",
}
OFFICIAL_GROUPS = {"A", "B", "E"}


class TraceStep(BaseModel):
    action: str
    outcome: str


class BlockedSource(BaseModel):
    source_id: str
    name: str
    url: str
    company: Optional[str] = None
    group: str
    group_name: str
    reasons: list[str] = Field(default_factory=list)
    next_step: str
    recheck_after: str
    retry_next_run: bool = False
    coverage: list[dict] = Field(default_factory=list)  # items from allowed sources that name the company
    channels: list[ChannelResult] = Field(default_factory=list)
    permission_request: Optional[str] = None
    trace: list[TraceStep] = Field(default_factory=list)


class BlockedReport(BaseModel):
    run_id: str
    generated_at: str
    sources: list[BlockedSource]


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


def permission_request(source: Source, user_agent: str, contact: str) -> str:
    """A short draft for the team to send. Nothing is sent by the program."""
    return (
        f"Subject: Permission to read the public news pages of {source.name}\n\n"
        "Hello,\n\n"
        "We are a student team at VIT Pune working on a market study for Atlas Copco. We would like to read your "
        f"public news pages ({source.url}) automatically.\n\n"
        f"Our program identifies itself as \"{user_agent}\", waits at least 3 seconds between requests, obeys "
        "robots.txt and stops if asked. It stores only short facts and a link back to your page, never your "
        "article text, and removes personal data.\n\n"
        "May we do this? If yes, please tell us which pages and how often.\n\n"
        f"Thank you,\nGroup 8, VIT Pune\n{contact}\n"
    )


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


def handle(source: Source, reasons: list[str], items: list[Item], settings: ScoutSettings,
           gate: ComplianceGate, contact: str, tickers: dict[str, str], refused_hosts: list[str],
           network: bool, cache: dict, today: date) -> BlockedSource:
    """One blocked source through the agent: classify, then every allowed action, each recorded."""
    group = classify(source, reasons)
    company = company_of(source, settings.watchlist)
    out = BlockedSource(
        source_id=source.source_id, name=source.name, url=source.url, company=company, group=group,
        group_name=GROUP_NAMES[group], reasons=reasons, next_step=NEXT_STEP[group],
        recheck_after=(today + timedelta(days=RECHECK_DAYS)).isoformat(), retry_next_run=group in ("C", "D"))
    step = lambda action, outcome: out.trace.append(TraceStep(action=action, outcome=outcome))  # noqa: E731
    step("classify", f"group {group}: {GROUP_NAMES[group]} ({', '.join(reasons)})")

    if company is None:
        step("coverage", "skipped: this is a publisher, not one company's site")
    else:
        entry = next((e for e in settings.watchlist if e.name == company), WatchEntry(name=company))
        out.coverage = [
            {"title": i.title, "url": i.source_url, "source": i.source_name, "date": i.published_at}
            for i in items if i.source_id != source.source_id and find_matches(i, [entry])
        ][:20]
        step("coverage", f"{len(out.coverage)} item(s) from allowed sources name {company}")

    if company and group in OFFICIAL_GROUPS:
        if not network:
            step("official channels", "skipped: --no-network")
        else:
            if company not in cache:
                results = []
                for channel, call in (
                    ("sec_edgar", lambda: sec_filings(company, tickers.get(company), gate, today=today)),
                    ("gdelt", lambda: gdelt_mentions(company, gate, refused_hosts=refused_hosts)),
                ):
                    if channel in cache.get(STOPPED, set()):  # it asked us to slow down: no more calls this run
                        results.append(ChannelResult(channel=channel, company=company,
                                                     status="skipped: the service asked us to slow down earlier in this run"))
                        continue
                    results.append(call())
                    if "slow down" in results[-1].status:
                        cache.setdefault(STOPPED, set()).add(channel)
                cache[company] = results
            out.channels = cache[company]
            for ch in out.channels:
                step(ch.channel, f"{ch.status}: {len(ch.hits)} result(s)")

    if group in OFFICIAL_GROUPS:
        out.permission_request = permission_request(source, gate.user_agent, contact)
        step("permission request", "draft written for the team to send; nothing was sent")
    if out.retry_next_run:
        step("retry", "marked for the next run; not retried now")
    step("re-check", f"check robots.txt and terms again after {out.recheck_after}")
    return out


def run_pipeline(register: list[Source], items: list[Item], log: Optional[RunLog], settings: ScoutSettings,
                 gate: ComplianceGate, contact: str, run_id: str, network: bool = True,
                 tickers: Optional[dict[str, str]] = None, today: Optional[date] = None) -> BlockedReport:
    today = today or date.today()
    tickers = load_tickers() if tickers is None else tickers
    targets = blocked_sources(register, log)
    refused_hosts = sorted({(urlsplit(s.url).hostname or "").removeprefix("www.") for s, _ in targets})
    cache: dict = {}  # one lookup per company, however many of its sources are blocked
    return BlockedReport(run_id=run_id, generated_at=utc_now_iso(), sources=[
        handle(s, why, items, settings, gate, contact, tickers, refused_hosts, network, cache, today)
        for s, why in targets
    ])


def report_path(run_id: str) -> str:
    return f"blocked/{run_id}.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atlas.blocked")
    parser.add_argument("--run-id", help="the run whose refusals and items to use (default: the latest)")
    parser.add_argument("--no-network", action="store_true", help="classify and draft only; call no official channel")
    args = parser.parse_args(argv)

    from atlas import storage
    from atlas.compliance import load_register
    from atlas.models import OutputEnvelope
    from atlas.scout.settings_store import load_settings
    from atlas.settings import get_settings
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
    register = load_register()
    gate = ComplianceGate(register)
    print(f"Blocked-sites pipeline for run {run_id}...", flush=True)
    report = run_pipeline(register, envelope.items, log, load_settings(), gate,
                          get_settings().contact_email, run_id, network=not args.no_network)
    storage.write_json(report_path(run_id), report.model_dump(mode="json"))
    for s in report.sources:
        hits = sum(len(c.hits) for c in s.channels)
        print(f"\n{s.source_id}  [group {s.group}: {s.group_name}]")
        for t in s.trace:
            print(f"    {t.action}: {t.outcome}")
        print(f"    next step: {s.next_step}  (coverage {len(s.coverage)}, official results {hits})")
    print(f"\n{len(report.sources)} blocked source(s). Written to Databricks: {report_path(run_id)}")
    new_local = sorted(_local_files() - before)
    print(f"local data check: {'PASS' if not new_local else 'FAIL ' + str(new_local)}")
    return 0 if not new_local else 1


if __name__ == "__main__":
    sys.exit(main())
