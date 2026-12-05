"""The access check (stage 4, task R2): "may we read this page?". Used by B (blocked websites) and C (find more sources).

Owner: Ragini. A page may be read only if ALL of these hold:
  1. it is not a social media website (no request is made for those, ever);
  2. robots.txt allows the URL (through the Compliance Gate);
  3. the website's own terms were found, read in full and do not forbid robots, scraping or automated access;
  4. the page is public (the homepage answers 200).
No terms page found means NOT allowed (terms = "no_terms_page"): headline and link only. At most 4 requests per new
website. A definite verdict is cached per website for 30 days in scout/access_cache.json. Nothing is guessed.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlsplit

from atlas.compliance import ComplianceGate
from atlas.models import AccessVerdict
from atlas.scout.discover import BudgetExhausted, GatedFetcher, RateLimited, probe_source, registered_domain
from atlas.scout.vet import read_terms

log = logging.getLogger("atlas.scout.access")

CACHE_PATH = "scout/access_cache.json"
CACHE_DAYS = 30
MAX_REQUESTS = 4  # homepage, then at most two terms pages (robots.txt is fetched by the gate once per website)

SOCIAL_LABELS = {"linkedin", "facebook", "fb", "twitter", "x", "instagram", "youtube", "youtu", "tiktok", "reddit"}


def is_social(domain: str) -> bool:
    return domain.split(".")[0] in SOCIAL_LABELS


def _stamp(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fresh(entry: Any, today: date) -> bool:
    try:
        checked = datetime.fromisoformat(entry["checked_at"].replace("Z", "+00:00")).date()
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    return today - checked < timedelta(days=CACHE_DAYS)


def _load_cache() -> dict:
    try:
        from atlas import storage
        data = storage.read_json_or_none(CACHE_PATH)
    except Exception as exc:  # no storage in this environment: the check still works, just uncached
        log.warning("access cache not read: %s", type(exc).__name__)
        return {}
    return data if isinstance(data, dict) else {}


def _save_cache(cache: dict) -> None:
    try:
        from atlas import storage
        storage.write_json(CACHE_PATH, cache)
    except Exception as exc:
        log.warning("access cache not saved: %s", type(exc).__name__)


def access_verdict(url: str, gate: ComplianceGate, cache: Optional[dict] = None, today: Optional[date] = None) -> AccessVerdict:
    today = today or datetime.now(timezone.utc).date()
    parts = urlsplit(url)
    domain = registered_domain(parts.hostname or "")
    checked_at = _stamp(today)

    def verdict(allowed: bool, robots: str, terms: str, reason: str) -> AccessVerdict:
        return AccessVerdict(url=url, domain=domain, allowed=allowed, robots=robots, terms=terms,
                             reason=reason, checked_at=checked_at)

    if parts.scheme not in ("http", "https") or not parts.hostname:
        return verdict(False, "unknown", "unknown", "not_a_web_address")
    if is_social(domain):
        return verdict(False, "unknown", "unknown", "social_media")  # never opened, no request

    evidence: Optional[str] = None  # the sentence that forbids automation, kept in the cache entry (200 characters at most)
    own_cache = cache is None
    store = _load_cache() if own_cache else cache
    entry = store.get(domain)
    if _fresh(entry, today):
        try:
            return AccessVerdict.model_validate({**entry, "url": url})
        except ValueError:
            pass  # a damaged entry is checked again

    home = f"{parts.scheme}://{parts.netloc}/"
    fetcher = GatedFetcher(gate, probe_source(home, domain), budget=MAX_REQUESTS)
    try:
        ok, why = fetcher.allowed(url)
        if not ok:
            robots = "disallowed" if why == "robots_disallow" else "unknown"
            result = verdict(False, robots, "unknown", "robots" if robots == "disallowed" else "error")
        else:
            status, _terms_url, quote = read_terms(home, fetcher)
            evidence = quote
            if status == "forbids_automation":
                result = verdict(False, "allowed", status, "forbids_automation")
            elif status == "no_terms_page":
                result = verdict(False, "allowed", status, "no_terms_page")
            elif status == "ok":
                result = verdict(True, "allowed", "ok", "ok")
            else:
                result = verdict(False, "allowed", "unknown", "error")
    except (RateLimited, BudgetExhausted) as exc:
        return verdict(False, "unknown", "unknown", "error")  # not cached: ask again later
    except Exception as exc:  # a broken page must not stop a run
        log.warning("access check for %s failed: %s", domain, type(exc).__name__)
        return verdict(False, "unknown", "unknown", "error")

    if result.reason != "error":
        store[domain] = {**result.model_dump(), **({"quote": evidence} if evidence else {})}
        if own_cache:
            _save_cache(store)
    return result
