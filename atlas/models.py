"""Shared data contracts for the whole pipeline.

Owner: Nikhil. Everyone imports from here. Do not redefine these classes elsewhere and do not change
a field without telling the owner: other people's code depends on exact names and types.

Persist with `obj.model_dump(mode="json")`. FetchedPage.html is excluded from dumps on purpose:
page text must never be stored.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, RootModel, StringConstraints

SourceType = Literal["competitor", "trade_news", "government"]
AccessMethod = Literal["rss", "api", "html"]
RobotsStatus = Literal["allowed", "disallowed", "unknown"]
TermsStatus = Literal["ok", "forbids_automation", "unknown"]
VettingStatus = Literal["working", "blocked", "needs_permission", "unreachable"]
ApprovalStatus = Literal["proposed", "approved", "blocked", "needs_permission"]
Label = Literal["fact", "claim"]

# ---- phase 2 ----
Region = Literal["US", "CA", "MX"]
EventType = Literal[
    "product_launch", "acquisition", "investment_expansion", "partnership",
    "regulation_standard", "appointment", "award", "event", "other",
]
DiscoveryMethod = Literal["seed", "outbound_link", "feed_autodiscovery", "search_api", "manual"]
CandidateStatus = Literal["new", "auto_vetted", "needs_review", "rejected_by_rules"]
SourceOrigin = Literal["manual", "discovered"]
SummaryKind = Literal["registered", "discovered", "fallback"]

KeyFact = Annotated[str, StringConstraints(max_length=200)]

# ---- phase 3: company discovery, validation, company profiles ----
CompanyMethod = Literal[
    "competitor_source", "alias_list", "ticker", "about_section", "headline", "structured_data", "org_mentions",
]
Confidence = Literal["high", "medium", "low"]
ValidationStatus = Literal["confirmed", "not_confirmed"]
Heading = Annotated[str, StringConstraints(max_length=120)]

# ---- stage 4: fact brain, blocked-website pipeline, search ----
EvidenceGrade = Literal["official", "read", "headline_only"]
BlockedGrade = EvidenceGrade
WhyNotRead = Literal["robots", "forbids_automation", "no_terms_page", "social_media", "error"]
ReviewStatus = Literal["waiting", "correct", "wrong", "unsure"]
LabelValue = Literal["good", "bad", "unsure"]
BadReason = Literal[
    "question", "how_to_advice", "advertising", "vague_reference", "cut_off", "page_text", "off_topic", "no_detail",
]
PoolGroup = Literal["kept_by_rules", "borderline", "rejected_by_rules"]
Labeller = Literal["nikhil", "ragini", "sachi", "parth"]


# ---------- helpers ----------

def new_run_id() -> str:
    """Run id format YYYYMMDDTHHMMSSZ (UTC)."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_item_id(source_url: str) -> str:
    """First 12 hex chars of sha256(source_url)."""
    return hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:12]


def make_fingerprint(main_text: str) -> str:
    """sha256 hex of the cleaned main text. Lets a later run skip unchanged pages."""
    return hashlib.sha256(main_text.encode("utf-8")).hexdigest()


# ---------- source register ----------

class Source(BaseModel):
    """One row of config/sources.yaml (copied to source_register/sources.json each run)."""

    source_id: str
    name: str
    url: str
    type: SourceType
    access_method: AccessMethod
    feed_url: Optional[str] = None
    item_url_pattern: Optional[str] = None  # regex for article links on an HTML list page
    robots_status: RobotsStatus
    terms_status: TermsStatus
    vetting_status: VettingStatus
    status: ApprovalStatus = "proposed"
    review_date: date
    region: str = "US"
    licence_note: str = "Public web page; facts and links only"
    crawl_delay: Optional[float] = None  # seconds, from robots.txt if present
    notes: str = ""
    origin: SourceOrigin = "manual"  # "discovered" = found by the scout engine, never auto-approved
    trust_score: Optional[int] = None  # 0-100, set for discovered sources


# ---------- input side (Ragini -> Sachi) ----------

class GateDecision(BaseModel):
    source_id: str
    allowed: bool
    reasons: list[str] = Field(default_factory=list)


class Refusal(BaseModel):
    """Anything we did not fetch, and why. Goes into the run log."""

    source_id: str
    url: Optional[str] = None
    reason: str
    at: str = Field(default_factory=utc_now_iso)


class FetchedPage(BaseModel):
    """A page held in memory only. html is excluded from every dump."""

    source_id: str
    url: str
    final_url: str
    status_code: int
    html: str = Field(exclude=True, repr=False)
    fetched_at: str = Field(default_factory=utc_now_iso)
    listing_title: Optional[str] = None  # title from the RSS entry / list page, if any
    listing_published: Optional[str] = None  # raw date string from the RSS entry / list page, if any
    via: AccessMethod = "html"


class CollectResult(BaseModel):
    source_id: str
    pages: list[FetchedPage] = Field(default_factory=list)
    refusals: list[Refusal] = Field(default_factory=list)
    listing_count: int = 0  # how many candidate item URLs the listing offered


class RawItem(BaseModel):
    """What is stored in raw/: metadata of what was collected. No page text."""

    source_id: str
    source_url: str
    title: Optional[str] = None
    published_at_raw: Optional[str] = None
    collected_at: str
    http_status: int
    via: AccessMethod


# ---------- engine side ----------

class FilterResult(BaseModel):
    compressor_related: bool
    north_america: bool
    credible_source: bool
    recent: bool
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    date_missing: bool = False


class FactCandidate(BaseModel):
    """One sentence the fact brain looked at, with its score and why it was kept or not."""

    text: str = Field(max_length=200)  # names removed
    score: Optional[float] = Field(default=None, ge=0, le=1)  # None when the brain is off
    kept: bool = False
    reasons: list[str] = Field(default_factory=list)  # hard-rule code(s) or "low_score"


class Item(BaseModel):
    """One evidence record. Built by extract (filter=None), tidied by clean, judged by filter."""

    id: str
    source_id: str
    source_name: str
    source_type: SourceType
    source_url: str
    licence_note: str
    collected_at: str
    published_at: Optional[str] = None  # ISO date YYYY-MM-DD, or None. Never guessed.
    title: Optional[str] = None
    company: Optional[str] = None
    product: Optional[str] = None
    technology: Optional[str] = None
    key_facts: list[KeyFact] = Field(default_factory=list)
    label: Label = "claim"
    filter: Optional[FilterResult] = None
    page_fingerprint: str
    personal_data_removed: bool = False

    # Signals computed by extract while the text is still in memory (the text is then dropped).
    matched_keywords: list[str] = Field(default_factory=list)
    mentions_us_location: bool = False
    industrial_hint: bool = False  # a flag only, never a gate

    # phase 2 (all optional, so phase 1 records stay valid)
    region: Optional[Region] = None  # where the item is about / from; None if unclear. Never guessed.
    event_type: Optional[EventType] = None
    story_id: Optional[str] = None  # set by the story clustering step
    via_fallback: bool = False  # True if collected because another source was refused
    fallback_for: Optional[str] = None  # source_id of the refused source this item substitutes for
    watch_matches: list[str] = Field(default_factory=list)  # watchlist names found in title/text

    # phase 3 (all optional, so phase 1 and 2 records stay valid)
    company_method: Optional[CompanyMethod] = None  # which rule found `company`
    company_confidence: Optional[Confidence] = None
    company_evidence: Optional[str] = Field(default=None, max_length=160)  # the short phrase that named it
    headings: list[Heading] = Field(default_factory=list)  # up to 5 page headings (h1-h3), scrubbed
    summary: Optional[str] = Field(default=None, max_length=300)  # the page's own meta description, scrubbed
    image_url: Optional[str] = None  # the page's og:image (a link only; the image is not copied)
    validation: Optional["Validation"] = None  # set by atlas.validate after the run

    # stage 4 (all optional, so earlier records stay valid)
    fact_candidates: list[FactCandidate] = Field(default_factory=list)
    fact_model: Optional[str] = None  # e.g. "fact_scorer_v1"; None = chosen by the rules
    evidence_grade: Optional[EvidenceGrade] = None
    blocked_original_url: Optional[str] = None  # the blocked page we never opened
    checked_by: Optional[str] = None  # a person marked this blocked-website story correct


class Validation(BaseModel):
    """Confirmed / Not confirmed, with the rule that decided it and the links that back it."""

    status: ValidationStatus = "not_confirmed"
    criteria_met: list[str] = Field(default_factory=list)  # e.g. "corroborated by 2 independent sources"
    reasons: list[str] = Field(default_factory=list)  # why it is not (yet) confirmed
    evidence_urls: list[str] = Field(default_factory=list)


class CleanResult(BaseModel):
    items: list[Item]
    duplicates_dropped: int = 0


# ---------- output ----------

class Scope(BaseModel):
    technology: str = "industrial compressors"
    region: str = "US"


class SourceSummary(BaseModel):
    source_id: str
    name: str
    status: VettingStatus
    items_collected: int = 0
    items_passed: int = 0
    note: Optional[str] = None  # e.g. why a source was blocked or errored
    kind: SummaryKind = "registered"
    fallback_for: Optional[str] = None  # for kind == "fallback": the refused source it stands in for


# ---------- phase 2: scout engine, settings, stories ----------

class WatchEntry(BaseModel):
    """A company, product or technology the scout keeps following, even if its own site is refused."""

    name: str
    kind: Literal["company", "product", "technology"] = "company"
    aliases: list[str] = Field(default_factory=list)
    follow_when_blocked: bool = True  # if its source is refused, look for coverage elsewhere


class ScoutSettings(BaseModel):
    """Everything the frontend can adjust. Defaults reproduce the phase 1 behaviour exactly.
    Stored as settings/scout_settings.json in the Volume; config/scout_settings.yaml holds the defaults."""

    # scope
    regions: list[Region] = Field(default_factory=lambda: ["US"])
    technologies: list[str] = Field(default_factory=list)  # labels from technologies.yaml; empty = all
    event_types: list[EventType] = Field(default_factory=list)  # empty = all
    # relevance filter
    recent_months: int = Field(12, ge=1, le=60)
    extra_compressor_keywords: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    require_industrial: bool = False
    # sources
    source_types: list[SourceType] = Field(default_factory=lambda: ["competitor", "trade_news", "government"])
    use_discovered_sources: bool = False
    min_trust_score: int = Field(70, ge=0, le=100)
    max_items_per_source: int = Field(20, ge=1, le=100)
    # scout engine
    discovery_enabled: bool = False
    search_api_enabled: bool = False  # phase 3: official search API (Firecrawl) for discovery; needs FIRECRAWL_API_KEY
    fallback_enabled: bool = True
    fallback_max_items_per_source: int = Field(40, ge=1, le=200)
    watchlist: list[WatchEntry] = Field(default_factory=list)
    # stage 4: fact brain
    fact_brain: Literal["rules", "brain"] = "rules"
    fact_threshold: float = Field(0.5, ge=0, le=1)
    fact_candidates_kept: int = Field(6, ge=3, le=10)
    facts_shown: int = Field(3, ge=1, le=5)
    # stage 4: blocked-website pipeline and search
    blocked_pipeline_enabled: bool = True
    search_enabled: bool = False  # off until a key is set and the team switches it on
    search_credits_per_run: int = Field(40, ge=0, le=500)
    search_credits_per_month: int = Field(900, ge=0, le=1000)
    blocked_headlines_per_company: int = Field(5, ge=1, le=10)
    blocked_pages_per_company: int = Field(15, ge=1, le=40)
    find_sources_queries: int = Field(5, ge=1, le=10)  # searches made by "Find more sources" (2 credits each)


class Candidate(BaseModel):
    """A source found by the scout engine. Stored in scout/candidates.json. Never `approved` automatically."""

    candidate_id: str  # first 12 hex chars of sha256(domain)
    name: str
    url: str
    domain: str
    type_guess: SourceType
    region: str = "US"
    discovered_via: DiscoveryMethod
    discovered_from: Optional[str] = None  # the page, seed file or query that led here
    discovered_at: str = Field(default_factory=utc_now_iso)
    access_method: AccessMethod = "rss"
    feed_url: Optional[str] = None
    item_url_pattern: Optional[str] = None
    robots_status: RobotsStatus = "unknown"
    terms_status: TermsStatus = "unknown"
    terms_url: Optional[str] = None
    terms_evidence: Optional[str] = Field(default=None, max_length=200)  # a short quote only
    public_ok: Optional[bool] = None  # public and logged-out
    newest_item_date: Optional[str] = None  # ISO date of the newest dated item seen
    relevance_sample: Optional[float] = Field(default=None, ge=0, le=1)  # share of sampled items that match a compressor keyword
    trust_score: int = Field(0, ge=0, le=100)
    trust_reasons: list[str] = Field(default_factory=list)  # one line per point awarded or withheld
    status: CandidateStatus = "new"
    usable: bool = False  # True only when every automatic rule passed; still needs a human decision
    notes: str = ""


class CandidateDecision(BaseModel):
    """A team member's decision on a candidate. Stored in scout/decisions.json. Not an Atlas Copco approval."""

    candidate_id: str
    decision: Literal["accepted", "rejected"]
    decided_by: str
    decided_at: str = Field(default_factory=utc_now_iso)
    note: str = ""


class StoryCluster(BaseModel):
    """Items from different sources about the same company / product / event."""

    story_id: str
    headline: str  # title of the earliest item
    company: Optional[str] = None
    product: Optional[str] = None
    event_type: Optional[EventType] = None
    item_ids: list[str]
    source_ids: list[str]
    first_published: Optional[str] = None
    last_published: Optional[str] = None
    via_fallback_count: int = 0


class OutputEnvelope(BaseModel):
    """output/poc_<run_id>.json. items = only the items that passed the filter."""

    run_id: str
    generated_at: str
    scope: Scope = Field(default_factory=Scope)
    sources: list[SourceSummary]
    items: list[Item]
    # phase 2 (optional, so phase 1 outputs stay valid)
    stories: list[StoryCluster] = Field(default_factory=list)
    settings_used: Optional[ScoutSettings] = None
    candidates_considered: int = 0


class CompanyContact(BaseModel):
    """A contact detail of a company (never of a person), read from the company's own website."""

    kind: Literal["email", "phone", "address", "website"]
    value: str = Field(max_length=300)
    found_on: list[str] = Field(default_factory=list)  # page URLs where it appeared
    method: Literal["structured_data", "mailto_link", "tel_link", "labelled_text", "address_tag", "register"] = "labelled_text"
    validation: Validation = Field(default_factory=Validation)


class CompanyImage(BaseModel):
    """A link to a logo or image. Only the logo is copied (to the Volume, for the company report)."""

    kind: Literal["logo", "image"]
    url: str
    source_url: str  # the page that pointed to it
    alt: Optional[str] = Field(default=None, max_length=160)
    stored_path: Optional[str] = None  # Volume path of the stored copy (logo only)


class CompanyProfile(BaseModel):
    """Everything known about one company in one run: its items, contacts, images and validation."""

    company_id: str  # slug, e.g. "kaeser-compressors"
    name: str
    website: Optional[str] = None
    item_ids: list[str] = Field(default_factory=list)
    confirmed_item_ids: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    story_ids: list[str] = Field(default_factory=list)
    event_types: dict[str, int] = Field(default_factory=dict)
    technologies: dict[str, int] = Field(default_factory=dict)
    regions: dict[str, int] = Field(default_factory=dict)
    products: list[str] = Field(default_factory=list)
    first_published: Optional[str] = None
    last_published: Optional[str] = None
    contacts: list[CompanyContact] = Field(default_factory=list)
    logo: Optional[CompanyImage] = None
    images: list[CompanyImage] = Field(default_factory=list)
    profile_status: str = "not read yet"  # what happened when the website was read (or why it was not)
    profile_fetched_at: Optional[str] = None
    is_own_brand: bool = False  # Atlas Copco or one of its brands: left out of competitor lists


class CompanyIndex(BaseModel):
    """companies/<run_id>/index.json: the company-wise view of one run."""

    run_id: str
    generated_at: str
    companies: list[CompanyProfile]
    unattributed_item_ids: list[str] = Field(default_factory=list)  # items with no company found
    criteria: list[str] = Field(default_factory=list)  # the validation rules used, in plain words


class RunLog(BaseModel):
    """logs/<run_id>.json. What ran, what was blocked and why. Never page content."""

    run_id: str
    started_at: str
    finished_at: Optional[str] = None
    gate_decisions: list[GateDecision] = Field(default_factory=list)
    refusals: list[Refusal] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # phase 2: discovery and switching findings (not errors)
    counts: dict[str, dict[str, int]] = Field(default_factory=dict)  # source_id -> {collected, clean, passed}


# ---------- stage 4: search and access ----------

class SearchResult(BaseModel):
    title: str
    url: str
    description: str = ""
    domain: str
    date_hint: Optional[str] = None


class SearchResponse(BaseModel):
    query: str
    provider: str
    fetched_at: str
    credits_used: int
    from_cache: bool
    results: list[SearchResult]


class AccessVerdict(BaseModel):
    """May we read this page? Social media, robots.txt and the website's terms decide."""

    url: str
    domain: str
    allowed: bool
    robots: RobotsStatus
    terms: Literal["ok", "forbids_automation", "no_terms_page", "unknown"]
    reason: str
    checked_at: str


# ---------- stage 4: labelling and training files ----------

class PoolItem(BaseModel):
    id: str
    text: str = Field(max_length=400)
    source_id: Optional[str] = None
    article_url: Optional[str] = None
    article_title: Optional[str] = None
    company: Optional[str] = None
    group: PoolGroup  # hidden in the labelling page
    kept_by_rules: bool
    rank_by_rules: Optional[int] = None
    shared: bool = False
    assigned_to: Literal["nikhil", "ragini", "sachi", "parth", "all"]


class PoolFile(BaseModel):
    """labelling/pool_real.json (the page reads the same data from tools/label/pool.js)."""

    pool_id: str
    created_at: str
    guide_version: int = 1
    items: list[PoolItem]


class LabelEntry(BaseModel):
    id: str
    label: LabelValue
    bad_reason: Optional[BadReason] = None  # set only when label == "bad"
    labelled_at: str


class LabelsFile(BaseModel):
    """labels_<name>.json, exported by the labelling page."""

    labeller: Labeller
    pool_id: str
    guide_version: int = 1
    exported_at: str
    labels: list[LabelEntry]


class SyntheticItem(BaseModel):
    id: str
    text: str = Field(max_length=200)
    label: Literal["good", "bad"]
    bad_reason: Optional[BadReason] = None
    origin: Literal["synthetic"] = "synthetic"
    style: str = ""
    hard_negative: bool = False


class SyntheticFile(BaseModel):
    version: int = 1
    items: list[SyntheticItem]


class DatasetItem(BaseModel):
    id: str
    text: str
    label: Literal["good", "bad"]
    bad_reason: Optional[BadReason] = None
    origin: Literal["real", "synthetic", "decision"]
    split: Literal["train", "test"]
    weight: float
    source_id: Optional[str] = None
    company: Optional[str] = None
    agreement: Optional[Literal["unanimous", "majority", "single"]] = None


class DatasetCounts(BaseModel):
    train: int = 0
    test: int = 0
    real: int = 0
    synthetic: int = 0


class DatasetFile(BaseModel):
    """labelling/dataset.json, built by Parth. Test items are always real."""

    dataset_id: str
    built_at: str
    guide_version: int = 1
    counts: DatasetCounts = Field(default_factory=DatasetCounts)
    items: list[DatasetItem]


class PredictionItem(BaseModel):
    id: str
    score: float = Field(ge=0, le=1)
    keep: bool
    reasons: list[str] = Field(default_factory=list)


class PredictionsFile(BaseModel):
    """labelling/predictions/<model>.json, written by the brain and by the rules baseline."""

    model: str
    threshold: float = 0.5
    items: list[PredictionItem]


# ---------- stage 4: blocked-website pipeline, shortlist, reviews ----------

class GatheredFrom(BaseModel):
    name: str
    url: str
    domain: str
    read: bool
    item_id: Optional[str] = None
    why_not_read: Optional[WhyNotRead] = None


class BlockedReview(BaseModel):
    status: ReviewStatus = "waiting"
    by: Optional[str] = None
    at: Optional[str] = None


class BlockedStory(BaseModel):
    story_id: str
    headline: str
    headline_url: Optional[str] = None
    grade: BlockedGrade
    gathered_from: list[GatheredFrom] = Field(default_factory=list)
    also_reported_by: list[str] = Field(default_factory=list)
    independent_sites: int = 0
    item_ids: list[str] = Field(default_factory=list)
    review: BlockedReview = Field(default_factory=BlockedReview)


class BlockedReport(BaseModel):
    """blocked/<run_id>/<company_id>.json: what was gathered about one company whose own website refuses us."""

    company: str
    company_id: str
    blocked_source_id: str
    blocked_group: str  # A to E, see atlas/blocked.py
    original_url: Optional[str] = None  # the blocked website; never opened
    searched_at: str
    queries: list[str] = Field(default_factory=list)
    credits_used: int = 0
    notes: list[str] = Field(default_factory=list)
    stories: list[BlockedStory] = Field(default_factory=list)


class ShortlistCandidate(BaseModel):
    candidate_id: str
    name: str
    url: str
    domain: str
    tier: int = Field(ge=1, le=5)
    why_wanted: str
    access: Literal["allowed", "not_allowed", "unknown"] = "unknown"
    trust_score: int = Field(0, ge=0, le=100)
    sample_headline: Optional[str] = None


class Shortlist(BaseModel):
    """scout/shortlist.json: the output of "Find more sources"."""

    generated_at: str
    queries: list[str] = Field(default_factory=list)
    credits_used: int = 0
    notes: list[str] = Field(default_factory=list)  # plain-words findings, e.g. "Stopped searching: ..."
    candidates: list[ShortlistCandidate] = Field(default_factory=list)


class ReviewEntry(BaseModel):
    status: Literal["correct", "wrong", "unsure"]
    by: str
    at: str


class ReviewsFile(RootModel[dict[str, ReviewEntry]]):
    """settings/blocked_reviews.json: story_id -> the person's decision."""


# Item refers to Validation, which is defined after it.
Item.model_rebuild()
CleanResult.model_rebuild()
OutputEnvelope.model_rebuild()
