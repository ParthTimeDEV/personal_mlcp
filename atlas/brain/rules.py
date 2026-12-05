"""Hard rules for the fact brain: reject a sentence only when we are sure it is not a usable fact, and name the reason.

Owner: Sachi. The model decides everything the rules do not reject. The rules never return `off_topic` or `no_detail`
(those are for the model). Reason codes are the ones in parent4.md section 6.5.

    hard_reject(sentence, context=None) -> list[str]     # [] = not rejected; otherwise one or more reason codes

Precision comes first: every rule is narrow on purpose, and tests/test_brain_rules.py checks that no good example from our
own runs is rejected.
"""
from __future__ import annotations

import re
from typing import Optional

QUESTION = "question"
HOW_TO = "how_to_advice"
ADVERTISING = "advertising"
VAGUE = "vague_reference"
CUT_OFF = "cut_off"
PAGE_TEXT = "page_text"
RULE_CODES = (QUESTION, HOW_TO, ADVERTISING, VAGUE, CUT_OFF, PAGE_TEXT)

# ---------- helpers ----------

OPEN_QUOTES = "“‘\"'"
QUOTED = re.compile(r"“[^”]*”|\"[^\"]*\"")             # text inside quotes: someone else's words, not advice to the reader


def _strip(sentence: str) -> str:
    """Whitespace collapsed, a leading list bullet ("- ", "• ") removed."""
    text = " ".join(sentence.split())
    return re.sub(r"^[-•*·–]\s+", "", text)


def _outside_quotes(text: str) -> str:
    return QUOTED.sub(" ", text)


def _first_word(text: str) -> str:
    m = re.match(r"[" + re.escape(OPEN_QUOTES) + r"(\s]*([A-Za-z’']+)", text)
    return m.group(1).lower().replace("’", "'") if m else ""


def _has_name(text: str, context: Optional[dict]) -> bool:
    """True when the sentence names a company, product or brand: a capitalised word that is not the first word and not a
    common sentence word, a word with digits and letters (a model code), or the company from the context."""
    company = (context or {}).get("company")
    if company and company.lower() in text.lower():
        return True
    words = re.findall(r"[A-Za-z0-9][\w&®™.’'-]*", text)
    for n, w in enumerate(words):
        bare = w.strip(".’'®™")
        if re.search(r"[A-Za-z]", bare) and re.search(r"\d", bare):          # P300, SIGMA XG 40, R-513A
            return True
        if n > 0 and bare[:1].isupper() and bare.lower() not in _COMMON_CAPITALISED:
            return True
        if bare.isupper() and len(bare) >= 2 and bare.lower() not in _COMMON_CAPITALISED:   # ZEKS, BAUER, SMC
            return True
    return False


# Capitalised words that are not names (months, days, titles, units, pronoun "I").
_COMMON_CAPITALISED = {
    "i", "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "ceo", "cfo", "coo", "cto",
    "president", "chief", "officer", "director", "manager", "vice", "senior", "general", "board", "company", "group",
    "the", "a", "an", "it", "this", "these", "they", "he", "she", "we", "our", "us", "u.s", "usa", "hp", "kw", "cfm", "psi",
    "psig", "bar", "barg", "co", "inc", "llc", "ltd", "corp",
}

# ---------- rules ----------

INTERROGATIVES = {"what", "why", "how", "when", "where", "which", "who", "whom", "whose", "is", "are", "can", "could",
                  "should", "would", "will", "do", "does", "did", "has", "have"}


def _question(text: str) -> bool:
    plain = _outside_quotes(text).rstrip(" ”\"’')")
    if plain.endswith("?"):
        return True
    # "How to size a compressor" style headline with no question mark: interrogative start, one clause, no full stop
    first = _first_word(text)
    return (first in {"what", "why", "how", "which"} and "," not in text and not re.search(r"[.!]\s*$", text)
            and len(text.split()) <= 14)


TEASER = re.compile(
    r"\b(?:learn (?:how|why|what|more|about)|find out|in this (?:article|post|blog|guide|video|webinar|episode)|"
    r"read on|let'?s (?:look|explore|take)|we will (?:show|explain|look|discuss|cover|walk|explore)|"
    r"we'?ll (?:help|show|walk|explain)|we can (?:help|build|show)|this (?:video|webinar|guide|article) (?:walks|explains|shows|covers))\b",
    re.IGNORECASE,
)
SECOND_PERSON = re.compile(r"\b(?:you|your|you'?re|you'?ll|you'?ve|yours|yourself)\b", re.IGNORECASE)
IMPERATIVE_START = {
    "explore", "discover", "learn", "find", "watch", "read", "contact", "visit", "download", "join", "register", "subscribe",
    "click", "buy", "choose", "consider", "get", "make", "keep", "try", "ask", "request", "schedule", "compare", "check",
    "install", "replace", "open", "remove", "avoid", "ensure", "don't", "never", "always", "see", "meet", "upgrade",
    "follow", "listen", "tune",
}


def _how_to(text: str) -> bool:
    plain = _outside_quotes(text.replace("’", "'"))
    if TEASER.search(plain):
        return True
    if SECOND_PERSON.search(plain):          # the reader addressed directly: advice, not news
        return True
    return _first_word(text) in IMPERATIVE_START


AD_PHRASES = re.compile(
    r"\b(?:leading (?:provider|supplier|manufacturer) of|comprehensive (?:portfolio|range|suite) of (?:solutions|products)|"
    r"world[- ]class|best[- ]in[- ]class|state[- ]of[- ]the[- ]art|one[- ]stop[- ]shop|second to none|unmatched|unrivall?ed|"
    r"industry[- ]leading|trusted partner|legendary reliability|premier (?:provider|supplier|distributor))\b",
    re.IGNORECASE,
)
# News verbs that make a sentence with sales words still a report of something that happened.
NEWS_VERB = re.compile(
    r"\b(?:announc|launch|introduc|acquir|complet|appoint|named|award|receiv|host|open|expand|invest|sign|partner|order|"
    r"deliver|report|record|rebrand|join|hire|build|built|moving|move)\w*", re.IGNORECASE)
DATE_OR_NUMBER = re.compile(r"\d")


def _advertising(text: str) -> bool:
    return bool(AD_PHRASES.search(text)) and not NEWS_VERB.search(text) and not DATE_OR_NUMBER.search(text)


VAGUE_START = {"these", "those", "this", "it", "they", "he", "she", "there", "here", "as", "and", "but", "so", "its", "their",
               "his", "her", "them"}


def _vague(text: str, context: Optional[dict]) -> bool:
    return _first_word(text) in VAGUE_START and not _has_name(text, context)


STOPWORD_END = re.compile(
    r"\b(?:a|an|the|of|to|in|on|at|for|with|by|from|and|or|but|as|that|which|who|its|their|our|is|are|was|were|be|"
    r"has|have|had|will|would|can|this|these|than|into|about|including|such)\s*$", re.IGNORECASE)
MARKUP = re.compile(r"<[A-Za-z/][^>]*>|&[a-z]+;|&#\d+;|\{\{|\}\}|\[object|\bundefined\b|\bnull\b|\\n")
PLACEHOLDER = re.compile(r"<(?:PERSON|EMAIL|PHONE|CREDIT_CARD|IBAN_CODE|IP_ADDRESS|US_SSN)>")
END_PUNCT = re.compile(r"[.!?…][\"”’')\]]*$|[\"”’]$")


def _balanced(text: str) -> bool:
    if text.count("(") != text.count(")") or text.count("[") != text.count("]"):
        return False
    if text.count("“") != text.count("”"):
        return False
    return text.count('"') % 2 == 0


MONTH_ABBREV_END = re.compile(r"\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|No|Inc|Corp|Co|Ltd|St|Mr|Ms|Dr)\.$")


def _cut_off(text: str, bullet: bool = False) -> bool:
    if bullet and not END_PUNCT.search(text):          # "- A single point of contact for efficient communication"
        return True
    if MONTH_ABBREV_END.search(text):                    # the sentence splitter broke at "Oct." and the rest is lost
        return True
    if len(text.split()) < 4 and not END_PUNCT.search(text):
        return True
    if PLACEHOLDER.search(text) or MARKUP.search(text):
        return True
    if not _balanced(text):
        return True
    if re.match(r"^[a-z]", text) or re.match(r"^\d{1,2},\s", text):     # starts mid-sentence ("21, 2026, as Chief...")
        return True
    if not END_PUNCT.search(text):
        if STOPWORD_END.search(text):
            return True
        # a heading or label: no closing punctuation, short, mostly capitalised words ("Benefits of Blower Purge Dryers")
        words = re.findall(r"[A-Za-z][\w’'-]*", text)
        small = {"of", "and", "the", "a", "an", "for", "in", "on", "to", "with", "as", "at", "by", "or", "vs"}
        content = [w for w in words if w.lower() not in small]
        if words and len(words) <= 12 and content and sum(w[0].isupper() for w in content) / len(content) >= 0.8:
            return True
    return False


PAGE = re.compile(
    r"\b(?:cookies?|subscribe|newsletter|sign up|log in|login|privacy policy|terms of (?:use|service)|all rights reserved|"
    r"click here|read more|follow us|share this|back to top|skip to|accept all|copyright)\b|©|https?://|www\.\w|"
    r"for more information,? (?:visit|contact|call)|\b\d{3}[-. )]\d{3}[-. ]\d{4}\b",
    re.IGNORECASE,
)


def _page_text(text: str) -> bool:
    return bool(PAGE.search(_outside_quotes(text)))


# ---------- entry point ----------

def hard_reject(sentence: str, context: Optional[dict] = None) -> list[str]:
    """Reason codes for a sentence the rules are sure about, in a fixed order; [] when the model should decide.
    `context` may hold {"company": str | None, "title": str | None}."""
    raw = " ".join((sentence or "").split())
    text = _strip(raw)
    bullet = text != raw
    if not text:
        return [CUT_OFF]
    reasons = []
    if _page_text(text):
        reasons.append(PAGE_TEXT)
    if _question(text):
        reasons.append(QUESTION)
    if _cut_off(text, bullet):
        reasons.append(CUT_OFF)
    if _how_to(text):
        reasons.append(HOW_TO)
    if _advertising(text):
        reasons.append(ADVERTISING)
    if _vague(text, context):
        reasons.append(VAGUE)
    return reasons
