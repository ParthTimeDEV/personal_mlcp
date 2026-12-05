"""Official channels: information about a company from places that publish it for reuse.

Used by the blocked-sites pipeline and the company scout. Two channels:
    SEC EDGAR   8-K filings of US-listed companies (official JSON API, no key, declared User-Agent required)
    GDELT       news mentions (official DOC 2.0 API): title, link, domain and date only

Every request goes through the Compliance Gate (robots.txt, delay, identified agent, stop on 429/503).
Nothing is fetched beyond these two APIs: filing documents and news articles are linked, never downloaded,
so no third-party article is read here. A refused site is never contacted: links pointing at it are dropped.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import yaml
from dateutil.relativedelta import relativedelta
from pydantic import BaseModel, Field

from atlas.compliance import ComplianceGate
from atlas.scout.discover import BudgetExhausted, GatedFetcher, RateLimited, probe_source, registered_domain
from atlas.scout.fallback import forbidden_reason

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = "config/official_channels.yaml"
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_DELAY = 6.0  # GDELT asks for at most one request every 5 seconds

# What the item numbers of an 8-K mean (SEC Form 8-K). Exhibits (9.01) say nothing on their own.
SEC_ITEMS = {
    "1.01": "entered into a material agreement", "1.02": "ended a material agreement",
    "2.01": "completed an acquisition or disposal of assets", "2.02": "reported financial results",
    "2.03": "took on a material financial obligation", "2.05": "announced restructuring costs",
    "5.02": "reported a change of directors or officers", "5.07": "reported shareholder vote results",
    "7.01": "made an investor disclosure", "8.01": "reported another material event",
}


class ChannelHit(BaseModel):
    channel: str  # "sec_edgar" | "gdelt"
    company: str
    title: str
    url: str
    date: Optional[str] = None  # ISO date from the channel; never guessed
    domain: str = ""
    label: str = "mention"  # "fact" for a regulatory filing, "mention" for a news link


class ChannelResult(BaseModel):
    channel: str
    company: str
    status: str  # "ok", "no_results", or a plain-words reason it gave nothing
    hits: list[ChannelHit] = Field(default_factory=list)


def load_tickers(path: str = CONFIG_PATH) -> dict[str, str]:
    """Company name -> US stock ticker, for the companies that have one."""
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not p.exists():
        return {}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return {str(k): str(v).upper() for k, v in (data.get("sec_tickers") or {}).items() if v}


def _get_json(url: str, gate: ComplianceGate, delay: Optional[float] = None) -> tuple[Optional[object], str]:
    """(parsed JSON, "ok") or (None, plain-words reason)."""
    probe = probe_source(url, registered_domain(url), "government")
    if delay:
        probe = probe.model_copy(update={"crawl_delay": delay})
    fetcher = GatedFetcher(gate, probe, budget=3)
    try:
        page = fetcher.get(url)
    except RateLimited as exc:
        return None, f"stopped: the service asked us to slow down ({exc})"
    except BudgetExhausted:
        return None, "request budget used up"
    if page is None:
        return None, f"not fetched: {fetcher.refusal}"
    if page.status != 200:
        return None, f"HTTP {page.status}"
    try:
        return json.loads(page.body), "ok"
    except ValueError:
        text = page.body[:120].decode("utf-8", "replace").strip()
        return None, f"unreadable answer: {text}"


def sec_filings(company: str, ticker: Optional[str], gate: ComplianceGate, months: int = 12,
                limit: int = 10, today: Optional[date] = None) -> ChannelResult:
    """Recent 8-K filings of a US-listed company. Each hit is a fact stated by the filing's own item numbers."""
    result = ChannelResult(channel="sec_edgar", company=company, status="no_results")
    if not ticker:
        result.status = "skipped: no US stock ticker on file for this company"
        return result
    tickers, status = _get_json(SEC_TICKERS_URL, gate)
    if not isinstance(tickers, dict):
        result.status = status
        return result
    entry = next((v for v in tickers.values() if str(v.get("ticker", "")).upper() == ticker.upper()), None)
    if entry is None:
        result.status = f"skipped: ticker {ticker} is not in the SEC list"
        return result
    cik = int(entry["cik_str"])
    data, status = _get_json(SEC_SUBMISSIONS_URL.format(cik=cik), gate)
    if not isinstance(data, dict):
        result.status = status
        return result
    recent = (data.get("filings") or {}).get("recent") or {}
    name = data.get("name") or entry.get("title") or company
    oldest = ((today or date.today()) - relativedelta(months=months)).isoformat()
    rows = zip(recent.get("form", []), recent.get("filingDate", []), recent.get("items", []),
               recent.get("accessionNumber", []), recent.get("primaryDocument", []))
    for form, filed, items, accession, document in rows:
        if form != "8-K" or not filed or filed < oldest:
            continue
        meaning = [SEC_ITEMS[i.strip()] for i in str(items).split(",") if i.strip() in SEC_ITEMS]
        what = "; ".join(meaning) if meaning else f"items {items}"
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{str(accession).replace('-', '')}/{document}"
        result.hits.append(ChannelHit(channel="sec_edgar", company=company, title=f"{name} {what} (8-K, filed {filed})",
                                      url=url, date=filed, domain="sec.gov", label="fact"))
        if len(result.hits) >= limit:
            break
    if result.hits:
        result.status = "ok"
    return result


def _gdelt_date(value: str) -> Optional[str]:
    try:
        return datetime.strptime(value[:8], "%Y%m%d").date().isoformat()
    except (ValueError, TypeError):
        return None


def gdelt_mentions(company: str, gate: ComplianceGate, months: int = 3, limit: int = 15,
                   refused_hosts: Optional[list[str]] = None) -> ChannelResult:
    """English news links that name the company. Metadata only: the articles are not opened."""
    result = ChannelResult(channel="gdelt", company=company, status="no_results")
    query = quote(f'"{company}" sourcelang:english')
    url = (f"{GDELT_URL}?query={query}&mode=artlist&format=json&sort=datedesc"
           f"&maxrecords={min(max(limit * 3, 10), 75)}&timespan={months}months")
    data, status = _get_json(url, gate, delay=GDELT_DELAY)
    if data is None:
        result.status = status
        return result
    seen: set[str] = set()
    for article in (data.get("articles") if isinstance(data, dict) else None) or []:
        link, title = (article.get("url") or "").strip(), (article.get("title") or "").strip()
        if not link.startswith(("http://", "https://")) or not title or title.lower() in seen:
            continue
        if forbidden_reason(link, refused_hosts or []):
            continue
        seen.add(title.lower())
        result.hits.append(ChannelHit(channel="gdelt", company=company, title=title[:200], url=link,
                                      date=_gdelt_date(article.get("seendate") or ""),
                                      domain=article.get("domain") or registered_domain(link)))
        if len(result.hits) >= limit:
            break
    if result.hits:
        result.status = "ok"
    return result
