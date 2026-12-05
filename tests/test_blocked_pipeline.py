"""B, the blocked-website pipeline, offline: fake search client, fake access check, fake page reader."""
from datetime import date
from types import SimpleNamespace

import pytest

from atlas import blocked
from atlas.channels import ChannelHit, ChannelResult
from atlas.models import (
    AccessVerdict, BlockedReport, FetchedPage, Item, ScoutSettings, SearchResponse, SearchResult, Source, WatchEntry,
)

TODAY = date(2026, 12, 8)
SETTINGS = ScoutSettings(search_enabled=True, watchlist=[WatchEntry(name="Ingersoll Rand", aliases=["Ingersoll-Rand"])])


class SearchBudgetExceeded(RuntimeError):
    pass


class SearchUnavailable(RuntimeError):
    pass


def source(sid="ir_news", name="Ingersoll Rand Newsroom", host="irco.example", **kw) -> Source:
    base = dict(source_id=sid, name=name, url=f"https://{host}/news", type="competitor", access_method="html",
                robots_status="disallowed", terms_status="forbids_automation", vetting_status="blocked",
                status="blocked", review_date=date(2026, 10, 29), notes="")
    base.update(kw)
    return Source(**base)


def result(title, url, description=""):
    return SearchResult(title=title, url=url, description=description, domain=url.split("/")[2].removeprefix("www."))


class FakeClient:
    """Records every query. `pages` maps a query to results; anything else returns nothing."""

    def __init__(self, by_query=None, default=None, from_cache=False, error=None):
        self.queries, self.kwargs, self.by_query, self.default = [], [], by_query or {}, default or []
        self.from_cache, self.error = from_cache, error

    def search(self, query, limit=10, purpose="blocked", use_saved=True):
        if self.error:
            raise self.error
        self.queries.append(query)
        self.kwargs.append({"purpose": purpose, "use_saved": use_saved})
        return SearchResponse(query=query, provider="fake", fetched_at="t", credits_used=0 if self.from_cache else 2,
                              from_cache=self.from_cache, results=self.by_query.get(query, self.default))


def verdict(url, allowed=True, terms="ok", robots="allowed"):
    return AccessVerdict(url=url, domain=url.split("/")[2], allowed=allowed, robots=robots, terms=terms,
                         reason="ok" if allowed else terms, checked_at="t")


class Recorder:
    """Fake page reader and extractor; remembers every URL it was asked to read."""

    def __init__(self, titles=None, names_company=True):
        self.urls, self.titles, self.names_company = [], titles or {}, names_company

    def collect(self, source, url, gate):
        self.urls.append(url)
        return FetchedPage(source_id=source.source_id, url=url, final_url=url, status_code=200, html="<html></html>")

    def extract(self, page, source):
        title = self.titles.get(page.url, "Ingersoll Rand opens a new plant in Texas")
        if not self.names_company:
            title = "A different company opens a plant"
        return Item(id=("x" + str(abs(hash(page.url))))[:12], source_id=source.source_id, source_name=source.name, source_type="trade_news",
                    source_url=page.url, licence_note="x", collected_at="t", published_at="2026-12-01", title=title,
                    key_facts=[title + " this week."], page_fingerprint=page.url)


NO_FILINGS = lambda company, ticker, gate, today=None: ChannelResult(channel="sec_edgar", company=company, status="skipped: no ticker")  # noqa: E731
GATE = SimpleNamespace(client=None, sources={}, refusals=[], user_agent="t")


def run(client, access, rec=None, register=None, **kw):
    rec = rec or Recorder()
    out = blocked.run_blocked(register or [source()], [], None, kw.pop("settings", SETTINGS), GATE, client, access, "RUN",
                              collect=rec.collect, extract=rec.extract, sec=kw.pop("sec", NO_FILINGS), today=TODAY,
                              tickers={}, drop_domains=kw.pop("drop_domains", set()), **kw)
    return out, rec


ALLOW = lambda url, gate: verdict(url)  # noqa: E731
TRADE = result("Ingersoll Rand opens a new plant in Texas", "https://trade.example/ir-plant")
OTHER = result("Ingersoll Rand opens a new plant in Texas", "https://news.example/ir-plant")


def test_a_refused_website_and_its_archive_or_cache_are_never_read():
    results = [result("Ingersoll Rand news", "https://www.irco.example/press/1"),
               result("Ingersoll Rand news", "https://web.archive.org/web/2026/https://irco.example/press/1"),
               result("Ingersoll Rand news", "https://webcache.googleusercontent.com/search?q=cache:irco.example/press/1"),
               TRADE]
    out, rec = run(FakeClient(default=results), ALLOW)
    assert rec.urls == ["https://trade.example/ir-plant"]
    assert all("irco.example" not in s["url"] and "archive.org" not in s["url"] and "webcache" not in s["url"]
               for story in out["companies"][0]["stories"] for s in story["gathered_from"])


def test_a_website_with_no_terms_page_gives_headline_and_link_only():
    deny = lambda url, gate: verdict(url, allowed=False, terms="no_terms_page")  # noqa: E731
    out, rec = run(FakeClient(default=[TRADE]), deny)
    assert rec.urls == []                                    # the page was never opened
    story = out["companies"][0]["stories"][0]
    assert story["grade"] == "headline_only" and story["gathered_from"][0]["read"] is False
    assert story["gathered_from"][0]["why_not_read"] == "no_terms_page"
    item = out["items"][0]
    assert item.key_facts == [] and item.label == "claim" and item.evidence_grade == "headline_only"


@pytest.mark.parametrize("verdict_kw,expected", [
    (dict(robots="disallowed", terms="ok"), "robots"), (dict(terms="forbids_automation"), "forbids_automation"),
    (dict(terms="unknown"), "error")])
def test_the_reason_a_website_was_not_read_is_recorded(verdict_kw, expected):
    deny = lambda url, gate: verdict(url, allowed=False, **verdict_kw)  # noqa: E731
    out, _ = run(FakeClient(default=[TRADE]), deny)
    assert out["companies"][0]["stories"][0]["gathered_from"][0]["why_not_read"] == expected


def test_social_media_is_headline_only_and_never_opened_or_checked():
    asked = []
    def access(url, gate):
        asked.append(url)
        return verdict(url)
    out, rec = run(FakeClient(default=[result("Ingersoll Rand on LinkedIn", "https://www.linkedin.com/company/ir/posts/1")]), access)
    assert rec.urls == [] and asked == []
    assert out["companies"][0]["stories"][0]["gathered_from"][0]["why_not_read"] == "social_media"


def test_two_copies_of_one_story_count_once():
    out, rec = run(FakeClient(default=[TRADE, OTHER]), ALLOW)
    stories = out["companies"][0]["stories"]
    assert len(stories) == 1 and stories[0]["independent_sites"] == 1
    assert sorted(stories[0]["also_reported_by"] + [stories[0]["headline_url"].split("/")[2]]) == ["news.example", "trade.example"]


def test_different_stories_count_separately_and_two_independent_reports_count_twice():
    a = result("Ingersoll Rand opens a new plant in Texas", "https://a.example/1")
    b = result("Ingersoll Rand names a new chief financial officer", "https://b.example/2")
    rec = Recorder(titles={"https://a.example/1": "Ingersoll Rand opens a new plant in Texas",
                           "https://b.example/2": "Ingersoll Rand names a new chief financial officer"})
    out, _ = run(FakeClient(default=[a, b]), ALLOW, rec)
    assert len(out["companies"][0]["stories"]) == 2


def test_a_page_that_does_not_name_the_company_is_dropped():
    out, rec = run(FakeClient(default=[TRADE]), ALLOW, Recorder(names_company=False))
    assert rec.urls == ["https://trade.example/ir-plant"] and out["items"] == [] and out["companies"][0]["stories"] == []
    assert any("No coverage found" in n for n in out["companies"][0]["notes"])


def test_a_result_that_does_not_mention_the_company_is_not_even_checked():
    asked = []
    def access(url, gate):
        asked.append(url)
        return verdict(url)
    run(FakeClient(default=[result("Weather in Pune", "https://w.example/1")]), access)
    assert asked == []


def test_read_pages_carry_the_provenance_fields():
    out, _ = run(FakeClient(default=[TRADE]), ALLOW)
    item = out["items"][0]
    assert item.evidence_grade == "read" and item.via_fallback and item.fallback_for == "ir_news"
    story = out["companies"][0]["stories"][0]
    assert story["grade"] == "read" and story["gathered_from"][0]["read"] is True and story["gathered_from"][0]["item_id"] == item.id


def test_official_filings_make_an_official_story_without_any_search():
    filings = lambda company, ticker, gate, today=None: ChannelResult(  # noqa: E731
        channel="sec_edgar", company=company, status="ok",
        hits=[ChannelHit(channel="sec_edgar", company=company, title="Ingersoll Rand Inc. reported a change of directors (8-K, filed 2026-10-30)",
                         url="https://www.sec.gov/Archives/edgar/data/1/2/a.htm", date="2026-10-30", domain="sec.gov", label="fact")])
    out, rec = run(None, ALLOW, sec=filings)
    assert out["companies"][0]["stories"][0]["grade"] == "official" and rec.urls == []
    assert any("Search not run" in n for n in out["companies"][0]["notes"])


def test_three_searches_then_the_headline_searches_and_credits_are_counted():
    client = FakeClient(default=[TRADE])
    out, _ = run(client, ALLOW)
    assert client.queries[:3] == ['"Ingersoll Rand" news', '"Ingersoll Rand" announces', '"Ingersoll Rand" press release']
    assert client.queries[3] == "Ingersoll Rand opens a new plant in Texas"
    assert out["companies"][0]["credits_used"] == 2 * len(client.queries) == out["credits_used"]
    assert {k["purpose"] for k in client.kwargs} == {"blocked"}


def test_a_repeat_uses_saved_results_and_zero_credits_and_search_again_asks_for_fresh_ones():
    saved = FakeClient(default=[TRADE], from_cache=True)
    out, _ = run(saved, ALLOW)
    assert out["credits_used"] == 0 and all(k["use_saved"] is True for k in saved.kwargs)
    fresh = FakeClient(default=[TRADE])
    run(fresh, ALLOW, search_again=True)
    assert all(k["use_saved"] is False for k in fresh.kwargs)


def test_the_headline_searches_stop_at_the_setting():
    many = [result(f"Ingersoll Rand story number {n} about compressors", f"https://s{n}.example/a") for n in range(9)]
    client = FakeClient(default=many)
    out, _ = run(client, ALLOW, settings=SETTINGS.model_copy(update={"blocked_headlines_per_company": 2}))
    assert len(client.queries) == 3 + 2


def test_search_off_in_settings_or_by_flag_runs_filings_only():
    client = FakeClient(default=[TRADE])
    run(client, ALLOW, settings=SETTINGS.model_copy(update={"search_enabled": False}))
    out, _ = run(client, ALLOW, no_search=True)
    assert client.queries == [] and any("Search not run" in n for n in out["companies"][0]["notes"])


def test_a_missing_key_or_a_spent_budget_is_a_note_not_a_crash():
    out, _ = run(FakeClient(error=SearchUnavailable("no key")), ALLOW)
    assert any("unavailable" in n and "no key" in n for n in out["companies"][0]["notes"])
    out, _ = run(FakeClient(error=SearchBudgetExceeded("cap")), ALLOW)
    assert any("credit limit" in n for n in out["companies"][0]["notes"])
    with pytest.raises(ZeroDivisionError):
        run(FakeClient(error=ZeroDivisionError()), ALLOW)          # other errors are real errors


def test_a_search_failure_stops_searching_for_the_other_companies_too():
    two = [source(), source("k", "Kaeser Compressors Newsroom", "kaeser.example")]
    settings = SETTINGS.model_copy(update={"watchlist": [WatchEntry(name="Ingersoll Rand"), WatchEntry(name="Kaeser Compressors")]})
    out, _ = run(FakeClient(error=SearchUnavailable("429")), ALLOW, register=two, settings=settings)
    assert len(out["companies"]) == 2 and any("earlier in this run" in n for n in out["companies"][1]["notes"])


def test_publishers_are_listed_as_blocked_and_not_searched():
    publisher = source("pub", "Pumps and Systems", "pumps.example", type="trade_news")
    client = FakeClient(default=[TRADE])
    out, _ = run(client, ALLOW, register=[publisher])
    assert out["companies"] == [] and out["publishers"][0]["source_id"] == "pub" and client.queries == []


def test_the_blocked_group_and_the_company_filter():
    out, _ = run(FakeClient(default=[TRADE]), ALLOW)
    assert out["companies"][0]["blocked_group"] == "A" and out["companies"][0]["blocked_source_id"] == "ir_news"
    out, _ = run(FakeClient(default=[TRADE]), ALLOW, only_company="Somebody Else")
    assert out["companies"] == []


def test_the_reports_validate_and_a_review_is_attached_to_its_story():
    out, _ = run(FakeClient(default=[TRADE]), ALLOW)
    sid = out["companies"][0]["stories"][0]["story_id"]
    out, _ = run(FakeClient(default=[TRADE]), ALLOW,
                 reviews={sid: {"status": "correct", "by": "Parth", "at": "2026-12-08T00:00:00Z"}})
    report = BlockedReport(**out["companies"][0])
    assert report.stories[0].review.status == "correct" and report.stories[0].review.by == "Parth"


def test_the_pages_read_per_company_are_capped():
    results = [result(f"Ingersoll Rand story {n} on trade site {n}", f"https://s{n}.example/a") for n in range(6)]
    rec = Recorder(titles={r.url: r.title for r in results})
    out, rec = run(FakeClient(default=results), ALLOW, rec, settings=SETTINGS.model_copy(update={"blocked_pages_per_company": 2}))
    assert len(rec.urls) == 2 and any("Page limit" in n for n in out["companies"][0]["notes"])


def test_the_drop_list_removes_unwanted_websites_and_a_missing_file_is_reported():
    out, rec = run(FakeClient(default=[TRADE]), ALLOW, drop_domains={"trade.example"})
    assert rec.urls == []
    assert blocked.load_drop_domains("config/does_not_exist.yaml") is None


def test_the_files_are_written_one_per_company_and_the_summary_reads_plainly():
    out, _ = run(FakeClient(default=[TRADE]), ALLOW)
    written = {}
    paths = blocked.write_reports(out, lambda path, obj: written.__setitem__(path, obj))
    assert paths == ["blocked/RUN/ingersoll-rand.json"] and written[paths[0]]["company"] == "Ingersoll Rand"
    assert blocked.summary_lines(out)[0].startswith("Blocked: Ingersoll Rand -> 1 stories (1 read), ")


def test_when_nothing_else_covers_a_company_its_own_headlines_are_shown_without_opening_its_website():
    own = [result("Ingersoll Rand announces record order for compressors", "https://www.irco.example/news/record-order"),
           result("Ingersoll Rand", "https://www.irco.example/")]          # too short to be a headline
    out, rec = run(FakeClient(default=own), ALLOW)
    assert rec.urls == []                                                   # nothing was opened
    (story,) = out["companies"][0]["stories"]
    assert story["grade"] == "headline_only" and story["headline"] == "Ingersoll Rand announces record order for compressors"
    g = story["gathered_from"][0]
    assert g["read"] is False and g["why_not_read"] == "forbids_automation" and g["url"].startswith("https://www.irco.example/")
    assert out["items"][0].blocked_original_url == g["url"] and out["items"][0].key_facts == []
    assert any("own website" in n and "not opened" in n for n in out["companies"][0]["notes"])


def test_the_blocked_websites_own_headlines_are_left_out_when_other_websites_cover_the_company():
    own = result("Ingersoll Rand announces record order", "https://www.irco.example/news/record-order")
    out, _ = run(FakeClient(default=[own, TRADE]), ALLOW)
    assert all("irco.example" not in g["url"] for s in out["companies"][0]["stories"] for g in s["gathered_from"])


def test_own_headlines_respect_the_limit():
    topics = ["new plant in Texas", "chief financial officer appointed", "quarterly results released", "dryer range launched",
              "service contract signed", "distributor network expanded", "energy award received", "acquisition of a vacuum maker"]
    own = [result(f"Ingersoll Rand: {t}", f"https://irco.example/n/{n}") for n, t in enumerate(topics)]
    out, _ = run(FakeClient(default=own), ALLOW, settings=SETTINGS.model_copy(update={"blocked_headlines_per_company": 3}))
    assert len(out["companies"][0]["stories"]) == 3


def test_the_real_drop_list_removes_stock_quote_pages_but_keeps_trade_news():
    rules = blocked.load_drop_domains()
    assert rules is not None
    drop = blocked.make_dropper(rules)
    assert drop("finance.yahoo.com", "Ingersoll Rand Inc. (IR) Latest Press Releases") is True
    assert drop("robinhood.com", "Ingersoll Rand (IR)") is True and drop("www.linkedin.com", "x") is True
    assert drop("compressedairbestpractices.com", "Ingersoll Rand launches a new dryer") is False
    out, rec = run(FakeClient(default=[result("Ingersoll Rand (IR) Stock", "https://finance.yahoo.com/quote/IR/")]), ALLOW, drop_domains=rules)
    assert rec.urls == [] and out["items"] == []
