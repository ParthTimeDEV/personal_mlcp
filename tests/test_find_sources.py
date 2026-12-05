"""Stage 4, R3: Find more sources. Offline: a fake search client, a fake vetter and a fake store."""
import json

import pytest

from atlas.models import Candidate, ScoutSettings, SearchResponse, SearchResult, WatchEntry
from atlas.scout import find_sources as fs
from atlas.scout.search import SearchBudgetExceeded


class FakeStore:
    def __init__(self):
        self.files = {}

    def read_json_or_none(self, path):
        return json.loads(json.dumps(self.files[path])) if path in self.files else None

    def write_json(self, path, obj):
        self.files[path] = json.loads(json.dumps(obj))


def res(*rows) -> list[SearchResult]:
    return [SearchResult(title=t, url=u, description=d, domain=dom) for t, u, d, dom in rows]


class FakeClient:
    def __init__(self, by_query: dict[str, list[SearchResult]], budget_after: int | None = None):
        self.by_query, self.calls, self.budget_after = by_query, [], budget_after

    def search(self, query, limit=10, purpose="x", use_saved=True):
        if self.budget_after is not None and len(self.calls) >= self.budget_after:
            raise SearchBudgetExceeded("would pass the per-run cap")
        self.calls.append(query)
        return SearchResponse(query=query, provider="firecrawl", fetched_at="2026-12-07T00:00:00Z", credits_used=2,
                              from_cache=False, results=self.by_query.get(query, []))


def usable_vet(candidate, gate, settings):
    c = candidate.model_copy(deep=True)
    c.usable, c.trust_score, c.robots_status, c.terms_status = True, 82, "allowed", "ok"
    return c


RULES = fs.load_yaml("site_priority.yaml")
SETTINGS = ScoutSettings(watchlist=[WatchEntry(name="Kaeser Compressors"), WatchEntry(name="Sullair")], find_sources_queries=2)


def run(by_query, vet=usable_vet, known=None, max_valid=3, store=None, client=None, queries=("q1", "q2")):
    store = store or FakeStore()
    client = client or FakeClient(by_query)
    out = fs.find_sources(SETTINGS, gate=None, client=client, known_domains=known or set(), max_valid=max_valid,
                          queries=list(queries), rules=RULES, store=store, vet=vet)
    return out, store, client


GOOD = res(("Compressed Air Magazine: Kaeser opens plant", "https://www.cagmag.com/a", "compressed air news", "cagmag.com"),
           ("Energy.gov compressed air guide", "https://www.energy.gov/x", "guide", "energy.gov"),
           ("PR Newswire: pump maker acquires", "https://www.prnewswire.com/b", "release", "prnewswire.com"))


def test_known_domains_and_dropped_kinds_never_reach_the_shortlist():
    rows = GOOD + res(("Sullair news", "https://sullair.com/n", "", "sullair.com"),
                      ("Compressors on LinkedIn", "https://www.linkedin.com/company/x", "", "linkedin.com"),
                      ("Air compressor market size 2030", "https://www.grandviewresearch.com/r", "", "grandviewresearch.com"),
                      ("Best compressors", "https://www.reddit.com/r/hvac", "", "reddit.com"),
                      ("Stock quote", "https://www.marketbeat.com/q", "", "marketbeat.com"),
                      ("Air compressor", "https://en.wikipedia.org/wiki/Air_compressor", "", "wikipedia.org"),
                      ("Compressor mechanic jobs", "https://www.indeed.com/j", "", "indeed.com"))
    out, _, _ = run({"q1": rows}, known={"sullair.com"}, max_valid=10)
    assert {c["domain"] for c in out["candidates"]} == {"cagmag.com", "energy.gov", "prnewswire.com"}


def test_the_shortlist_never_has_more_than_max_valid_and_is_ranked_by_tier():
    out, _, _ = run({"q1": GOOD}, max_valid=2)
    assert len(out["candidates"]) == 2
    assert [c["tier"] for c in out["candidates"]] == [1, 3]  # government first, then the trade magazine


def test_an_unusable_website_is_not_suggested():
    def vet(candidate, gate, settings):
        c = usable_vet(candidate, gate, settings)
        c.usable = candidate.domain != "energy.gov"
        return c
    out, _, _ = run({"q1": GOOD}, vet=vet)
    assert "energy.gov" not in {c["domain"] for c in out["candidates"]}


def test_nothing_usable_gives_an_honest_empty_shortlist_with_a_note():
    def vet(candidate, gate, settings):
        c = usable_vet(candidate, gate, settings)
        c.usable = False
        return c
    out, store, _ = run({"q1": GOOD}, vet=vet)
    assert out["candidates"] == [] and out["notes"]
    assert store.files[fs.SHORTLIST_PATH]["candidates"] == []


def test_the_credit_cap_is_respected_and_reported():
    client = FakeClient({"q1": GOOD}, budget_after=1)
    out, _, _ = run({}, client=client)
    assert client.calls == ["q1"] and out["credits_used"] == 2 and any("cap" in n for n in out["notes"])
    assert out["candidates"]  # what was found before the cap is still used


def test_only_find_sources_queries_searches_are_made():
    out, _, client = run({"q1": GOOD}, queries=("q1", "q2", "q3", "q4"))
    assert client.calls == ["q1", "q2"] and out["credits_used"] == 4


def test_a_website_returned_by_more_queries_ranks_first_within_a_tier():
    a = res(("Air Journal", "https://www.airjournal.com/a", "", "airjournal.com"),
            ("Plant News", "https://www.plantnews.com/a", "air plant", "plantnews.com"))
    b = res(("Plant News", "https://www.plantnews.com/b", "air plant", "plantnews.com"))
    out, _, _ = run({"q1": a, "q2": b}, max_valid=2)
    assert out["candidates"][0]["domain"] == "plantnews.com"


def test_why_wanted_names_the_kind_and_the_companies_mentioned():
    out, _, _ = run({"q1": GOOD})
    mag = next(c for c in out["candidates"] if c["domain"] == "cagmag.com")
    assert mag["tier"] == 3 and "trade magazine" in mag["why_wanted"] and "Kaeser Compressors" in mag["why_wanted"]
    assert mag["sample_headline"] and mag["access"] == "allowed"


def test_add_to_sources_twice_makes_one_decision_and_one_candidate():
    out, store, _ = run({"q1": GOOD})
    cid = out["candidates"][0]["candidate_id"]
    fs.add_to_sources(cid, "Ragini", store=store)
    fs.add_to_sources(cid, "Ragini", store=store)
    decisions = store.files[fs.DECISIONS_PATH]
    assert len(decisions) == 1 and decisions[0]["decision"] == "accepted" and decisions[0]["decided_by"] == "Ragini"
    saved = store.files[fs.CANDIDATES_PATH]
    assert len(saved) == 1 and saved[0]["discovered_via"] == "search_api"
    Candidate.model_validate(saved[0])


def test_add_refuses_a_candidate_that_was_never_suggested():
    with pytest.raises(KeyError):
        fs.add_to_sources("nope", "Ragini", store=FakeStore())


def test_the_two_config_files_load():
    assert len(fs.load_yaml("search_queries.yaml")["queries"]) >= 10
    assert fs.tier_of("energy.gov", "", RULES, {}) == 1
    assert fs.tier_of("prnewswire.com", "", RULES, {}) == 4
    assert fs.tier_of("kaeser.us", "", RULES, {"kaeser": "Kaeser"}) == 2
    assert fs.tier_of("randomblog.example", "hello", RULES, {}) == 5


def test_stock_quote_websites_and_titles_are_dropped():
    for d in ("yahoo.com", "robinhood.com", "itiger.com", "simplywall.st", "stocktitan.net", "stockanalysis.com"):
        assert fs.is_dropped(d, ["x"], RULES), d
    assert fs.is_dropped("example.com", ["Ingersoll Rand (NYSE: IR) stock price today"], RULES)
    assert fs.is_dropped("example.com", ["Compressor CAGR 6%"], RULES)
    assert not fs.is_dropped("cagmag.com", ["Kaeser opens plant"], RULES)
