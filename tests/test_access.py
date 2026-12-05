"""Stage 4, R2: the access check. Offline (httpx.MockTransport, synthetic sites only)."""
from datetime import date, timedelta

import httpx

from atlas.compliance import ComplianceGate
from atlas.scout.access import MAX_REQUESTS, access_verdict

TODAY = date(2026, 12, 7)

HOME = """<html><body><main><h1>Acme</h1></main>
<footer><a href="/terms">Terms of Use</a></footer></body></html>"""
HOME_NO_TERMS = "<html><body><main><h1>Acme</h1></main><footer><a href='/privacy'>Privacy</a></footer></body></html>"
HOME_SALES_ONLY = "<html><body><footer><a href='/sales-terms'>Terms of sale</a></footer></body></html>"
CLEAN = "<html><body><main><p>Use this site responsibly.</p></main></body></html>"
BANNED = ("<html><body><main>" + "<p>Welcome to our website, please read on.</p>" * 400
          + "<p>You may not use any robot, spider or scraper to copy content from this site.</p></main></body></html>")


def gate_for(routes: dict, robots: str = "User-agent: *\nAllow: /\n"):
    requested: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append((request.url.host, request.url.path))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        body = routes.get(request.url.path)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=body) if body else httpx.Response(404)

    gate = ComplianceGate([], client=httpx.Client(transport=httpx.MockTransport(handler)), min_delay=0.0,
                          contact_email="test@example.org")
    gate._sleep = lambda s: None
    return gate, requested


def pages(requested):
    return [r for r in requested if r[1] != "/robots.txt"]


def test_a_website_with_a_clean_terms_page_is_allowed():
    gate, requested = gate_for({"/": HOME, "/terms": CLEAN})
    v = access_verdict("https://acme.example/news/a", gate, cache={}, today=TODAY)
    assert v.allowed and v.robots == "allowed" and v.terms == "ok" and v.reason == "ok" and v.domain == "acme.example"
    assert len(pages(requested)) <= MAX_REQUESTS


def test_no_terms_page_is_not_allowed_and_says_why():
    gate, _ = gate_for({"/": HOME_NO_TERMS})
    v = access_verdict("https://acme.example/x", gate, cache={}, today=TODAY)
    assert not v.allowed and v.terms == "no_terms_page" and v.reason == "no_terms_page" and v.robots == "allowed"


def test_only_sales_terms_is_not_allowed():
    gate, _ = gate_for({"/": HOME_SALES_ONLY, "/sales-terms": CLEAN})
    v = access_verdict("https://acme.example/x", gate, cache={}, today=TODAY)
    assert not v.allowed and v.terms == "no_terms_page"


def test_a_ban_deep_in_a_long_page_is_found_and_the_quote_is_kept_short():
    gate, _ = gate_for({"/": HOME, "/terms": BANNED})
    cache: dict = {}
    v = access_verdict("https://acme.example/x", gate, cache=cache, today=TODAY)
    assert not v.allowed and v.terms == "forbids_automation" and v.reason == "forbids_automation"
    quote = cache["acme.example"]["quote"]
    assert "scraper" in quote and len(quote) <= 200


def test_robots_disallow_stops_before_any_page_request():
    gate, requested = gate_for({"/": HOME, "/terms": CLEAN}, robots="User-agent: *\nDisallow: /\n")
    v = access_verdict("https://acme.example/news/a", gate, cache={}, today=TODAY)
    assert not v.allowed and v.robots == "disallowed" and v.reason == "robots"
    assert pages(requested) == []


def test_social_media_makes_no_request():
    gate, requested = gate_for({})
    for url in ("https://www.linkedin.com/company/x", "https://x.com/a", "https://www.youtube.com/watch?v=1",
                "https://www.reddit.com/r/hvac", "https://facebook.com/acme", "https://www.instagram.com/a",
                "https://www.tiktok.com/@a"):
        v = access_verdict(url, gate, cache={}, today=TODAY)
        assert not v.allowed and v.terms == "unknown" and v.reason == "social_media"
    assert requested == []


def test_a_cached_verdict_makes_no_request_and_expires_after_30_days():
    gate, requested = gate_for({"/": HOME, "/terms": CLEAN})
    cache: dict = {}
    access_verdict("https://acme.example/a", gate, cache=cache, today=TODAY)
    before = len(requested)
    again = access_verdict("https://www.acme.example/b", gate, cache=cache, today=TODAY + timedelta(days=29))
    assert len(requested) == before and again.allowed and again.url == "https://www.acme.example/b"
    access_verdict("https://acme.example/a", gate, cache=cache, today=TODAY + timedelta(days=31))
    assert len(requested) > before


def test_an_unreadable_homepage_is_not_allowed_and_not_cached():
    gate, _ = gate_for({})
    cache: dict = {}
    v = access_verdict("https://acme.example/a", gate, cache=cache, today=TODAY)
    assert not v.allowed and v.reason == "error" and cache == {}


def test_a_web_address_is_required():
    gate, requested = gate_for({})
    assert not access_verdict("mailto:a@b.c", gate, cache={}, today=TODAY).allowed and requested == []
