"""Grammar features (atlas/brain/features.py) on 20 hand-checked sentences."""
import numpy as np
import pytest

from atlas.brain.features import FEATURE_NAMES, feature_matrix, features

CTX = {"company": "Atlas Copco", "title": "Hitachi Global Air Power hosts congressman at Michigan City plant"}

# sentence, the features that must be 1.0, the features that must be 0.0 (hand-checked)
CASES = [
    ("FS-Elliott launched the Polaris P300 AC, an air-cooled centrifugal air compressor.",
     ["has_named_subject", "has_main_verb", "has_object_or_number", "ends_with_punctuation"],
     ["is_question", "second_person", "starts_imperative", "starts_pronoun_or_demonstrative"]),
    ("Kaeser Compressors launched its redesigned DSG series from 125 to 250 horsepower (hp).",
     ["has_named_subject", "has_number", "has_main_verb"], ["has_quote", "mentions_company"]),
    ("These 125, 150, 175 hp models are available air- and water-cooled.",
     ["starts_pronoun_or_demonstrative", "has_number"], ["has_named_subject", "mentions_title_company"]),
    ("What Is a Heatless Desiccant Air Dryer?", ["is_question", "ends_with_punctuation"], ["starts_imperative"]),
    ("Explore the role modern compressor controls can play.", ["starts_imperative"], ["has_named_entity", "has_number"]),
    ("You can cut leaks with a quarterly audit.", ["second_person"], ["starts_imperative", "has_named_subject"]),
    ("And the plant kept running.", ["starts_conjunction", "has_main_verb"], ["has_number", "has_named_entity"]),
    ("Burckhardt Compression has secured two orders worth $40 million for Petrobras in Brazil.",
     ["has_named_subject", "has_date_or_money", "has_number"], ["second_person", "first_person_plural"]),
    ("“We built this for you,” said the plant manager.", ["has_quote", "second_person", "first_person_plural"], []),
    ("<PERSON> will join the company on Oct.", ["has_placeholder"], ["has_quote"]),
    ("Benefits of Blower Purge Desiccant Dryers", [], ["ends_with_punctuation", "has_main_verb"]),
    ("Efficiency matters to every operation.", ["has_main_verb"], ["has_named_entity", "has_number", "has_date_or_money"]),
    ("It also added a dedicated training center on-site.", ["starts_pronoun_or_demonstrative"], ["has_named_entity"]),
    ("Our experts were on site to complete the installation.", ["first_person_plural"], ["has_named_subject"]),
    ("Atlas Copco opened a plant in Rock Hill, South Carolina on March 3, 2026.",
     ["mentions_company", "has_date_or_money", "has_named_subject"], ["mentions_title_company"]),
    ("Install an air receiver tank near the compressor.", ["starts_imperative"], ["mentions_company"]),
    ("How critical is your centrifugal air compressor?", ["is_question", "second_person"], []),
    ("The company has delivered more than 5,000 systems.", ["has_number", "has_main_verb"], ["has_named_entity"]),
    ("Hitachi Global Air Power hosted a tour of its Michigan City plant.",
     ["mentions_title_company", "has_named_subject"], ["mentions_company"]),
    ("- Liberty Systems is moving its headquarters to Texas.", ["has_named_subject", "ends_with_punctuation"],
     ["starts_pronoun_or_demonstrative"]),
]


def test_feature_names_fixed_and_complete():
    f = features("Kaeser opened a plant.")
    assert list(f) == FEATURE_NAMES
    assert len(FEATURE_NAMES) == len(set(FEATURE_NAMES))
    assert all(isinstance(v, float) for v in f.values())


@pytest.mark.parametrize("text,ones,zeros", CASES, ids=[c[0][:30] for c in CASES])
def test_hand_checked(text, ones, zeros):
    f = features(text, CTX)
    for name in ones:
        assert f[name] == 1.0, name
    for name in zeros:
        assert f[name] == 0.0, name


def test_matrix_matches_single_calls():
    texts = [c[0] for c in CASES]
    m = feature_matrix(texts, [CTX] * len(texts))
    assert m.shape == (20, len(FEATURE_NAMES))
    for i in (0, 9, 19):
        assert np.allclose(m[i], [features(texts[i], CTX)[n] for n in FEATURE_NAMES])


def test_scaled_counts_and_empty():
    f = features("x" * 50)
    assert 0 < f["n_chars"] <= 2.0
    assert feature_matrix([]).shape == (0, len(FEATURE_NAMES))
    assert features("")["n_tokens"] == 0.0
