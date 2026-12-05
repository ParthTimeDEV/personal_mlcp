"""The fact brain: picks which existing sentences of an article are worth showing as key facts.

Owner: Sachi. It selects sentences; it never writes, rewrites or shortens one.

    configure(mode="rules", threshold=0.5, candidates=6, shown=3)
    score_sentences(sentences, context=None) -> list[ScoredSentence]          # same order as the input
    select_facts(scored, keep=3, candidates=6, threshold=0.5) -> (facts, candidates)
    BrainNotAvailable                                                         # brain mode asked for, model cannot load

Mode "rules" (the default) leaves extraction exactly as before; atlas/extract.py only calls the brain in mode "brain".
In mode "brain" the weights (weights/fact_scorer_v1.joblib) and the embedding model must load, or BrainNotAvailable is
raised. There is no fallback to the old rules.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from pydantic import BaseModel, Field

MODEL_NAME = "fact_scorer_v1"
WEIGHTS = Path(__file__).resolve().parent / "weights" / f"{MODEL_NAME}.joblib"
MODES = ("rules", "brain")
NEAR_DUPLICATE = 92            # RapidFuzz token_set_ratio at or above this counts as the same sentence


class BrainNotAvailable(RuntimeError):
    """Brain mode is on but the trained weights or the embedding model cannot be loaded."""


class ScoredSentence(BaseModel):
    text: str
    score: float = Field(ge=0.0, le=1.0)
    keep: bool
    reasons: list[str] = []


_state: dict = {"mode": "rules", "threshold": 0.5, "candidates": 6, "shown": 3, "scorer": None, "model": None}


def configure(mode: str = "rules", threshold: float = 0.5, candidates: int = 6, shown: int = 3) -> None:
    """Called by run.py from settings. In brain mode the model is loaded now, so a broken setup stops the run at start."""
    if mode not in MODES:
        raise ValueError(f"fact_brain must be one of {MODES}, not {mode!r}")
    if not 0.0 <= float(threshold) <= 1.0:
        raise ValueError("fact_threshold must be between 0 and 1")
    if int(shown) < 0 or int(candidates) < int(shown):
        raise ValueError("need 0 <= facts_shown <= fact_candidates_kept")
    _state.update(mode=mode, threshold=float(threshold), candidates=int(candidates), shown=int(shown))
    if mode == "brain" and _state["scorer"] is None:
        _load()


def settings() -> dict:
    """The current mode, threshold, candidates, shown and model name (read by atlas/extract.py)."""
    return {k: _state[k] for k in ("mode", "threshold", "candidates", "shown", "model")}


def _load(path: Path = WEIGHTS) -> None:
    import joblib
    import numpy as np
    from atlas.brain import embed as E
    from atlas.brain.features import FEATURE_NAMES

    if not path.exists():
        raise BrainNotAvailable(f"fact brain weights not found at {path}. Train them with "
                                "'python -m atlas.brain.train' or set fact_brain to 'rules'.")
    try:
        bundle = joblib.load(path)
    except Exception as exc:                                   # a corrupt or incompatible file
        raise BrainNotAvailable(f"cannot read {path}: {exc}") from exc
    want = bundle.get("embedding", {}).get("name")
    have = E.model_info()["name"]
    if want != have:
        raise BrainNotAvailable(f"weights were trained on embedding {want!r} but the embedder is {have!r}; retrain.")
    if bundle.get("feature_names") != list(FEATURE_NAMES):
        raise BrainNotAvailable("weights were trained with a different grammar feature list; retrain.")
    try:
        E.embed(["warm up"])                                   # loads the ONNX model now, not in the middle of a run
    except E.EmbeddingUnavailable as exc:
        raise BrainNotAvailable(f"embedding model unavailable: {exc}") from exc
    scaler, clf = bundle["scaler"], bundle["classifier"]

    def scorer(texts: list[str], contexts: list[Optional[dict]]):
        from atlas.brain.train import build_matrix
        X = build_matrix(texts, [c or {} for c in contexts])
        return np.clip(clf.predict_proba(scaler.transform(X))[:, 1], 0.0, 1.0)

    _state.update(scorer=scorer, model=bundle.get("model", MODEL_NAME))


def _use_scorer(fn: Optional[Callable], name: str = "fake") -> None:
    """Tests only: plug in a scorer fn(texts, contexts) -> array of floats in 0..1, or None to unload."""
    _state.update(scorer=fn, model=name if fn else None)


def score_sentences(sentences: list[str], context: Optional[dict] = None) -> list[ScoredSentence]:
    """Hard rules first (score 0.0, keep False, the rule's codes), then the model for the rest in one batch:
    keep = score >= threshold, otherwise reasons ["low_score"]. Same order and same text as the input."""
    from atlas.brain.rules import hard_reject
    if _state["scorer"] is None:
        _load()
    threshold = _state["threshold"]
    out: list[Optional[ScoredSentence]] = [None] * len(sentences)
    todo = []
    for i, s in enumerate(sentences):
        reasons = hard_reject(s, context)
        if reasons:
            out[i] = ScoredSentence(text=s, score=0.0, keep=False, reasons=reasons)
        else:
            todo.append(i)
    if todo:
        from atlas.brain import embed as E
        try:
            scores = _state["scorer"]([sentences[i] for i in todo], [context] * len(todo))
        except E.EmbeddingUnavailable as exc:
            raise BrainNotAvailable(f"embedding model unavailable: {exc}") from exc
        for i, sc in zip(todo, scores):
            sc = float(min(1.0, max(0.0, sc)))
            keep = sc >= threshold
            out[i] = ScoredSentence(text=sentences[i], score=round(sc, 6), keep=keep, reasons=[] if keep else ["low_score"])
    return out  # type: ignore[return-value]


def select_facts(scored: list[ScoredSentence], keep: int = 3, candidates: int = 6,
                 threshold: float = 0.5) -> tuple[list[ScoredSentence], list[ScoredSentence]]:
    """(facts, candidates). Candidates: the best `candidates` by score with near duplicates dropped. Facts: the best
    `keep` of those that are kept and at or above `threshold`. Ties keep the article's order."""
    from rapidfuzz import fuzz
    ranked = sorted(enumerate(scored), key=lambda p: (-p[1].score, p[0]))
    distinct: list[ScoredSentence] = []
    for _, s in ranked:
        if any(fuzz.token_set_ratio(s.text, d.text) >= NEAR_DUPLICATE for d in distinct):
            continue
        distinct.append(s)
    facts = [s for s in distinct if s.keep and s.score >= threshold][:max(0, keep)]
    return facts, distinct[:max(0, candidates)]
