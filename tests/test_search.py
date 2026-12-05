"""Stage 4, R1: the search client, saved results, credit ledger. Offline (MockTransport and a fake store)."""
import json
from datetime import datetime, timezone

import httpx
import pytest

from atlas.scout import search
from atlas.scout.search import SearchBudgetExceeded, SearchClient, SearchUnavailable, credit_cost

KEY = "fc-SECRET-KEY-123"


class FakeStore:
    def __init__(self):
        self.files: dict = {}

    def read_json_or_none(self, path):
        return json.loads(json.dumps(self.files[path])) if path in self.files else None

    def write_json(self, path, obj):
        self.files[path] = json.loads(json.dumps(obj))


def make(results=None, status=200, store=None, month=(2026, 12), **kw):
    seen: list[dict] = []
    results = results if results is not None else [
        {"url": "https://www.example-news.com/a", "title": "A", "description": "d"},
        {"url": "https://example-news.com/b", "title": "B"},
        {"url": "ftp://bad.example/x", "title": "not web"},
        {"url": "https://other.org/c", "title": "C"}]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"body": json.loads(request.content), "auth": request.headers.get("authorization")})
        if status != 200:
            return httpx.Response(status, json={"error": "x"})
        return httpx.Response(200, json={"success": True, "data": {"web": results}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    sleeps: list[float] = []
    store = store if store is not None else FakeStore()
    client = SearchClient(http=http, store=store, key=KEY, now=lambda: datetime(*month, 5, 9, 0, tzinfo=timezone.utc),
                          sleep=sleeps.append, clock=lambda: 0.0, **kw)
    return client, seen, store, sleeps


def test_credit_cost_is_two_per_ten_results_rounded_up():
    assert [credit_cost(n) for n in (1, 10, 11, 20)] == [2, 2, 4, 4]


def test_request_has_only_query_and_limit_and_results_are_cleaned():
    client, seen, _, _ = make()
    res = client.search("Ingersoll Rand news", limit=10)
    assert seen[0]["body"] == {"query": "Ingersoll Rand news", "limit": 10}  # no scrape or proxy option
    assert [r.url for r in res.results] == ["https://www.example-news.com/a", "https://example-news.com/b", "https://other.org/c"]
    assert [r.domain for r in res.results] == ["example-news.com", "example-news.com", "other.org"]
    assert res.credits_used == 2 and res.from_cache is False and res.provider == "firecrawl"


def test_a_repeat_is_served_from_saved_results_for_zero_credits():
    client, seen, store, _ = make()
    first = client.search("q", limit=10)
    again = client.search("q", limit=10)
    assert len(seen) == 1
    assert again.from_cache is True and again.credits_used == 0 and again.fetched_at == first.fetched_at
    assert client.credits_used_this_run() == 2
    assert store.files["search/ledger.json"]["credits_used"] == 2


def test_saved_results_work_without_a_key():
    store = FakeStore()
    client, _, _, _ = make(store=store)
    client.search("q")
    keyless = SearchClient(store=store, key=None, provider=search.FirecrawlProvider(key=None))
    assert keyless.search("q").from_cache is True


def test_use_saved_false_searches_again_and_is_charged():
    client, seen, _, _ = make()
    client.search("q")
    client.search("q", use_saved=False)
    assert len(seen) == 2 and client.credits_used_this_run() == 4


def test_the_run_cap_refuses_before_any_request():
    client, seen, _, _ = make(per_run_cap=3)
    client.search("one")
    with pytest.raises(SearchBudgetExceeded):
        client.search("two")
    assert len(seen) == 1


def test_the_month_cap_refuses_before_any_request():
    store = FakeStore()
    store.files["search/ledger.json"] = {"month": "2026-12", "credits_used": 899, "calls": []}
    client, seen, _, _ = make(store=store, per_month_cap=900)
    with pytest.raises(SearchBudgetExceeded):
        client.search("q")
    assert seen == [] and client.credits_left_this_month() == 1


def test_the_count_resets_when_the_month_changes():
    store = FakeStore()
    store.files["search/ledger.json"] = {"month": "2026-11", "credits_used": 900, "calls": []}
    client, seen, _, _ = make(store=store, month=(2026, 12))
    assert client.credits_left_this_month() == 900
    client.search("q")
    assert store.files["search/ledger.json"]["month"] == "2026-12" and store.files["search/ledger.json"]["credits_used"] == 2


def test_a_429_stops_searching_for_the_rest_of_the_run():
    client, seen, _, _ = make(status=429)
    with pytest.raises(SearchUnavailable):
        client.search("one")
    with pytest.raises(SearchUnavailable):
        client.search("two")
    assert len(seen) == 1  # never retried
    assert client.credits_used_this_run() == 0


def test_saved_results_are_still_served_after_a_429():
    store = FakeStore()
    ok, _, _, _ = make(store=store)
    ok.search("kept")
    bad, _, _, _ = make(status=429, store=store)
    with pytest.raises(SearchUnavailable):
        bad.search("new")
    assert bad.search("kept").from_cache is True


def test_calls_are_spaced_by_the_politeness_gap():
    client, _, _, sleeps = make()
    client.search("one")
    client.search("two")
    assert sleeps == [search.MIN_SECONDS_BETWEEN_CALLS]


def test_the_key_never_appears_in_errors_or_saved_files():
    client, _, store, _ = make()
    client.search("q")
    assert KEY not in json.dumps(store.files)
    bad, _, _, _ = make(status=500)
    with pytest.raises(SearchUnavailable) as exc:
        bad.search("q")
    assert KEY not in str(exc.value)


def test_no_key_means_search_unavailable():
    client = SearchClient(store=FakeStore(), provider=search.FirecrawlProvider(key=None), sleep=lambda s: None)
    import atlas.scout.search_provider as sp
    original = sp.api_key
    sp.api_key = lambda: None
    try:
        with pytest.raises(SearchUnavailable):
            client.search("q")
    finally:
        sp.api_key = original


def test_estimate_for_the_screen():
    client, _, _, _ = make()
    assert client.estimate(5) == 10
