"""The shared shapes of stage 4 (parent4.md section 6): old files still load, new files validate, schemas are current."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from atlas import contracts, models as m

ROOT = Path(__file__).resolve().parent.parent


def item_dict(**extra):
    base = dict(id="a" * 12, source_id="s", source_name="S", source_type="trade_news", source_url="https://e.com/a",
                licence_note="x", collected_at="2026-11-01T00:00:00Z", page_fingerprint="f")
    return {**base, **extra}


def test_an_old_item_without_the_new_fields_still_loads_with_empty_defaults():
    item = m.Item(**item_dict())
    assert item.fact_candidates == [] and item.fact_model is None
    assert item.evidence_grade is None and item.blocked_original_url is None


def test_an_old_output_file_without_any_stage_4_field_still_loads():
    old = {"run_id": "20261030T041113Z", "generated_at": "2026-10-30T04:11:13Z", "sources": [], "items": [item_dict()]}
    env = m.OutputEnvelope(**old)
    assert env.items[0].fact_candidates == [] and env.settings_used is None
    assert m.ScoutSettings(**{"regions": ["US"], "recent_months": 12}).fact_brain == "rules"


def test_the_new_settings_have_the_documented_defaults_and_limits():
    s = m.ScoutSettings()
    assert (s.fact_brain, s.fact_threshold, s.fact_candidates_kept, s.facts_shown) == ("rules", 0.5, 6, 3)
    assert s.blocked_pipeline_enabled is True and s.search_enabled is False
    assert (s.search_credits_per_run, s.search_credits_per_month) == (40, 900)
    assert (s.blocked_headlines_per_company, s.blocked_pages_per_company, s.find_sources_queries) == (5, 15, 5)
    with pytest.raises(ValidationError):
        m.ScoutSettings(facts_shown=9)
    with pytest.raises(ValidationError):
        m.ScoutSettings(fact_brain="magic")


def test_a_fact_candidate_is_limited_to_200_characters_and_a_score_to_0_to_1():
    m.FactCandidate(text="x" * 200, score=0.5, kept=True)
    with pytest.raises(ValidationError):
        m.FactCandidate(text="x" * 201)
    with pytest.raises(ValidationError):
        m.FactCandidate(text="ok", score=1.5)


def test_the_blocked_report_example_from_the_brief_validates():
    report = {"company": "Ingersoll Rand", "company_id": "ingersoll-rand", "blocked_source_id": "ingersoll_rand_news",
              "blocked_group": "B", "original_url": "https://www.irco.com/", "searched_at": "2026-12-08T00:00:00Z",
              "queries": ["q"], "credits_used": 16, "notes": ["n"],
              "stories": [{"story_id": "a1b2c3d4e5f6", "headline": "h", "headline_url": "https://e.com/h", "grade": "read",
                           "gathered_from": [
                               {"name": "Example", "url": "https://e.com/h", "domain": "e.com", "read": True, "item_id": "x", "why_not_read": None},
                               {"name": "Other", "url": "https://o.com/h", "domain": "o.com", "read": False, "item_id": None, "why_not_read": "no_terms_page"}],
                           "also_reported_by": ["o.com"], "independent_sites": 2, "item_ids": ["x"],
                           "review": {"status": "waiting", "by": None, "at": None}}]}
    assert m.BlockedReport(**report).stories[0].gathered_from[1].why_not_read == "no_terms_page"
    report["stories"][0]["grade"] = "great"
    with pytest.raises(ValidationError):
        m.BlockedReport(**report)


def test_the_labelling_files_follow_the_brief_and_the_sample_files_validate():
    tool = ROOT / "tools" / "label"
    pool = m.PoolFile(**json.loads((tool / "sample_pool.json").read_text(encoding="utf-8")))
    labels = m.LabelsFile(**json.loads((tool / "sample_labels.json").read_text(encoding="utf-8")))
    assert len(pool.items) == 14 and labels.labeller == "parth"
    with pytest.raises(ValidationError):
        m.LabelEntry(id="r", label="bad", bad_reason="rude", labelled_at="t")


def test_the_dataset_predictions_search_access_shortlist_and_review_shapes():
    m.DatasetFile(dataset_id="d", built_at="t", items=[dict(id="r_1", text="t", label="good", origin="real", split="test", weight=3.0)])
    with pytest.raises(ValidationError):
        m.DatasetItem(id="r_1", text="t", label="good", origin="synthetic", split="test", weight=1.0, agreement="all")
    m.PredictionsFile(model="rules_baseline", items=[dict(id="r_1", score=1.0, keep=True)])
    r = m.SearchResponse(query="q", provider="firecrawl", fetched_at="t", credits_used=2, from_cache=False,
                         results=[dict(title="t", url="https://e.com/a", domain="e.com")])
    assert r.results[0].description == ""
    m.AccessVerdict(url="https://e.com", domain="e.com", allowed=False, robots="allowed", terms="no_terms_page", reason="no_terms_page", checked_at="t")
    m.Shortlist(generated_at="t", candidates=[dict(candidate_id="c" * 12, name="n", url="https://e.com", domain="e.com", tier=3, why_wanted="w")])
    assert m.ReviewsFile({"abc": {"status": "correct", "by": "Parth", "at": "t"}}).root["abc"].by == "Parth"
    with pytest.raises(ValidationError):
        m.ReviewsFile({"abc": {"status": "waiting", "by": "P", "at": "t"}})


def test_the_json_schemas_in_the_repo_match_the_models():
    assert contracts.out_of_date() == []
    names = {p.name for p in (ROOT / "docs" / "schemas").glob("*.schema.json")}
    assert names == {f"{n}.schema.json" for n in contracts.SHAPES}
