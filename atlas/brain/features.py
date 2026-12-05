"""Grammar features for the fact brain, from spaCy en_core_web_sm.

Owner: Sachi.

    FEATURE_NAMES                                   # fixed order; the classifier's columns follow it
    features(sentence, context=None) -> dict[str, float]
    feature_matrix(sentences, contexts=None) -> np.ndarray   # shape (n, len(FEATURE_NAMES)), one spaCy pass

All values are floats. Counts are scaled to roughly 0..1 (tokens / 50, characters / 200) so they sit next to the embedding.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable, Optional

import numpy as np

FEATURE_NAMES = [
    "has_named_subject",       # subject is ORG, PRODUCT, GPE or a proper noun
    "has_named_entity",        # any ORG, PRODUCT, GPE, FAC, NORP or proper noun
    "has_main_verb",
    "has_object_or_number",
    "has_date_or_money",
    "has_number",
    "n_tokens",                # / 50
    "n_chars",                 # / 200
    "starts_pronoun_or_demonstrative",
    "starts_conjunction",
    "starts_imperative",
    "is_question",
    "second_person",
    "first_person_plural",
    "capitalised_share",
    "has_quote",
    "mentions_company",        # the context company
    "mentions_title_company",  # a proper noun from the article title
    "ends_with_punctuation",
    "has_placeholder",         # <PERSON>, <EMAIL> ...
]

NAMED = {"ORG", "PRODUCT", "GPE", "FAC", "NORP", "LOC"}
DEMONSTRATIVES = {"this", "these", "that", "those", "it", "they", "he", "she", "there", "here", "its", "their", "his", "her"}
CONJUNCTIONS = {"and", "but", "so", "or", "as", "yet", "because", "although", "however", "additionally", "also"}
SECOND = re.compile(r"\b(?:you|your|yours|yourself|you'?re|you'?ll|you'?ve)\b", re.IGNORECASE)
FIRST_PLURAL = re.compile(r"\b(?:we|our|ours|us|we'?ll|we'?re)\b", re.IGNORECASE)
QUOTE = re.compile(r"[“”\"]")
PLACEHOLDER = re.compile(r"<[A-Z_]+>")
_TITLE_STOP = {"the", "a", "an", "new", "how", "what", "why", "when", "which", "is", "are", "top", "best", "guide", "news",
               "compressed", "air", "compressor", "compressors", "industry", "report", "update"}
END = re.compile(r"[.!?…][\"”’')\]]*$")


@lru_cache(maxsize=1)
def _nlp():
    import spacy
    return spacy.load("en_core_web_sm", disable=["lemmatizer"])


def _clean(sentence: str) -> str:
    text = " ".join((sentence or "").split())
    text = re.sub(r"^[-•*·–]\s+", "", text)
    return PLACEHOLDER.sub("Someone", text)          # keep the parser from splitting "<PERSON>" into junk tokens


def _from_doc(raw: str, doc, context: Optional[dict]) -> dict[str, float]:
    context = context or {}
    toks = [t for t in doc if not t.is_space]
    words = [t for t in toks if t.is_alpha]
    first = next((t for t in toks if not t.is_punct), None)
    ents = list(doc.ents)

    subj_named = any(t.dep_ in ("nsubj", "nsubjpass") and (t.pos_ == "PROPN" or t.ent_type_ in NAMED) for t in toks)
    has_named = any(e.label_ in NAMED for e in ents) or any(t.pos_ == "PROPN" for t in toks[1:])
    main_verb = any(t.dep_ == "ROOT" and t.pos_ in ("VERB", "AUX") for t in toks) or any(t.pos_ == "VERB" for t in toks)
    obj_or_num = any(t.dep_ in ("dobj", "pobj", "attr", "oprd") for t in toks) or any(t.like_num for t in toks)
    date_money = any(e.label_ in ("DATE", "MONEY", "PERCENT", "QUANTITY", "TIME") for e in ents)
    imperative = bool(first is not None and first.tag_ == "VB" and first.dep_ == "ROOT")
    question = raw.rstrip(" ”\"’')").endswith("?") or (first is not None and first.tag_ in ("WDT", "WP", "WRB")
                                                        and first.dep_ != "nsubj" and "," not in raw)
    caps = sum(w.text[:1].isupper() for w in words[1:]) / max(1, len(words) - 1)

    company = (context.get("company") or "").strip().lower()
    title = context.get("title") or ""
    lead = re.match(r"\s*([A-Z][\w&.-]+)", title)            # the title's first word is usually the company
    title_name = lead.group(1).lower().rstrip(".") if lead and lead.group(1).lower() not in _TITLE_STOP else ""
    low = raw.lower()

    return {
        "has_named_subject": float(subj_named),
        "has_named_entity": float(has_named),
        "has_main_verb": float(main_verb),
        "has_object_or_number": float(obj_or_num),
        "has_date_or_money": float(date_money),
        "has_number": float(bool(re.search(r"\d", raw))),
        "n_tokens": min(len(toks), 100) / 50.0,
        "n_chars": min(len(raw), 400) / 200.0,
        "starts_pronoun_or_demonstrative": float(first is not None and first.lower_ in DEMONSTRATIVES),
        "starts_conjunction": float(first is not None and first.lower_ in CONJUNCTIONS),
        "starts_imperative": float(imperative),
        "is_question": float(bool(question)),
        "second_person": float(bool(SECOND.search(raw.replace("’", "'")))),
        "first_person_plural": float(bool(FIRST_PLURAL.search(raw.replace("’", "'")))),
        "capitalised_share": float(round(caps, 4)),
        "has_quote": float(bool(QUOTE.search(raw))),
        "mentions_company": float(bool(company) and company in low),
        "mentions_title_company": float(bool(title_name) and re.search(r"\b" + re.escape(title_name) + r"\b", low) is not None),
        "ends_with_punctuation": float(bool(END.search(raw))),
        "has_placeholder": float(bool(PLACEHOLDER.search(raw))),
    }


def features(sentence: str, context: Optional[dict] = None) -> dict[str, float]:
    raw = " ".join((sentence or "").split())
    return _from_doc(raw, _nlp()(_clean(raw)), context)


def feature_matrix(sentences: list[str], contexts: Optional[Iterable[Optional[dict]]] = None) -> np.ndarray:
    raws = [" ".join((s or "").split()) for s in sentences]
    ctxs = list(contexts) if contexts is not None else [None] * len(raws)
    rows = []
    for raw, doc, ctx in zip(raws, _nlp().pipe([_clean(r) for r in raws], batch_size=128), ctxs):
        f = _from_doc(raw, doc, ctx)
        rows.append([f[n] for n in FEATURE_NAMES])
    return np.asarray(rows, dtype=np.float32).reshape(len(raws), len(FEATURE_NAMES))
