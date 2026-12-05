"""Atlas Copco and its own brands (config/own_brands.yaml). Owner: Nikhil.

An item whose company is one of these is "Atlas Copco's own news": still read and shown, but left out of the
competitor lists, the brief and the Companies comparison.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

CONFIG = "config/own_brands.yaml"
ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=4)
def own_brands(path: str = CONFIG) -> tuple[str, ...]:
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not p.exists():
        raise FileNotFoundError(f"{path} is missing: the list of Atlas Copco's own brands is needed to tell own news from competitors'")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return tuple(str(n).strip() for n in data.get("own_brands", []) if str(n).strip())


def is_own_brand(company: Optional[str], path: str = CONFIG) -> bool:
    """True when `company` is Atlas Copco or one of its brands (the name may carry a suffix such as 'LLC' or 'Compressors')."""
    name = (company or "").casefold().strip()
    if not name:
        return False
    return any(re.match(rf"{re.escape(brand.casefold())}(?!\w)", name) for brand in own_brands(path))
