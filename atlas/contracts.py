"""Writes a JSON Schema for every shared data shape into docs/schemas/.

    python -m atlas.contracts            # write the schemas
    python -m atlas.contracts --check    # exit 1 if the files in docs/schemas/ are out of date

Owner: Nikhil. The schemas are what the team codes against (parent4.md section 6); a test keeps them in step with the models.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from atlas import models as m

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "docs" / "schemas"

SHAPES: dict[str, type[BaseModel]] = {
    "Item": m.Item,
    "FactCandidate": m.FactCandidate,
    "ScoutSettings": m.ScoutSettings,
    "SearchResponse": m.SearchResponse,
    "AccessVerdict": m.AccessVerdict,
    "PoolFile": m.PoolFile,
    "LabelsFile": m.LabelsFile,
    "SyntheticFile": m.SyntheticFile,
    "DatasetFile": m.DatasetFile,
    "PredictionsFile": m.PredictionsFile,
    "BlockedReport": m.BlockedReport,
    "Shortlist": m.Shortlist,
    "ReviewsFile": m.ReviewsFile,
}


def render(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


def write_all(directory: Path = SCHEMA_DIR) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in SHAPES.items():
        path = directory / f"{name}.schema.json"
        path.write_text(render(model), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def out_of_date(directory: Path = SCHEMA_DIR) -> list[str]:
    stale = []
    for name, model in SHAPES.items():
        path = directory / f"{name}.schema.json"
        if not path.exists() or path.read_text(encoding="utf-8").replace("\r\n", "\n") != render(model):
            stale.append(name)
    return stale


def main(argv: list[str]) -> int:
    if "--check" in argv:
        stale = out_of_date()
        for name in stale:
            print(f"out of date: {name}")
        return 1 if stale else 0
    for path in write_all():
        print("wrote", path.relative_to(SCHEMA_DIR.parent.parent))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
