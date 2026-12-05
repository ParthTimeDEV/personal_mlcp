"""Official channels, the blocked-sites pipeline and the company scout. Offline: mocked HTTP, no storage."""
from datetime import date

import httpx
import pytest

from atlas import blocked, channels
from atlas import company_scout as cs
from atlas.compliance import ComplianceGate
from atlas.models import (
    GateDecision, Item, OutputEnvelope, Refusal, RunLog, ScoutSettings, Source, WatchEntry,
)

TODAY = date(2026, 11, 30)
SETTINGS = ScoutSettings(watchlist=[WatchEntry(name="Ingersoll Rand", aliases=["Ingersoll-Rand"])])


def src(sid="ir_news", name="Ingersoll Rand Newsroom", host="irco.example", **kw) -> Source:
    base = dict(source_id=sid, name=name, url=f"https://{host}/news", type="competitor", access_method="html",
                robots_status="unknown", terms_status="unknown", vetting_status="unreachable",
                status="needs_permission", review_date=date(2026, 10, 29), notes="answered HTTP 403")
    base.update(kw)
    return Source(**base)


def item(n=1, company="Ingersoll Rand", title="Ingersoll Rand opens a plant", source_id="trade", **kw) -> Item:
    base = dict(id=f"i{n:011d}", source_id=source_id, source_name="Trade", source_type="trade_news",
                source_url=f"https://trade.example/{n}", licence_note="x", collected_at="2026-11-20T00:00:00Z",
                published_at="2026-11-18", title=title, company=company, key_facts=[title], page_fingerprint=str(n))
    base.update(kw)
    return Item(**base)


def web(requests, filings=True, articles=None, status=200):
    """Mock of sec.gov, data.sec.gov and the GDELT API; records every URL asked for."""
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        host, path = request.url.host, request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if status != 200:
            return httpx.Response(status)
        if path.endswith("company_tickers.json"):
            return httpx.Response(200, json={"0": {"cik_str": 1699150, "ticker": "IR", "title": "Ingersoll Rand Inc."}})
        if host == "data.sec.gov":
            recent = {"form": ["8-K", "10-Q", "8-K", "8-K"], "filingDate": ["2026-10-30", "2026-10-29", "2026-07-30", "2020-01-01"],
                      "items": ["5.02,9.01", "", "2.01,9.01", "2.02"],
                      "accessionNumber": ["0000-26-1", "0000-26-2", "0000-26-3", "0000-20-4"],
                      "primaryDocument": ["a.htm", "b.htm", "c.htm", "d.htm"]} if filings else {}
            return httpx.Response(200, json={"name": "Ingersoll Rand Inc.", "filings": {"recent": recent}})
        if host == "api.gdeltproject.org":
            return httpx.Response(200, json={"articles": articles or []})
        return httpx.Response(404)
    return handler


def make_gate(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    gate = ComplianceGate([], client=client, contact_email="t@example.org")
    gate._sleep = lambda s: None
    return gate


ARTICLES = [
    {"url": "https://paper.example/a", "title": "Ingersoll Rand wins order", "seendate": "20261120T101500Z", "domain": "paper.example"},
    {"url": "https://irco.example/secret", "title": "From the blocked site", "seendate": "20261119T000000Z"},
    {"url": "https://web.archive.org/web/x/https://irco.example", "title": "Archived copy", "seendate": ""},
    {"url": "https://other.example/b", "title": "Ingersoll Rand wins order", "seendate": "20261118T000000Z"},
]


# ---- channels ----

def test_sec_filings_become_dated_facts_with_links():
    requests = []
    r = channels.sec_filings("Ingersoll Rand", "IR", make_gate(web(requests)), today=TODAY)
    assert r.status == "ok" and [h.date for h in r.hits] == ["2026-10-30", "2026-07-30"]  # 10-Q and old one skipped
    assert "change of directors or officers" in r.hits[0].title and r.hits[0].label == "fact"
    assert r.hits[0].url == "https://www.sec.gov/Archives/edgar/data/1699150/0000261/a.htm"
    assert not any("/Archives/" in u for u in requests)  # the document is linked, never downloaded


def test_sec_without_ticker_or_unknown_ticker_asks_nothing_extra():
    requests = []
    assert channels.sec_filings("Kaeser", None, make_gate(web(requests))).status.startswith("skipped")
    assert requests == []
    assert "not in the SEC list" in channels.sec_filings("X", "ZZZ", make_gate(web(requests))).status


def test_gdelt_keeps_metadata_drops_refused_and_archive_links_and_duplicates():
    requests = []
    r = channels.gdelt_mentions("Ingersoll Rand", make_gate(web(requests, articles=ARTICLES)),
                                refused_hosts=["irco.example"])
    assert [h.url for h in r.hits] == ["https://paper.example/a"] and r.hits[0].date == "2026-11-20"
    assert r.hits[0].label == "mention"
    assert not any("paper.example" in u or "irco.example" in u.split("?")[0] for u in requests)


def test_rate_limit_and_empty_answers_are_reported_not_hidden():
    assert "slow down" in channels.gdelt_mentions("A", make_gate(web([], status=429))).status
    assert channels.gdelt_mentions("A", make_gate(web([], articles=[]))).status == "no_results"
    assert channels.sec_filings("Ingersoll Rand", "IR", make_gate(web([], status=403))).status != "ok"


# ---- classification ----

@pytest.mark.parametrize("source_kw,reasons,group", [
    (dict(terms_status="forbids_automation", vetting_status="blocked", status="blocked", notes=""), ["terms_forbid_automation"], "A"),
    (dict(notes=""), ["robots_disallow_listing"], "A"),
    (dict(notes="answered HTTP 403"), ["vetting_unreachable"], "B"),
    (dict(notes="429 on our first request"), ["vetting_unreachable"], "B"),  # needs_permission: a block
    (dict(notes="answered HTTP 429", status="proposed"), ["vetting_unreachable"], "C"),
    (dict(notes="", status="proposed", vetting_status="working"), ["rate_limited_stop"], "C"),
    (dict(notes="", status="proposed"), ["robots_unreachable"], "D"),
    (dict(notes=""), ["http_401"], "E"),
    (dict(notes="behind a paywall"), ["vetting_unreachable"], "E"),
    (dict(notes="answered 403", terms_status="forbids_automation"), ["http_403"], "A"),  # strictest wins
])
def test_classification(source_kw, reasons, group):
    assert blocked.classify(src(**source_kw), reasons) == group


def test_blocked_sources_come_from_the_register_and_the_log():
    working = src("w", "Working", "w.example", vetting_status="working", status="proposed", notes="")
    limited = src("l", "Limited", "l.example", vetting_status="working", status="proposed", notes="")
    log = RunLog(run_id="r", started_at="x", counts={"l": {"collected": 2}},
                 refusals=[Refusal(source_id="l", reason="rate_limited_stop")],
                 gate_decisions=[GateDecision(source_id="w", allowed=True)])
    got = {s.source_id: why for s, why in blocked.blocked_sources([src(), working, limited], log)}
    assert set(got) == {"ir_news", "l"} and "rate_limited_stop" in got["l"]


# ---- company scout ----

def envelope(items):
    return OutputEnvelope(run_id="20261120T000000Z", generated_at="2026-11-20T00:00:00Z", sources=[], items=items)


def scout(name="ingersoll-rand", items=None, register=None, decisions=None, network=True, requests=None):
    requests = [] if requests is None else requests
    gate = make_gate(web(requests, articles=ARTICLES))
    items = [item(1), item(2, company="Acme", title="Acme news")] if items is None else items
    result, _ = cs.scout_company(name, [envelope(items)], SETTINGS, register if register is not None else [src()],
                                 gate, decisions, network=network, tickers={"Ingersoll Rand": "IR"}, today=TODAY)
    return result


def test_scout_collects_items_filings_and_mentions_under_one_company_name():
    r = scout()
    assert r.company == "Ingersoll Rand" and r.company_id == "ingersoll-rand"
    assert {i.source_id for i in r.items} == {"trade", "sec_edgar"} and len(r.items) == 3
    assert all(i.company == "Ingersoll Rand" and i.validation for i in r.items)
    filing = next(i for i in r.items if i.source_id == "sec_edgar")
    assert filing.validation.status == "confirmed" and filing.label == "fact"
    assert r.mentions.hits and r.profile.item_ids


def test_scout_never_reads_a_refused_company_site():
    requests: list[str] = []
    r = scout(requests=requests)
    assert r.own_site_refused and "refuses this website" in r.profile.profile_status
    assert not any(httpx.URL(u).host.endswith("irco.example") for u in requests)


def test_scout_leaves_out_denied_facts_and_works_offline():
    requests: list[str] = []
    r = scout(decisions={item(1).id: "denied"}, network=False, requests=requests)
    assert r.items == [] and requests == [] and r.filings.status.startswith("skipped")


def test_unknown_company_gives_an_honest_empty_result_and_blank_name_is_an_error():
    r = scout("Nobody Compressors", items=[], register=[], network=False)
    assert r.items == [] and "no website on file" in r.profile.profile_status
    with pytest.raises(ValueError):
        scout("  ")


def test_saved_result_round_trips():
    r = scout()
    assert cs.ScoutResult.model_validate(r.model_dump(mode="json")) == r


# ---- app helpers ----

def test_app_runs_only_our_own_tools_without_a_shell():
    from app.lib.simple import status_label, tool_command
    cmd = tool_command("atlas.company_scout", ["Acme; rm -rf /"])
    assert cmd[-1] == "Acme; rm -rf /" and cmd[1:4] == ["-u", "-m", "atlas.company_scout"]
    with pytest.raises(ValueError):
        tool_command("os", [])
    assert status_label(item()) == "Not checked" and status_label(scout().items[-1]) in ("Confirmed", "Not confirmed")


def test_phone_numbers_in_an_address_tag_are_not_an_address():
    from atlas import htmlmeta
    from atlas.profile import read_page
    doc = htmlmeta.parse(b"<html><body><address>1-800-785-5247 or 1-219-879-5451</address>"
                         b"<address>1 Sullair Way, Michigan City, IN 46360</address></body></html>")
    contacts, _, _ = read_page(doc, "https://co.example/contact", "https://co.example/")
    assert [c.value for c in contacts if c.kind == "address"] == ["1 Sullair Way, Michigan City, IN 46360"]
