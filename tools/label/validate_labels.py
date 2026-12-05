"""Checks a labels file exported by the labelling page against its sentences file.

    python tools/label/validate_labels.py POOL.json LABELS.json [--require-complete]

Exit code 0 when the file is valid, 1 when there are problems (each is printed). Importable: validate(pool, labels).
"""
from __future__ import annotations

import json
import sys

NAMES = {"nikhil", "ragini", "sachi", "parth"}
REASONS = {"question", "how_to_advice", "advertising", "vague_reference", "cut_off", "page_text", "off_topic", "no_detail"}
LABELS = {"good", "bad", "unsure"}


def validate(pool: dict, labels: dict, require_complete: bool = False) -> list[str]:
    """Problems found in a labels file; an empty list means it is valid."""
    problems: list[str] = []
    if not isinstance(labels, dict) or not isinstance(labels.get("labels"), list):
        return ["not a labels file (no labels list)"]
    who = str(labels.get("labeller", "")).lower()
    if who not in NAMES:
        problems.append(f"unknown labeller {labels.get('labeller')!r}")
    if labels.get("pool_id") != pool.get("pool_id"):
        problems.append(f"pool_id {labels.get('pool_id')!r} does not match the sentences file {pool.get('pool_id')!r}")
    mine = {i["id"] for i in pool.get("items", []) if i.get("assigned_to") in (who, "all")}
    seen: set[str] = set()
    for n, entry in enumerate(labels["labels"], 1):
        item_id = entry.get("id")
        if item_id in seen:
            problems.append(f"label {n}: {item_id} appears twice")
        seen.add(item_id)
        if item_id not in mine:
            problems.append(f"label {n}: {item_id} is not one of {who}'s sentences")
        label, reason = entry.get("label"), entry.get("bad_reason")
        if label not in LABELS:
            problems.append(f"label {n}: invalid label {label!r}")
        elif label == "bad" and reason not in REASONS:
            problems.append(f"label {n}: a bad label needs one of the eight reasons, got {reason!r}")
        elif label != "bad" and reason is not None:
            problems.append(f"label {n}: bad_reason must be empty unless the label is bad")
    if require_complete:
        missing = sorted(mine - seen)
        if missing:
            problems.append(f"{len(missing)} of {who}'s sentences are not labelled, for example {missing[:3]}")
    return problems


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        print(__doc__)
        return 2
    with open(args[0], encoding="utf-8") as fh:
        pool = json.load(fh)
    with open(args[1], encoding="utf-8") as fh:
        labels = json.load(fh)
    problems = validate(pool, labels, "--require-complete" in argv)
    for p in problems:
        print("PROBLEM:", p)
    if not problems:
        print(f"OK: {len(labels['labels'])} labels from {labels.get('labeller')}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
