"""Extraction for Version 2: turn collected documents into data points (value, source link, short quote, date).

Owner: Sachi (sachi.md Task 3). Engine contract (00_PARENT.md 4.3):

    extract(job, documents) -> list[DataPoint]

Rules only, for the fields that sources state plainly: location, founded, company_type, employees, website,
patent_count. llm.complete is used only after a model is approved (parent rule 4), so the other fields stay
"to complete" for now.

Citation guard: a data point is kept only if its quote is found word for word in the document text (spacing
aside) and its value is found in its quote. A quote is at most 200 characters, cut on word boundaries around
the value. A quote that contains personal data (a name, an e-mail, a phone number; checked with the Version 1
scrubber) is dropped, not edited, because an edited quote would no longer match its source.

New data points start as confidence "low", domain_status "new", conflict False, citation "pending"; review.py
sets the real values. Document text is only read here, never stored (parent rule 5).
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, Iterable, Optional
from urllib.parse import urlsplit

QUOTE_MAX = 200
YEAR = r"(1[89]\d{2}|20\d{2})"

COMPANY_TYPES = (
    (re.compile(r"\bspin[- ]?(?:off|out)\b", re.I), "spin-off"),
    (re.compile(r"\b(?:publicly (?:traded|listed)|listed on the [A-Z][\w ]{1,30}(?:stock )?exchange|"
                r"(?:NASDAQ|NYSE|LSE|Euronext)[: ]+[A-Z]{1,5})\b", re.I), "stock market listed"),
    (re.compile(r"\bprivately[- ]held\b|\bprivate company\b", re.I), "private"),
    (re.compile(r"\b(?:a |wholly[- ]owned )?subsidiary of\b", re.I), "subsidiary"),
    (re.compile(r"\bstart-?up\b", re.I), "start-up"),
)
FOUNDED = (
    re.compile(r"\b(?:founded|established|incorporated|started|launched)\b[^.?!]{0,40}?\b" + YEAR + r"\b", re.I),
    re.compile(r"\bsince\s+" + YEAR + r"\b", re.I),
    re.compile(r"\b" + YEAR + r"\s*[-–:,]?\s*(?:founded|established|company founded)\b", re.I),
)
EMPLOYEES = (
    re.compile(r"\b(\d{1,3}(?:[,.]\d{3})+|\d{1,6})\s*\+?\s*(?:full[- ]time\s+)?(?:employees|staff|people|"
               r"team members|engineers and staff)\b", re.I),
    re.compile(r"\bteam of\s+(?:over\s+|more than\s+|about\s+|around\s+)?(\d{1,6})\b", re.I),
    re.compile(r"\bemploys\s+(?:over\s+|more than\s+|about\s+|around\s+)?(\d{1,3}(?:[,.]\d{3})+|\d{1,6})\b", re.I),
)
LOCATION = (
    re.compile(r"\b(?:headquartered|based|located|registered)\s+in\s+((?:[A-Z][\w.'’-]+)(?:(?:,\s*|\s+)"
               r"(?:[A-Z][\w.'’-]+|am|an|de|del|la|le|upon|on)){0,4})"),
    re.compile(r"\bheadquarters\s+(?:is |are )?in\s+((?:[A-Z][\w.'’-]+)(?:(?:,\s*|\s+)[A-Z][\w.'’-]+){0,4})"),
)
PATENTS = (
    re.compile(r"\b(\d{1,4})\s+(?:granted\s+|issued\s+|registered\s+|pending\s+)?patents?\b", re.I),
    re.compile(r"\bpatent portfolio of\s+(?:over\s+|more than\s+)?(\d{1,4})\b", re.I),
    re.compile(r"\bholds?\s+(?:over\s+|more than\s+)?(\d{1,4})\s+patents?\b", re.I),
)
LOCATION_STOP = {"The", "This", "Our", "We", "In", "Its", "A", "An", "Both", "Each", "All"}


def _norm_space(text: str) -> str:
    return " ".join((text or "").split())


def _sentences(text: str) -> list[str]:
    flat = _norm_space(text)
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])", flat) if s]


def cut_quote(sentence: str, start: int, end: int, limit: int = QUOTE_MAX) -> str:
    """At most `limit` characters of `sentence` around [start, end), cut on word boundaries, never cutting
    the value itself."""
    if len(sentence) <= limit:
        return sentence
    if end - start >= limit:
        return sentence[start:start + limit]
    spare = limit - (end - start)
    left = max(0, start - spare // 2)
    right = min(len(sentence), left + limit)
    left = max(0, right - limit)
    piece = sentence[left:right]
    if left > 0 and " " in piece[: start - left]:
        piece = piece[piece.index(" ") + 1:]
    if right < len(sentence) and " " in piece[(end - left):]:
        piece = piece[: piece.rindex(" ")]
    return piece.strip()


def quote_found(quote: str, text: str) -> bool:
    """Citation guard: the quote appears in the text word for word, ignoring spacing differences."""
    q = _norm_space(quote)
    return bool(q) and q in _norm_space(text)


def _clean_location(raw: str) -> Optional[str]:
    words = raw.strip(" ,.").split()
    while words and words[-1].strip(",") in LOCATION_STOP:
        words.pop()
    value = " ".join(words).strip(" ,.")
    return value if value and value.split()[0] not in LOCATION_STOP else None


def _number(raw: str) -> str:
    return raw.replace(",", "").replace(".", "") if re.fullmatch(r"\d{1,3}(?:[,.]\d{3})+", raw) else raw


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value)[:10] or None


def _find(field_id: str, sentence: str) -> Iterable[tuple[str, int, int]]:
    """(value, start, end) matches of one field in one sentence; start/end cover the evidence in the sentence."""
    if field_id == "founded":
        for rx in FOUNDED:
            for m in rx.finditer(sentence):
                year = m.group(1)
                if int(year) <= datetime.now().year:
                    yield year, m.start(), m.end()
    elif field_id == "employees":
        for rx in EMPLOYEES:
            for m in rx.finditer(sentence):
                n = _number(m.group(1))
                if 0 < int(n) < 1_000_000:
                    yield n, m.start(), m.end()
    elif field_id == "location":
        for rx in LOCATION:
            for m in rx.finditer(sentence):
                place = _clean_location(m.group(1))
                if place:
                    yield place, m.start(1), m.start(1) + len(place)
    elif field_id == "company_type":
        for rx, label in COMPANY_TYPES:
            for m in rx.finditer(sentence):
                yield label, m.start(), m.end()
    elif field_id == "patent_count":
        for rx in PATENTS:
            for m in rx.finditer(sentence):
                if 0 < int(m.group(1)) < 10_000:
                    yield m.group(1), m.start(), m.end()


RULE_FIELDS = ("location", "founded", "company_type", "employees", "patent_count")


def _mentions_company(sentence: str, company: str) -> bool:
    first = company.split()[0].lower() if company else ""
    return bool(first) and first in sentence.lower()


def points_from_document(company: str, doc, website: Optional[str] = None,
                         has_personal_data: Optional[Callable[[str], bool]] = None) -> list[dict]:
    """Data points (as dicts) from one document. `doc` needs url, text, published_at/retrieved_at.
    Sentences on the company's own website count without naming the company; elsewhere the sentence must
    name it, so facts about other companies on a news page are not taken."""
    text = getattr(doc, "text", None) or ""
    url = getattr(doc, "url", None) or ""
    if not text or not url:
        return []
    own_site = _same_site(url, website)
    date = _iso(getattr(doc, "published_at", None)) or _iso(getattr(doc, "retrieved_at", None))
    personal = has_personal_data or contains_personal_data
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        if not own_site and not _mentions_company(sentence, company):
            continue
        for field_id in RULE_FIELDS:
            for value, start, end in _find(field_id, sentence):
                quote = cut_quote(sentence, start, end)
                if (field_id, value) in seen or value.lower() not in quote.lower():
                    continue
                if not quote_found(quote, text) or personal(quote):
                    continue
                seen.add((field_id, value))
                out.append(_point(field_id, value, url, quote, date))
    if own_site and website:
        first = next(iter(_sentences(text)), "")
        quote = cut_quote(first, 0, min(len(first), 1)) if first else ""
        if quote and quote_found(quote, text) and not personal(quote):
            out.append(_point("website", _root(url), url, quote, date))
    return out


def _point(field_id: str, value: str, url: str, quote: str, date: Optional[str]) -> dict:
    return {"field_id": field_id, "value": value, "source_url": url, "quote": quote[:QUOTE_MAX],
            "source_date": date, "confidence": "low", "domain_status": "new", "conflict": False,
            "citation": "pending"}


def _host(url: Optional[str]) -> str:
    if not url:
        return ""
    return (urlsplit(url if "//" in url else f"//{url}").hostname or "").lower().removeprefix("www.")


def _same_site(url: str, website: Optional[str]) -> bool:
    a, b = _host(url), _host(website)
    return bool(a and b) and (a == b or a.endswith("." + b))


def _root(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme or 'https'}://{parts.netloc}"


def contains_personal_data(text: str) -> bool:
    """True when the Version 1 scrubber would change the text (a name, an e-mail, a phone number)."""
    from atlas.extract import scrub
    return scrub(text) != text


def extract_points(company: str, documents, website: Optional[str] = None,
                   has_personal_data: Optional[Callable[[str], bool]] = None) -> list[dict]:
    """Data points (as dicts) from all documents, one per (field, value, source). Same value from two sources
    gives two points, so review.py can count independent sources."""
    out: list[dict] = []
    for doc in documents or []:
        out.extend(points_from_document(company, doc, website, has_personal_data))
    return out


def extract(job, documents):
    """Engine step: DataPoints for job.company from the collected documents."""
    from atlas.v2.models import DataPoint
    return [DataPoint(**p) for p in extract_points(job.company, documents, getattr(job, "website", None))]
