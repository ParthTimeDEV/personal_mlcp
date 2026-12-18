"""atlas/v2/extract.py: rule-based data points with the citation guard (sachi.md Task 3)."""
from datetime import datetime
from types import SimpleNamespace

from atlas.v2 import extract as X

SITE = "https://www.rotodyne.example.com"
ABOUT = ("Rotodyne Example Oy is headquartered in Espoo, Finland. The company was founded in 2016 as a university "
         "spin-off. Today it employs 48 people. Rotodyne Example holds 15 granted patents on rotary heating.")
NEWS = ("Other news. Kompressor Ltd was founded in 1990 and has 900 employees. "
        "Rotodyne Example, based in Espoo, now has 55 employees after its Series A.")


def doc(url, text, published=None):
    return SimpleNamespace(url=url, text=text, title="t", channel="company_website",
                           published_at=published, retrieved_at=datetime(2026, 12, 1))


def no_pii(_):
    return False


def by_field(points):
    out = {}
    for p in points:
        out.setdefault(p["field_id"], []).append(p)
    return out


def test_rules_find_the_clear_fields_on_the_company_site():
    pts = by_field(X.extract_points("Rotodyne Example Oy", [doc(f"{SITE}/about", ABOUT)], SITE, no_pii))
    assert pts["location"][0]["value"] == "Espoo, Finland"
    assert pts["founded"][0]["value"] == "2016"
    assert pts["company_type"][0]["value"] == "spin-off"
    assert pts["employees"][0]["value"] == "48"
    assert pts["patent_count"][0]["value"] == "15"
    assert pts["website"][0]["value"] == SITE


def test_every_point_passes_the_citation_guard():
    for p in X.extract_points("Rotodyne Example Oy", [doc(f"{SITE}/about", ABOUT)], SITE, no_pii):
        assert X.quote_found(p["quote"], ABOUT) and len(p["quote"]) <= X.QUOTE_MAX
        if p["field_id"] != "website":
            assert p["value"].lower() in p["quote"].lower()
        assert p["source_url"] == f"{SITE}/about"
        assert (p["confidence"], p["domain_status"], p["conflict"], p["citation"]) == ("low", "new", False, "pending")
        assert p["source_date"] == "2026-12-01"


def test_third_party_pages_only_count_sentences_naming_the_company():
    pts = by_field(X.extract_points("Rotodyne Example Oy", [doc("https://news.example.org/a", NEWS)], SITE, no_pii))
    assert [p["value"] for p in pts["employees"]] == ["55"]
    assert "founded" not in pts                              # 1990 belongs to another company
    assert pts["location"][0]["value"] == "Espoo"


def test_quote_with_personal_data_is_dropped_not_edited():
    text = "Rotodyne Example Oy was founded in 2016 by Jane Doe."
    pts = X.extract_points("Rotodyne Example Oy", [doc(f"{SITE}/a", text)], SITE, lambda q: "Jane Doe" in q)
    assert not [p for p in pts if p["field_id"] == "founded"]


def test_guard_rejects_a_quote_not_in_the_text():
    assert not X.quote_found("founded in 2017", ABOUT)
    assert X.quote_found("founded  in\n2016", ABOUT)


def test_long_sentence_quote_is_cut_around_the_value():
    sentence = "Intro words " * 30 + "Rotodyne Example was founded in 2016 and " + "more words " * 30 + "end."
    pts = X.extract_points("Rotodyne Example", [doc(f"{SITE}/a", sentence)], SITE, no_pii)
    founded = [p for p in pts if p["field_id"] == "founded"][0]
    assert len(founded["quote"]) <= 200 and "founded in 2016" in founded["quote"]


def test_future_years_and_empty_documents_are_ignored():
    assert X.extract_points("Acme", [doc(f"{SITE}/a", "Acme was founded in 2099.")], SITE, no_pii) == [
        p for p in X.extract_points("Acme", [doc(f"{SITE}/a", "Acme was founded in 2099.")], SITE, no_pii)
        if p["field_id"] == "website"]
    assert X.extract_points("Acme", [doc(f"{SITE}/a", "")], SITE, no_pii) == []


def test_real_scrubber_drops_names():
    assert X.contains_personal_data("Contact John Smith at john@acme.example")
    assert not X.contains_personal_data("The company was founded in 2016.")
