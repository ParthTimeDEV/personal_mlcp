"""Human review decisions kept in the Volume: which facts are approved or denied, which sources are confirmed.

settings/fact_decisions.json       {item_id: "approved" | "denied"}
settings/source_confirmations.json {source_id: "confirmed"}
settings/blocked_reviews.json      {story_id: {"status": "correct" | "wrong" | "unsure", "by": name, "at": time}}

A denied fact is left out of the next run's output and of every report. An approved fact is marked important.
Confirming a source records the team's decision only; it is not an Atlas Copco approval. Nothing is written to disk.
"""
from __future__ import annotations

from atlas import storage

FACT_DECISIONS = "settings/fact_decisions.json"
SOURCE_CONFIRMATIONS = "settings/source_confirmations.json"
FACT_VALUES = {"approved", "denied"}
BLOCKED_REVIEWS = "settings/blocked_reviews.json"
BLOCKED_STATUSES = {"correct", "wrong", "unsure"}


def _load(path: str) -> dict[str, str]:
    raw = storage.read_json_or_none(path)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path} in the Volume must hold a JSON object")
    return {str(k): str(v) for k, v in raw.items()}


def load_fact_decisions() -> dict[str, str]:
    return _load(FACT_DECISIONS)


def save_fact_decisions(decisions: dict[str, str]) -> None:
    bad = {v for v in decisions.values() if v not in FACT_VALUES}
    if bad:
        raise ValueError(f"fact decisions must be 'approved' or 'denied', got {sorted(bad)}")
    storage.write_json(FACT_DECISIONS, decisions)


def load_source_confirmations() -> dict[str, str]:
    return _load(SOURCE_CONFIRMATIONS)


def save_source_confirmations(confirmations: dict[str, str]) -> None:
    storage.write_json(SOURCE_CONFIRMATIONS, {k: "confirmed" for k, v in confirmations.items() if v == "confirmed"})


def without_denied(items: list, decisions: dict[str, str]) -> list:
    """The items that were not denied. Approved and undecided items stay."""
    return [i for i in items if decisions.get(i.id) != "denied"]


def load_blocked_reviews() -> dict[str, dict]:
    """story_id -> {"status", "by", "at"}: what people decided about stories gathered for blocked websites."""
    raw = storage.read_json_or_none(BLOCKED_REVIEWS)
    if raw is None:
        return {}
    from atlas.models import ReviewsFile
    return {k: v.model_dump() for k, v in ReviewsFile.model_validate(raw).root.items()}


def save_blocked_review(story_id: str, status: str, by: str) -> None:
    """Record a person's decision on one story. `status` must be correct, wrong or unsure; `by` is the person's name."""
    if status not in BLOCKED_STATUSES:
        raise ValueError(f"a review must be one of {sorted(BLOCKED_STATUSES)}, got {status!r}")
    if not story_id or not story_id.strip():
        raise ValueError("a review needs a story id")
    if not by or not by.strip():
        raise ValueError("a review needs the name of the person who made it")
    from atlas.models import utc_now_iso
    reviews = load_blocked_reviews()
    reviews[story_id.strip()] = {"status": status, "by": by.strip(), "at": utc_now_iso()}
    storage.write_json(BLOCKED_REVIEWS, reviews)


def without_wrong_stories(items: list, wrong_story_ids: set[str]) -> list:
    """Items of stories a person marked wrong are left out of the output and every report. An item that is not part of
    a blocked story (no `blocked_original_url` or no `evidence_grade`) is never removed by this."""
    return [i for i in items if not (i.story_id in wrong_story_ids and i.evidence_grade is not None)]


def wrong_story_ids(reviews: dict[str, dict]) -> set[str]:
    return {sid for sid, r in reviews.items() if r.get("status") == "wrong"}
