"""Hard rules (atlas/brain/rules.py) against real examples from parent4.md 4.1 and our own runs."""
import json
from pathlib import Path

import pytest

from atlas.brain.rules import RULE_CODES, hard_reject

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "brain_examples.json").read_text(encoding="utf-8"))
ITEMS = FIXTURE["items"]
GOOD = [x for x in ITEMS if x["label"] == "good"]
RULE_BAD = [x for x in ITEMS if x["label"] == "bad" and x["bad_reason"] in RULE_CODES]


def test_fixture_size():
    real = [x for x in ITEMS if x["origin"] != "parent4 4.1"]
    assert len(real) >= 40
    assert any(x["origin"] == "parent4 4.1" for x in ITEMS)


@pytest.mark.parametrize("item", GOOD, ids=[x["id"] for x in GOOD])
def test_good_examples_are_never_rejected(item):
    assert hard_reject(item["text"]) == []


def test_bad_examples_mostly_caught_with_the_right_code():
    hits = sum(x["bad_reason"] in hard_reject(x["text"]) for x in RULE_BAD)
    assert hits / len(RULE_BAD) >= 0.80


def test_rules_never_return_model_only_codes():
    for x in ITEMS:
        assert not {"off_topic", "no_detail", "low_score"} & set(hard_reject(x["text"]))


@pytest.mark.parametrize("text,code", [
    ("What Is a Heatless Desiccant Air Dryer?", "question"),
    ("How to size a compressor for a brewery", "question"),
    ("Learn how the R2000 panel cuts energy use by 12%.", "how_to_advice"),
    ("You can cut leaks by 20% with a quarterly audit.", "how_to_advice"),
    ("In this article we will explain dew point ratings.", "how_to_advice"),
    ("Contact Quincy Compressor to find the right vacuum pump.", "how_to_advice"),
    ("Exotic Automation offers a comprehensive portfolio of solutions for every plant.", "advertising"),
    ("They regret his departure and wish him all the best.", "vague_reference"),
    ("These models are available air- and water-cooled.", "vague_reference"),
    ("The P300 AC joins the recently introduced Polaris P750 as part of", "cut_off"),
    ("“A 30% savings is fairly likely, but not for every machine.", "cut_off"),
    ("<PERSON> will join the company on Oct.", "cut_off"),
    ("Benefits of Blower Purge Desiccant Dryers", "cut_off"),
    ("- A single point of contact for efficient communication", "cut_off"),
    ("The new &amp; improved dryer ships in May.", "cut_off"),
    ("For more information, visit https://www.example.com.", "page_text"),
    ("Subscribe to our newsletter", "page_text"),
    ("Call 555-123-4567 for a quote today.", "page_text"),
])
def test_each_rule_fires(text, code):
    assert code in hard_reject(text)


@pytest.mark.parametrize("text", [
    # "you" inside a quote is someone else's words, not advice to the reader
    "Hitachi Global Air Power received the “Caught YOU Doing Something Good” award on April 9, 2026.",
    "“We built this for you,” said the plant manager as Kaeser opened its 40,000-square-foot Virginia site.",
    # sales words next to a dated event stay news
    "Hitachi Global Air Power, an industry leader in compressed air, announced a $20 million expansion in 2026.",
    # "We are encouraged" is not "we will show you"
    "FS-Elliott launched the Polaris P300 AC, an air-cooled centrifugal compressor.",
    "It is Atlas Copco's first Z range assembly line in Rock Hill, South Carolina.",
    "The award was presented September 24 in Merrillville, Indiana.",
])
def test_careful_rules_leave_good_sentences_alone(text):
    assert hard_reject(text) == []


def test_empty_and_order():
    assert hard_reject("") == ["cut_off"]
    assert hard_reject("How critical is your compressor?") == ["question", "how_to_advice"]


def test_context_company_counts_as_a_name():
    s = "It also added a dedicated training center on-site."
    assert "vague_reference" in hard_reject(s)
    assert "vague_reference" in hard_reject(s, {"company": "Kaeser"})            # company not in the sentence
    assert hard_reject("It is Kaeser's largest plant.", {"company": "Kaeser"}) == []
