"""atlas/v2/planner.py: plan without a model, and feedback changes the plan (sachi.md Task 8)."""
import pytest

from atlas.v2 import fields as F
from atlas.v2 import planner as P


def test_base_plan_from_templates():
    plan = P.base_plan("Rotodyne Example Oy", "https://www.rotodyne.example.com/about", "high temperature heat")
    assert plan["field_ids"] == F.research_field_ids()
    assert plan["queries"][0] == '"Rotodyne Example Oy" high temperature heat'
    assert '"Rotodyne Example Oy" patent' in plan["queries"]
    assert "site:rotodyne.example.com about" in plan["queries"]
    assert plan["channels"] == list(P.DEFAULT_CHANNELS) and "web_search" not in plan["channels"]
    assert len(plan["queries"]) <= P.MAX_QUERIES and len(set(plan["queries"])) == len(plan["queries"])


def test_no_personal_or_assessment_fields():
    plan = P.base_plan("Acme")
    assert not set(plan["field_ids"]) & F.PERSONAL_FIELD_IDS
    assert "advantages" not in plan["field_ids"]


def test_empty_company_is_an_error():
    with pytest.raises(ValueError):
        P.base_plan("  ")


def test_feedback_focus_moves_fields_first_and_adds_queries():
    plan = P.plan_parts("Acme", feedback="Focus on patents and investors.")
    assert plan["field_ids"][:2] == ["investors", "patent_count"]
    assert plan["queries"][0].startswith('"Acme"')
    assert plan != P.plan_parts("Acme")


def test_feedback_drops_channels_and_fields():
    plan = P.plan_parts("Acme", feedback="Skip news. Drop revenue.")
    assert "gdelt" not in plan["channels"]
    assert "revenue" not in plan["field_ids"] and "location" in plan["field_ids"]


def test_feedback_only_and_quoted_queries():
    plan = P.plan_parts("Acme", feedback='Only the website. Search for "hydrogen compressor".')
    assert plan["channels"] == ["company_website"]
    assert plan["queries"][0] == '"Acme" hydrogen compressor'
    plan = P.plan_parts("Acme", feedback="Only efficiency and lifetime")
    assert plan["field_ids"] == ["efficiency", "lifetime"]


def test_feedback_can_add_web_search_but_never_linkedin_or_personal():
    plan = P.plan_parts("Acme", feedback="Use web search too. Add LinkedIn. Find the CEO and contact.")
    assert "web_search" in plan["channels"] and "linkedin" not in plan["channels"]
    assert not set(plan["field_ids"]) & F.PERSONAL_FIELD_IDS


def test_plan_needs_the_contract_model():
    from types import SimpleNamespace
    job = SimpleNamespace(company="Acme", website=None, focus=None)
    try:
        import atlas.v2.models  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError):
            P.plan(job)
    else:
        assert P.plan(job).field_ids == F.research_field_ids()
