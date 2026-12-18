"""atlas/v2/review.py: confidence, conflicts and website status (sachi.md Task 4)."""
from atlas.v2 import review as V
from tests.fixtures.v2_sample_job import SITE, dp

STATUS = {"blocked.example.net": "blocked", "trusted.example.org": "trusted"}


def status(url):
    return STATUS.get(V._host(url) if hasattr(V, "_host") else url, "new")


def p(field, value, url, citation="pending"):
    return dp(field, value, url, f"{value} quote", confidence="low", domain_status="new", citation=citation)


def test_official_source_is_high_and_single_other_site_medium():
    out = V.review_points([p("founded", "2016", f"{SITE}/about"), p("employees", "48", "https://news.example.org/x")],
                          SITE, status=status)
    assert [d["confidence"] for d in out] == ["high", "medium"]
    assert all(d["domain_status"] == "new" for d in out)


def test_two_independent_sites_agreeing_are_high():
    out = V.review_points([p("employees", "1,200", "https://a.example.org/x"),
                           p("employees", "1200", "https://b.example.net/y")], SITE, status=status)
    assert [d["confidence"] for d in out] == ["high", "high"] and not any(d["conflict"] for d in out)


def test_same_site_twice_is_not_independent():
    out = V.review_points([p("employees", "48", "https://a.example.org/x"),
                           p("employees", "48", "https://www.a.example.org/y")], SITE, status=status)
    assert [d["confidence"] for d in out] == ["medium", "medium"]


def test_conflict_marks_all_and_keeps_both():
    out = V.review_points([p("employees", "48", "https://a.example.org/x"),
                           p("employees", "55", f"{SITE}/careers")], SITE, status=status)
    assert len(out) == 2 and all(d["conflict"] for d in out)


def test_blocked_and_rejected_are_dropped_trusted_is_high():
    out = V.review_points([p("founded", "2016", "https://blocked.example.net/x"),
                           p("founded", "2016", "https://news.example.org/x", citation="rejected"),
                           p("location", "Espoo", "https://trusted.example.org/x")], SITE, status=status)
    assert len(out) == 1 and out[0]["domain_status"] == "trusted" and out[0]["confidence"] == "high"


def test_feedback_drops_a_site():
    assert V.dropped_sites("Please drop news.example.org, it is a blog.") == {"example.org"}
    out = V.review_points([p("founded", "2016", "https://news.example.org/x"), p("location", "Espoo", f"{SITE}/a")],
                          SITE, feedback="drop news.example.org", status=status)
    assert [d["field_id"] for d in out] == ["location"]


def test_site_of_country_domains():
    assert V.site_of("https://news.bbc.co.uk/x") == "bbc.co.uk"
    assert V.site_of("https://www.example.com/x") == "example.com"
