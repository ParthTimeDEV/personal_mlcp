"""Public API of the fact brain (atlas/brain/__init__.py)."""
import numpy as np
import pytest

import atlas.brain as brain
from atlas.brain import BrainNotAvailable, ScoredSentence, configure, score_sentences, select_facts
from atlas.brain import embed as E


@pytest.fixture(autouse=True)
def reset():
    yield
    brain._use_scorer(None)
    brain._state.update(mode="rules", threshold=0.5, candidates=6, shown=3)
    E.use_backend("real")


def fake_scorer(texts, contexts):
    """Scores by how many digits a sentence has: enough to check ordering without a model."""
    return np.array([min(1.0, sum(ch.isdigit() for ch in t) / 10) for t in texts])


SENTENCES = [
    "What Is a Heatless Desiccant Air Dryer?",
    "Kaeser launched the DSG series from 125 to 250 hp.",
    "Burckhardt Compression won two orders worth $140 million in 2026.",
    "Compressor fluid does much more than lubricate.",
    "Subscribe to our newsletter",
    "Kaeser launched its DSG series from 125 to 250 hp.",
]


def test_rules_first_then_model_same_order_and_text():
    brain._use_scorer(fake_scorer)
    out = score_sentences(SENTENCES, {"company": "Kaeser", "title": None})
    assert [s.text for s in out] == SENTENCES
    assert out[0] == ScoredSentence(text=SENTENCES[0], score=0.0, keep=False, reasons=["question"])
    assert out[4].reasons[0] == "page_text" and out[4].score == 0.0
    assert out[1].keep and out[1].reasons == []
    assert not out[3].keep and out[3].reasons == ["low_score"]


def test_model_called_once_per_list():
    calls = []

    def counting(texts, contexts):
        calls.append(len(texts))
        return np.full(len(texts), 0.7)

    brain._use_scorer(counting)
    score_sentences(SENTENCES * 5)
    assert len(calls) == 1


def test_threshold_from_configure():
    brain._use_scorer(fake_scorer)
    configure("rules", threshold=0.95)
    out = score_sentences(["Kaeser launched the DSG series from 125 to 250 hp."])     # 6 digits: 0.6
    assert out[0].score == 0.6 and not out[0].keep and out[0].reasons == ["low_score"]


def test_select_facts_ranks_and_drops_near_duplicates():
    brain._use_scorer(fake_scorer)
    scored = score_sentences(SENTENCES)
    facts, cands = select_facts(scored, keep=3, candidates=6, threshold=0.5)
    texts = [c.text for c in cands]
    assert texts[0] == SENTENCES[2]                                       # most digits
    assert not (SENTENCES[1] in texts and SENTENCES[5] in texts)          # near copies: only one stays
    assert all(f.keep and f.score >= 0.5 for f in facts)
    assert [f.text for f in facts] == [SENTENCES[2], SENTENCES[1]] and len(cands) == 5
    assert select_facts(scored, keep=1, candidates=2)[1] == cands[:2]


def test_select_facts_empty():
    assert select_facts([]) == ([], [])


def test_brain_mode_without_weights_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(brain, "WEIGHTS", tmp_path / "missing.joblib")
    with pytest.raises(BrainNotAvailable, match="weights not found"):
        brain._load(brain.WEIGHTS)


def test_configure_brain_loads_or_raises(tmp_path):
    with pytest.raises(BrainNotAvailable):
        brain._load(tmp_path / "missing.joblib")
    with pytest.raises(ValueError):
        configure("magic")
    with pytest.raises(ValueError):
        configure("rules", shown=7, candidates=6)


def test_trained_weights_load_and_embedder_mismatch_is_refused(tmp_path):
    from atlas.brain import train as T
    E.use_backend("hashing")
    T.train(synthetic_only=True, out=tmp_path)
    brain._load(tmp_path / "fact_scorer_v1.joblib")
    out = score_sentences(["Norvane Air Systems opened a 90,000-square-foot plant in Ohio in May 2026."])
    assert 0.0 <= out[0].score <= 1.0
    brain._use_scorer(None)
    E.use_backend("real")                                  # weights trained on hashing, embedder now the real model
    with pytest.raises(BrainNotAvailable, match="retrain"):
        brain._load(tmp_path / "fact_scorer_v1.joblib")


def test_embedding_failure_becomes_brain_not_available():
    def broken(texts, contexts):
        raise E.EmbeddingUnavailable("no model")

    brain._use_scorer(broken)
    with pytest.raises(BrainNotAvailable, match="embedding model unavailable"):
        score_sentences(["Kaeser opened a plant in 2026."])
