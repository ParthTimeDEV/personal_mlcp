"""The search layer (stage 4, task R1): one client for B (blocked websites) and C (find more sources).

Owner: Ragini. Results only: the request body is {"query", "limit"} and nothing else (no scraping, no proxy modes).
- Every answer is saved at search/<hash>.json and a repeat is served from it for 0 credits (use_saved=True).
- search/ledger.json counts credits per month. A call that would pass the per-run or per-month cap is refused
  with SearchBudgetExceeded before any request is made.
- At least 6.5 seconds between calls (free plan: 10 per minute). A 429 stops searching for the rest of the run:
  every later call raises SearchUnavailable. Nothing is retried inside a run.
- The key (FIRECRAWL_API_KEY) is read from .env only when a request is really needed; it is never printed, logged,
  put in an error message or saved. Storage, clock and sleep are parameters so tests run offline.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Protocol
from urllib.parse import urlsplit

import httpx

from atlas.models import SearchResponse, SearchResult
from atlas.scout import search_provider
from atlas.scout.discover import registered_domain

LEDGER_PATH = "search/ledger.json"
MIN_SECONDS_BETWEEN_CALLS = 6.5


class SearchBudgetExceeded(RuntimeError):
    """The call would pass the per-run or per-month credit cap."""


class SearchUnavailable(RuntimeError):
    """No key, or the service said 429 (or failed) earlier in this run."""


def credit_cost(limit: int) -> int:
    """2 credits per 10 results, rounded up (Firecrawl free plan)."""
    return 2 * max(1, math.ceil(limit / 10))


class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[dict]: ...


class FirecrawlProvider:
    """Firecrawl /v2/search, results only. Raises httpx errors; the client turns them into SearchUnavailable."""

    name = "firecrawl"

    def __init__(self, key: Optional[str] = None, http: Optional[httpx.Client] = None) -> None:
        self._key = key
        self._http = http

    def search(self, query: str, limit: int) -> list[dict]:
        key = self._key or search_provider.api_key()
        if not key:
            raise SearchUnavailable("FIRECRAWL_API_KEY is not set in .env")
        return search_provider.firecrawl_search(query, key, limit=limit, client=self._http)


class _Store:
    """atlas.storage, imported lazily so the module loads without Databricks settings."""

    def read_json_or_none(self, path: str) -> Any:
        from atlas import storage
        return storage.read_json_or_none(path)

    def write_json(self, path: str, obj: Any) -> None:
        from atlas import storage
        storage.write_json(path, obj)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def saved_path(provider: str, query: str, limit: int) -> str:
    digest = hashlib.sha256(f"{provider}|{query}|{limit}".encode("utf-8")).hexdigest()[:16]
    return f"search/{digest}.json"


class SearchClient:
    def __init__(self, provider: str | SearchProvider = "firecrawl", per_run_cap: int = 40, per_month_cap: int = 900,
                 http: Optional[httpx.Client] = None, *, store: Any = None, key: Optional[str] = None,
                 now: Callable[[], datetime] = _now, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 min_seconds_between_calls: float = MIN_SECONDS_BETWEEN_CALLS) -> None:
        if isinstance(provider, str):
            if provider != "firecrawl":
                raise ValueError(f"unknown search provider: {provider}")
            self._provider: SearchProvider = FirecrawlProvider(key=key, http=http)
            self.provider_name = provider
        else:
            self._provider = provider
            self.provider_name = getattr(provider, "name", type(provider).__name__.lower())
        self.per_run_cap = per_run_cap
        self.per_month_cap = per_month_cap
        self._store = store or _Store()
        self._now, self._sleep, self._clock = now, sleep, clock
        self._gap = min_seconds_between_calls
        self._run_credits = 0
        self._last_call: Optional[float] = None
        self._stopped = False  # set by a 429 or a failure: no more searching in this run

    # ----- ledger -----
    def _month(self) -> str:
        return self._now().strftime("%Y-%m")

    def _ledger(self) -> dict:
        data = self._store.read_json_or_none(LEDGER_PATH)
        if not isinstance(data, dict) or data.get("month") != self._month():
            return {"month": self._month(), "credits_used": 0, "calls": []}
        data.setdefault("credits_used", 0)
        data.setdefault("calls", [])
        return data

    def credits_used_this_run(self) -> int:
        return self._run_credits

    def credits_used_this_month(self) -> int:
        return int(self._ledger()["credits_used"])

    def credits_left_this_month(self) -> int:
        return max(0, self.per_month_cap - self.credits_used_this_month())

    def estimate(self, queries: int, limit: int = 10) -> int:
        """Credits that `queries` searches would cost, for showing the cost before a click."""
        return queries * credit_cost(limit)

    # ----- search -----
    def search(self, query: str, limit: int = 10, purpose: str = "blocked", use_saved: bool = True) -> SearchResponse:
        path = saved_path(self.provider_name, query, limit)
        if use_saved:
            old = self._store.read_json_or_none(path)
            if isinstance(old, dict):
                try:
                    return SearchResponse.model_validate({**old, "from_cache": True, "credits_used": 0})
                except ValueError:
                    pass  # a damaged saved file is ignored, not trusted
        if self._stopped:
            raise SearchUnavailable("search was stopped earlier in this run (the service refused or failed)")
        cost = credit_cost(limit)
        ledger = self._ledger()
        if self._run_credits + cost > self.per_run_cap:
            raise SearchBudgetExceeded(f"this search costs {cost} credits and would pass the per-run cap of {self.per_run_cap}")
        if ledger["credits_used"] + cost > self.per_month_cap:
            raise SearchBudgetExceeded(f"this search costs {cost} credits and would pass the monthly cap of {self.per_month_cap}")

        if self._last_call is not None:
            wait = self._gap - (self._clock() - self._last_call)
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._clock()
        try:
            raw = self._provider.search(query, limit)
        except SearchUnavailable:
            self._stopped = True
            raise
        except httpx.HTTPStatusError as exc:
            self._stopped = True
            code = exc.response.status_code
            raise SearchUnavailable("the search service is busy (429): searching stopped for this run" if code == 429
                                    else f"the search service answered {code}") from None
        except (httpx.HTTPError, ValueError) as exc:
            self._stopped = True
            raise SearchUnavailable(f"the search service could not be reached ({type(exc).__name__})") from None

        response = SearchResponse(query=query, provider=self.provider_name, fetched_at=_stamp(self._now()),
                                  credits_used=cost, from_cache=False, results=_results(raw))
        self._run_credits += cost
        ledger["credits_used"] += cost
        ledger["calls"].append({"at": response.fetched_at, "query": query, "purpose": purpose, "credits": cost})
        self._store.write_json(path, response.model_dump())
        self._store.write_json(LEDGER_PATH, ledger)
        return response


def _results(raw: list[dict]) -> list[SearchResult]:
    out: list[SearchResult] = []
    seen: set[str] = set()
    for r in raw or []:
        url = (r.get("url") or "").strip() if isinstance(r, dict) else ""
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or url in seen:
            continue
        seen.add(url)
        out.append(SearchResult(title=(r.get("title") or parts.hostname)[:300], url=url,
                                description=(r.get("description") or "")[:500],
                                domain=registered_domain(parts.hostname), date_hint=r.get("date") or None))
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Try the search layer: results only, saved and counted.")
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--fresh", action="store_true", help="ignore the saved copy (costs credits)")
    args = ap.parse_args(argv)
    client = SearchClient()
    try:
        res = client.search(args.query, limit=args.limit, purpose="manual", use_saved=not args.fresh)
    except (SearchUnavailable, SearchBudgetExceeded) as exc:
        print(f"No search done: {exc}")
        return 1
    for r in res.results:
        print(f"{r.title[:70]:70}  {r.domain:28}  {r.url}")
    age = f" (saved copy from {res.fetched_at})" if res.from_cache else ""
    print(f"\n{len(res.results)} result(s); credits used now: {res.credits_used}{age}; "
          f"left this month: {client.credits_left_this_month()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
