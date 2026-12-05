"""data/brain/synthetic.json: the 600 made-up examples (sachi4.md task S3)."""
import json
import re
from collections import Counter
from pathlib import Path

from rapidfuzz import fuzz, process

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "brain" / "synthetic.json").read_text(encoding="utf-8"))
ITEMS = DATA["items"]
CODES = ["question", "how_to_advice", "advertising", "vague_reference", "cut_off", "page_text", "off_topic", "no_detail"]
STYLES = {"acquisition", "product_launch", "expansion", "regulation", "partnership", "appointment", "financial_results",
          "product_spec", "event"}
KEYS = {"id", "text", "label", "bad_reason", "origin", "style", "hard_negative"}


def test_counts():
    labels = Counter(i["label"] for i in ITEMS)
    assert DATA["version"] == 1
    assert labels == {"good": 300, "bad": 300}


def test_schema_and_ids():
    ids = [i["id"] for i in ITEMS]
    assert len(ids) == len(set(ids))
    for i in ITEMS:
        assert set(i) == KEYS
        assert i["origin"] == "synthetic"
        assert isinstance(i["hard_negative"], bool)
        if i["label"] == "good":
            assert re.fullmatch(r"syn_g_\d{3}", i["id"]) and i["bad_reason"] is None and i["style"] in STYLES
            assert i["hard_negative"] is False
        else:
            assert re.fullmatch(r"syn_b_\d{3}", i["id"]) and i["bad_reason"] in CODES


def test_balance_per_code_and_style():
    per_code = Counter(i["bad_reason"] for i in ITEMS if i["label"] == "bad")
    assert set(per_code) == set(CODES)
    assert all(36 <= n <= 39 for n in per_code.values())
    per_style = Counter(i["style"] for i in ITEMS if i["label"] == "good")
    assert set(per_style) == STYLES and min(per_style.values()) >= 30


def test_hard_negatives():
    assert sum(i["hard_negative"] for i in ITEMS) >= 60


def test_length_and_content():
    for i in ITEMS:
        t = i["text"]
        assert 40 <= len(t) <= 200, i["id"]
        assert "@" not in t
        assert not re.fullmatch(r"[\d\s.,]+", t)
        assert "{" not in t and "}" not in t


def test_no_near_duplicates():
    texts = [i["text"] for i in ITEMS]
    for n, t in enumerate(texts[:-1]):
        hit = process.extractOne(t, texts[n + 1:], scorer=fuzz.token_set_ratio, score_cutoff=92)
        assert hit is None, (t, hit)


def test_generator_is_deterministic():
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_synthetic", ROOT / "data" / "brain" / "make_synthetic.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.build()["items"] == ITEMS
