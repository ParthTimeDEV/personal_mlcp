"""The fact brain inside extraction (atlas/extract.py): off = today's output, on = picks among the page's own sentences."""
import sys

import numpy as np
import pytest

import atlas.brain as brain
from atlas import extract as X
from atlas.extract import _candidate_sentences, extract_item
from tests.test_extract import BODY, make_html, make_page, make_source


@pytest.fixture(autouse=True)
def reset():
    yield
    brain._use_scorer(None)
    brain._state.update(mode="rules", threshold=0.5, candidates=6, shown=3)


def prefers_numbers(texts, contexts):
    return np.array([min(1.0, 0.2 + 0.15 * sum(ch.isdigit() for ch in t)) for t in texts])


def test_rules_mode_is_unchanged():
    page, source = make_page(make_html()), make_source()
    before = extract_item(page, source)
    brain._use_scorer(prefers_numbers)                     # imported and loaded, but mode is "rules"
    after = extract_item(page, source)
    assert after == before
    assert after.fact_candidates == [] and after.fact_model is None


def test_brain_off_when_module_not_imported(monkeypatch):
    monkeypatch.delitem(sys.modules, "atlas.brain", raising=False)
    assert X._brain() is None


def test_brain_mode_picks_from_page_sentences_and_stores_candidates():
    brain._use_scorer(prefers_numbers, name="fact_scorer_test")
    brain._state.update(mode="brain", threshold=0.5, candidates=6, shown=3)
    item = extract_item(make_page(make_html()), make_source())
    assert item.fact_model == "fact_scorer_test"
    page_sentences = set(_candidate_sentences(X.scrub(BODY.replace("<p>", "").replace("</p>", "\n")) or ""))
    assert item.key_facts and item.key_facts[0].startswith("The new unit delivers 500 cfm at 125 psi")
    assert 1 <= len(item.fact_candidates) <= 6
    assert [c.text for c in item.fact_candidates if c.kept] == item.key_facts
    for c in item.fact_candidates:
        assert len(c.text) <= 200 and c.text in page_sentences
        if c.kept:
            assert c.reasons == [] and c.score >= 0.5
    assert any("page_text" in c.reasons for c in item.fact_candidates) or len(item.fact_candidates) < 6
    dump = item.model_dump_json()
    assert "Acme Compressors announced a new oil-free" in dump and "<article>" not in dump    # sentences, not the page


def test_brain_mode_no_passing_sentence_gives_no_facts():
    brain._use_scorer(lambda t, c: np.zeros(len(t)))
    brain._state.update(mode="brain")
    item = extract_item(make_page(make_html()), make_source())
    assert item.key_facts == [] and item.fact_candidates
    assert all(not c.kept and c.reasons for c in item.fact_candidates)


def test_brain_mode_never_stores_a_removed_name():
    body = ("<p>Acme Compressors said John Smith will lead the new compressor plant in Texas from 2027.</p>" + BODY)
    brain._use_scorer(prefers_numbers)
    brain._state.update(mode="brain")
    item = extract_item(make_page(make_html(title="John Smith to lead Acme compressor plant", body=body)), make_source())
    assert "John Smith" not in item.model_dump_json() and "Smith" not in item.model_dump_json()


def test_brain_mode_missing_model_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(brain, "WEIGHTS", tmp_path / "missing.joblib")
    brain._state.update(mode="brain", scorer=None)
    monkeypatch.setattr(brain._load, "__defaults__", (tmp_path / "missing.joblib",))
    with pytest.raises(brain.BrainNotAvailable):
        extract_item(make_page(make_html()), make_source())


def test_candidate_definition():
    text = ("Acme opened a plant in Ohio.\nSHORT LABEL IN CAPITALS HERE\nCookie settings and copyright notice.\n"
            "Acme opened a plant in Ohio.\nTiny.\n" + "Acme " + "runs the plant " * 30 + "end.")
    out = _candidate_sentences(text, title="Acme opened a plant in Ohio")
    assert len(out) == 1                                   # title piece, capitals, boilerplate and short ones dropped
    assert out[0].startswith("Acme runs the plant") and out[0].endswith("…") and len(out[0]) <= 200
