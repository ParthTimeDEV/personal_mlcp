"""Scout one company: give a name, get everything the allowed channels know about it.

    python -m atlas.company_scout "Ingersoll Rand" [--runs 5] [--no-network] [--no-profile] [--report pdf|pptx|both]

1. Items from the latest runs that name the company (any of its spellings), de-duplicated, minus the ones the
   team marked Not important.
2. Official channels (atlas.channels): SEC 8-K filings become facts; GDELT news mentions are listed as links.
3. The company's own website (atlas.profile) for role contacts, logo and images, unless the register refuses it.
4. Validation and one company profile; optionally the one-page company report.
Nothing the register refuses is contacted. Output: companies/scout/<company_id>.json in the Volume.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from typing import Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from atlas.channels import ChannelResult, gdelt_mentions, load_tickers, sec_filings
from atlas.clean import load_aliases, match_company
from atlas.companies import attach_profile, build_index, company_id
from atlas.compliance import ComplianceGate
from atlas.models import (
    CompanyIndex, CompanyProfile, Item, OutputEnvelope, ScoutSettings, Source, WatchEntry, make_fingerprint,
    make_item_id, new_run_id, utc_now_iso,
)
from atlas.profile import ProfileResult, fetch_profile, load_company_sites, register_refusal
from atlas.validate import CONTACT_CRITERIA, ITEM_CRITERIA
from atlas.scout.fallback import find_matches
from atlas.scout.stories import build_stories

SEC_EVENTS = {"completed an acquisition or disposal": "acquisition", "change of directors or officers": "appointment",
              "entered into a material agreement": "partnership"}


class ScoutResult(BaseModel):
    company: str
    company_id: str
    scout_id: str
    generated_at: str
    profile: CompanyProfile
    items: list[Item] = Field(default_factory=list)
    mentions: ChannelResult
    filings: ChannelResult
    own_site_refused: Optional[str] = None
    notes: list[str] = Field(default_factory=list)


def watch_entry(name: str, settings: ScoutSettings, aliases: dict[str, str]) -> WatchEntry:
    """The canonical company and every spelling we know for it (alias table plus watchlist)."""
    canonical = match_company(name, aliases) or name.strip()
    spellings = {name.strip(), canonical}
    for entry in settings.watchlist:
        if match_company(entry.name, aliases) == canonical:
            spellings.update([entry.name, *entry.aliases])
    return WatchEntry(name=canonical, aliases=sorted(s for s in spellings if s != canonical and len(s) > 2))


def items_about(entry: WatchEntry, envelopes: list[OutputEnvelope], decisions: dict[str, str]) -> list[Item]:
    """Items of the given runs (newest first) that name the company; one per link; denied ones left out."""
    found: dict[str, Item] = {}
    for envelope in envelopes:
        for item in envelope.items:
            if item.source_url in found or decisions.get(item.id) == "denied":
                continue
            if (item.company or "").casefold() == entry.name.casefold() or find_matches(item, [entry]):
                found[item.source_url] = item
    return list(found.values())


def filing_item(company: str, hit) -> Item:
    """An SEC filing as an evidence record: the fact is the filing's own item description; the link proves it."""
    event = next((kind for phrase, kind in SEC_EVENTS.items() if phrase in hit.title), "other")
    return Item(
        id=make_item_id(hit.url), source_id="sec_edgar", source_name="SEC EDGAR", source_type="government",
        source_url=hit.url, licence_note="SEC EDGAR public filing; facts and links only", collected_at=utc_now_iso(),
        published_at=hit.date, title=hit.title[:200], company=company, event_type=event, key_facts=[hit.title[:200]],
        label="fact", page_fingerprint=make_fingerprint(hit.url), region="US", company_method="alias_list",
        company_confidence="high",
    )


def website_for(entry: WatchEntry, sites: dict[str, str], aliases: dict[str, str]) -> Optional[str]:
    for name, url in sites.items():
        if (match_company(name, aliases) or name).casefold() == entry.name.casefold():
            return url
    return None


def scout_company(name: str, envelopes: list[OutputEnvelope], settings: ScoutSettings, register: list[Source],
                  gate: Optional[ComplianceGate], decisions: Optional[dict[str, str]] = None, network: bool = True,
                  profile: bool = True, tickers: Optional[dict[str, str]] = None,
                  today: Optional[date] = None) -> tuple[ScoutResult, Optional[ProfileResult]]:
    if not name or not name.strip():
        raise ValueError("a company name is needed")
    aliases = load_aliases()
    entry = watch_entry(name, settings, aliases)
    cid = company_id(entry.name)
    tickers = load_tickers() if tickers is None else tickers
    decisions = decisions or {}
    notes: list[str] = []
    items = [i.model_copy(update={"company": entry.name}) for i in items_about(entry, envelopes, decisions)]
    notes.append(f"{len(items)} item(s) from {len(envelopes)} run(s) name {entry.name}")

    sites = load_company_sites(register)
    website = website_for(entry, sites, aliases)
    refused = register_refusal(website, register) if website else None
    if refused is None:  # a refused source for this company counts even when no website is on file
        for s in register:
            if (s.status != "proposed" and s.status != "approved") or s.vetting_status != "working":
                if re.search(rf"(?<!\w){re.escape(entry.name)}(?!\w)", s.name, re.IGNORECASE):
                    refused = f"{s.source_id}: {s.vetting_status}"
                    website = website or s.url

    filings = ChannelResult(channel="sec_edgar", company=entry.name, status="skipped: --no-network")
    mentions = ChannelResult(channel="gdelt", company=entry.name, status="skipped: --no-network")
    if network and gate is not None:
        hosts = [(urlsplit(s.url).hostname or "").removeprefix("www.") for s in register
                 if s.vetting_status != "working" or s.status == "blocked"]
        filings = sec_filings(entry.name, tickers.get(entry.name), gate, today=today)
        mentions = gdelt_mentions(entry.name, gate, refused_hosts=hosts)
    notes.append(f"SEC EDGAR: {filings.status} ({len(filings.hits)})")
    notes.append(f"GDELT: {mentions.status} ({len(mentions.hits)})")
    known = {i.source_url for i in items}
    items += [filing_item(entry.name, h) for h in filings.hits if h.url not in known]

    items, stories = build_stories(items)
    run_id = new_run_id()
    envelope = OutputEnvelope(run_id=run_id, generated_at=utc_now_iso(), sources=[], items=items, stories=stories)
    index, items = build_index(envelope, decisions)
    company = next((p for p in index.companies if p.company_id == cid), None) \
        or CompanyProfile(company_id=cid, name=entry.name)

    read: Optional[ProfileResult] = None
    if refused:
        company = company.model_copy(update={
            "website": website, "profile_status": f"not read: the source register refuses this website ({refused})"})
    elif not website:
        company = company.model_copy(update={
            "profile_status": "not read: no website on file (add it to config/companies.yaml)"})
    elif profile and network and gate is not None:
        read = fetch_profile(entry.name, website, gate, register)
        company = attach_profile(company, read, None)
    else:
        company = company.model_copy(update={"website": website, "profile_status": "not read: skipped"})
    notes.append(f"own website: {company.profile_status}")

    return ScoutResult(company=entry.name, company_id=cid, scout_id=run_id, generated_at=utc_now_iso(),
                       profile=company, items=items, mentions=mentions, filings=filings,
                       own_site_refused=refused, notes=notes), read


def result_path(cid: str) -> str:
    return f"companies/scout/{cid}.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atlas.company_scout")
    parser.add_argument("company", help="company name, any spelling")
    parser.add_argument("--runs", type=int, default=5, help="how many of the latest runs to search")
    parser.add_argument("--no-network", action="store_true", help="use stored runs only")
    parser.add_argument("--no-profile", action="store_true", help="do not read the company's own website")
    parser.add_argument("--report", choices=["pdf", "pptx", "both"], help="build the one-page company report")
    args = parser.parse_args(argv)

    from atlas import review, storage
    from atlas.compliance import load_register
    from atlas.scout.settings_store import load_settings
    from atlas.storage_check import _local_files

    before = _local_files()
    names = sorted((n for n in storage.list_dir("output") if n.startswith("poc_")), reverse=True)[: args.runs]
    envelopes = [OutputEnvelope.model_validate(storage.read_json(f"output/{n}")) for n in names]
    register = load_register()
    gate = None if args.no_network else ComplianceGate(register)
    print(f"Scouting '{args.company}' in {len(envelopes)} run(s) and the allowed channels...", flush=True)
    result, read = scout_company(args.company, envelopes, load_settings(), register, gate,
                                 review.load_fact_decisions(), network=not args.no_network,
                                 profile=not args.no_profile)
    logo_bytes = None
    if read is not None and read.logo_bytes:
        from atlas.companies import LOGO_EXT
        path = f"companies/{result.scout_id}/{result.company_id}/logo.{LOGO_EXT.get(read.logo_type or '', 'img')}"
        storage.write_bytes(path, read.logo_bytes)
        logo_bytes = path
        result.profile = attach_profile(result.profile, read, path)
    storage.write_json(result_path(result.company_id), result.model_dump(mode="json"))

    for note in result.notes:
        print("  " + note)
    confirmed = sum(1 for i in result.items if i.validation and i.validation.status == "confirmed")
    print(f"\n{result.company}: {len(result.items)} fact record(s), {confirmed} confirmed, "
          f"{len(result.profile.contacts)} contact(s), logo {'stored' if logo_bytes else 'not stored'}")
    for i in result.items[:6]:
        print(f"  [{i.validation.status}] {i.published_at or 'no date'}  {(i.key_facts or [i.title])[0][:110]}")
    for hit in result.mentions.hits[:5]:
        print(f"  mention: {hit.date}  {hit.title[:90]}  ({hit.domain})")
    print(f"Written to Databricks: {result_path(result.company_id)}")

    if args.report:
        from atlas.report.company_report import write_company_report
        index = CompanyIndex(run_id=result.scout_id, generated_at=result.generated_at, companies=[result.profile],
                             criteria=ITEM_CRITERIA + CONTACT_CRITERIA)
        for fmt in (["pdf", "pptx"] if args.report == "both" else [args.report]):
            print("  report:", write_company_report(result.scout_id, result.company_id, fmt, index=index,
                                                     items=result.items))
    new_local = sorted(_local_files() - before)
    print(f"local data check: {'PASS' if not new_local else 'FAIL ' + str(new_local)}")
    return 0 if not new_local else 1


if __name__ == "__main__":
    sys.exit(main())
