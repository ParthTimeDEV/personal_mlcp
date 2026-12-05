"""Turns a sentences file (pool_real.json) into pool.js, which index.html loads by itself.

    python tools/label/make_pool_js.py POOL.json

Run it once when the sentences file is ready, then commit pool.js. Teammates never see the sentences file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def build(pool: dict) -> str:
    return "// Made by make_pool_js.py. Do not edit by hand.\nwindow.POOL = " + json.dumps(pool, ensure_ascii=False, indent=1) + ";\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    pool = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    out = Path(__file__).with_name("pool.js")
    out.write_text(build(pool), encoding="utf-8")
    print(f"Wrote {out} with {len(pool.get('items', []))} sentences (pool_id {pool.get('pool_id')}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
