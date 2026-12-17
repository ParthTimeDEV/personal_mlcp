"""The research planner for Version 2: which fields to research, which search queries, which channels.

Owner: Sachi (sachi.md Task 8). Engine contract (00_PARENT.md 4.3):

    plan(job, feedback=None) -> ResearchPlan(field_ids, queries, channels)

It works without any AI model: fields come from atlas.v2.fields, queries from fixed templates filled with the
company name, website and focus. Reviewer feedback after a CP1 rejection changes the plan (see apply_feedback).
When an approved model exists (llm.is_placeholder() is False) it may add queries; until then nothing is sent.

Personal-data fields (ceo, contact) are never planned (parent rule 3). The assessment and value blocks are
drafted later by assess.py from the data points, so they are not research targets either.

Channel ids follow config/v2/profile.yaml (Parth): company_website, gdelt, sec_edgar, trade_rss_feeds,
web_search. web_search is off unless asked for, because it spends shared search credits. LinkedIn and blocked
sites are never planned, whatever the feedback says.
"""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlsplit

from atlas.v2 import fields as F
from atlas.v2 import llm

DEFAULT_CHANNELS = ("company_website", "gdelt", "sec_edgar", "trade_rss_feeds")
KNOWN_CHANNELS = DEFAULT_CHANNELS + ("web_search",)
NEVER_CHANNELS = ("linkedin",)
MAX_QUERIES = 20

# Query templates per field group. {c} = company name in quotes; field ids decide which groups are used.
QUERY_TEMPLATES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("location", "founded", "company_type"), "{c} founded headquarters"),
    (("employees",), "{c} employees team size"),
    (("revenue", "investment", "investment_phase", "investors"), "{c} funding round investors"),
    (("revenue",), "{c} annual revenue"),
    (("products_in_operation", "customers"), "{c} pilot installation customer"),
    (("looking_for",), "{c} partnership seeking investment"),
    (("patent_count", "ip_people"), "{c} patent"),
    (("main_product", "other_products"), "{c} product"),
    (("target_market",), "{c} market industry"),
    (("product_cost", "running_cost"), "{c} price cost"),
    (("production_capacity",), "{c} production capacity units per year"),
    (("operating_principle", "materials"), "{c} technology how it works"),
    (("efficiency", "operating_conditions"), "{c} efficiency pressure temperature specifications"),
    (("lifetime", "maintenance"), "{c} lifetime maintenance service"),
)

# Words in feedback that point at fields. Matching is on whole words, lower case.
FIELD_WORDS: dict[str, tuple[str, ...]] = {
    "location": ("location", "headquarters", "hq", "city", "country"),
    "founded": ("founded", "founding", "age"),
    "company_type": ("type", "spin-off", "listed", "private"),
    "employees": ("employees", "staff", "headcount", "team"),
    "revenue": ("revenue", "turnover", "sales"),
    "investment": ("investment", "funding", "raised"),
    "investment_phase": ("phase", "series", "seed"),
    "investors": ("investors", "investor", "backers"),
    "products_in_operation": ("operation", "pilots", "installations", "installed"),
    "looking_for": ("looking", "seeking", "partners"),
    "patent_count": ("patent", "patents", "ip"),
    "ip_people": ("ip",),
    "main_product": ("product", "products"),
    "other_products": ("products", "portfolio"),
    "target_market": ("market", "markets", "industries"),
    "customers": ("customers", "clients"),
    "product_cost": ("cost", "price", "pricing"),
    "running_cost": ("opex", "running", "license"),
    "production_capacity": ("capacity", "production"),
    "operating_principle": ("principle", "technology", "how"),
    "efficiency": ("efficiency", "efficient"),
    "materials": ("materials", "material"),
    "operating_conditions": ("conditions", "pressure", "temperature", "flow"),
    "lifetime": ("lifetime", "lifespan", "durability"),
    "maintenance": ("maintenance", "service"),
    "website": ("website", "site"),
}
CHANNEL_WORDS: dict[str, tuple[str, ...]] = {
    "company_website": ("website", "homepage", "company site"),
    "gdelt": ("news", "gdelt"),
    "sec_edgar": ("sec", "edgar", "filings", "filing"),
    "trade_rss_feeds": ("trade press", "rss", "feeds", "trade"),
    "web_search": ("web search", "search engine", "internet search"),
}
DROP_WORDS = ("skip", "drop", "remove", "without", "no", "not", "exclude", "ignore", "stop")
ONLY_WORDS = ("only", "just")


def _company_query(company: str) -> str:
    return f'"{company.strip()}"'


def _domain(website: Optional[str]) -> Optional[str]:
    if not website:
        return None
    host = urlsplit(website if "//" in website else f"//{website}").hostname or ""
    return host.removeprefix("www.") or None


def base_plan(company: str, website: Optional[str] = None, focus: Optional[str] = None) -> dict:
    """The plan from fixed templates, before feedback: {field_ids, queries, channels}."""
    if not company or not company.strip():
        raise ValueError("company name is empty")
    field_ids = F.research_field_ids()
    c = _company_query(company)
    queries: list[str] = []
    if focus and focus.strip():
        queries.append(f"{c} {focus.strip()}")
    for ids, template in QUERY_TEMPLATES:
        if any(i in field_ids for i in ids):
            queries.append(template.format(c=c))
    domain = _domain(website)
    if domain:
        queries.append(f"site:{domain} about")
    return {"field_ids": field_ids, "queries": _dedupe(queries)[:MAX_QUERIES], "channels": list(DEFAULT_CHANNELS)}


def _dedupe(values: list[str]) -> list[str]:
    seen, out = set(), []
    for v in values:
        key = " ".join(v.lower().split())
        if key and key not in seen:
            seen.add(key)
            out.append(v)
    return out


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.;\n]+", text) if s.strip()]


def _has(words: tuple[str, ...], sentence: str) -> bool:
    return any(re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", sentence) for w in words)


def apply_feedback(plan: dict, feedback: Optional[str], company: str) -> dict:
    """Change the plan from the reviewer's text. Per sentence of the feedback:
    - quoted text ("...") becomes an extra query with the company name;
    - a drop word (skip, no, without, ...) with channel or field words removes those channels or fields;
    - "only" with field words keeps just those fields; with channel words keeps just those channels;
    - otherwise field words move those fields to the front and add their queries, and channel words add channels.
    Personal fields and LinkedIn never come back in, whatever the feedback says."""
    if not feedback or not feedback.strip():
        return plan
    field_ids = list(plan["field_ids"])
    queries = list(plan["queries"])
    channels = list(plan["channels"])
    c = _company_query(company)
    allowed_fields = set(F.research_field_ids())

    for quoted in re.findall(r"[\"“]([^\"”]{2,80})[\"”]", feedback):
        queries.insert(0, f"{c} {quoted.strip()}")

    for sentence in _sentences(feedback.lower()):
        named_fields = [f for f, words in FIELD_WORDS.items() if f in allowed_fields and _has(words, sentence)]
        named_channels = [ch for ch, words in CHANNEL_WORDS.items() if _has(words, sentence)]
        if _has(DROP_WORDS, sentence):
            channels = [ch for ch in channels if ch not in named_channels]
            if not named_channels:
                field_ids = [f for f in field_ids if f not in named_fields]
            continue
        if _has(ONLY_WORDS, sentence):
            if named_fields:
                field_ids = [f for f in F.FIELD_IDS if f in named_fields]
            if named_channels:
                channels = [ch for ch in KNOWN_CHANNELS if ch in named_channels]
            continue
        for ch in named_channels:
            if ch not in channels:
                channels.append(ch)
        if named_fields:
            for f in reversed([f for f in F.FIELD_IDS if f in named_fields]):
                if f in field_ids:
                    field_ids.remove(f)
                field_ids.insert(0, f)
            for ids, template in QUERY_TEMPLATES:
                if any(f in ids for f in named_fields):
                    queries.insert(0, template.format(c=c))

    field_ids = [f for f in field_ids if f in allowed_fields]
    channels = [ch for ch in channels if ch in KNOWN_CHANNELS and ch not in NEVER_CHANNELS]
    return {"field_ids": field_ids, "queries": _dedupe(queries)[:MAX_QUERIES], "channels": channels}


def plan_parts(company: str, website: Optional[str] = None, focus: Optional[str] = None,
               feedback: Optional[str] = None) -> dict:
    """{field_ids, queries, channels} for a company, with feedback applied. No model is used while
    llm.is_placeholder() is True (parent rule 4)."""
    plan = apply_feedback(base_plan(company, website, focus), feedback, company)
    if not llm.is_placeholder():                     # pragma: no cover - no approved model yet
        raise NotImplementedError("model-assisted planning is added once Atlas Copco approves a model")
    return plan


def plan(job, feedback: Optional[str] = None):
    """Engine step: the ResearchPlan for job.company (with job.website and job.focus)."""
    from atlas.v2.models import ResearchPlan
    return ResearchPlan(**plan_parts(job.company, getattr(job, "website", None), getattr(job, "focus", None),
                                     feedback))
