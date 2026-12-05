# parent4.md: the brain layer and the backend pipeline (blocked websites, more sources)

Group 8, VIT Pune. This is the master brief for the next stage. Read `onepage4.md` first (one page), then this file fully, then
your own file: `nikhil4.md`, `ragini4.md`, `sachi4.md` or `parth4.md`. `wd4.md` is the work split on one page.

Earlier briefs still apply where this file does not change them: `parent.md` (Phase 1), `parent2.md` (Phase 2, including its
section 12 "How to work with your AI", section 13 "Git workflow" and section 14 "Testing standards") and `docs/phase3_updates.md`.

## Contents
1. What this stage adds
2. Decisions already made, and the rules
3. Architecture after this stage
4. The brain layer
5. The backend layer: B (blocked), C (find more sources), search, access check
6. Shared contracts: models, settings, JSON files, reason codes
7. File ownership
8. Interfaces (exact signatures)
9. Storage layout
10. The labelling tool and procedure
11. Working with your AI
12. Git workflow and testing
13. Timeline
14. Definition of done
15. Decisions (settled)
16. Risks and honest limits
17. Reporting format

---

## 1. What this stage adds

Two layers on top of the working pipeline (collect, extract, clean, filter, stories, validation, companies, reports, website).

**Brain layer.** Today `_key_facts` in `atlas/extract.py` takes the first three sentences that contain a compressor word, a number
with a unit, a dollar amount or an event verb. In a real run (19 November, 35 facts) a rough check found about two thirds
had a warning sign: questions, advice, advertising, vague openings ("These models..."). The brain scores **every sentence** of an
article, keeps the 6 best as candidates and shows the top 3 above a threshold. It only **selects**; it never writes or
rewrites a sentence, so it cannot invent anything.

**Backend layer.**
- **B, blocked websites.** For a company whose own website refuses us: search the web for its headlines, search each headline
  again, read the websites that allow us, show where each fact came from, let a person mark it Correct or Wrong.
- **C, find more sources.** A button that searches for websites not in our list, checks which allow us, shows 2 or 3, and adds them
  on one click.
- **Search layer and access check** shared by B and C: one place that calls the search service, saves results, counts credits, and
  asks "may we read this website?".

The picture is `docs/images/new_pipeline.png`; the plain-language version is `docs/new_pipeline.md` and `docs/new_pipeline.pdf`.

## 2. Decisions already made, and the rules

### Decisions (30 November to 7 December 2026)
1. **A model may choose facts.** The earlier "no AI" wording is retired for fact selection. The model is small, runs on a laptop CPU, only
   selects existing sentences, and every rejection carries a reason. Documents and slides that say "no AI" are updated (task N5).
2. **No permission letter feature.** The blocked pipeline gives results, not drafts. The drafted-letter output in the current
   `atlas/blocked.py` is removed.
3. **Search service: Firecrawl**, results only, free plan (1,000 credits per month, 2 credits per search of 10 results, 10 requests
   per minute, no card; checked on firecrawl.dev/pricing on 30 November 2026). Tavily (1,000 credits per month, 1 credit per
   basic search) is the backup. The key goes in `.env` as `FIRECRAWL_API_KEY`. Nobody pastes it anywhere else.
4. **Search only when needed.** B searches only for companies whose own website refuses us. A needs no search.
5. **LinkedIn is never opened.** A LinkedIn result may give a headline as a hint; it is never read.
6. **A website with no terms page gives headline and link only.**
7. **No ongoing manual approval of facts.** After training, the model decides. People label a starter set once, and the Facts page
   decisions keep adding labels later.
8. **Labelling uses its own very simple page**, not the main website: a shared JSON file, each person enters their name and sees
   only their share (section 10).
9. **Synthetic data:** 600 made-up examples (300 good, 300 bad), plus 300 real sentences labelled by the team. The test set is
   **real sentences only**.

10. **Settled on 7 December 2026** (table in section 15): labelling files may sit on laptops until training is done; no change for websites with no terms page; Quincy Compressor is treated as Atlas Copco's own brand; the 6 scored sentences are stored; facts chosen by the model are labelled; GDELT stays off; targets are precision 0.90 and recall 0.70; the Blocked and Find more sources screens go on the website now, the Facts page scores wait until the model is trained. Running the English embedding model is Nikhil's; the 600 made-up examples and the labelling guide are Sachi's.

### Rules (unchanged, repeated because they matter)
- A website that refuses us is never opened, by any route (no archive, cache, mirror, proxy). Confirming or adding a source never
  changes that.
- Store short facts and links, never article text. No personal data. Missing values stay empty; nothing is guessed.
- Nothing is stored on a laptop, with **one exception** for the labelling tool (decision D1 in section 15): a short, name-removed
  sentence file, deleted after training.
- Every request goes through the Compliance Gate (robots.txt, 3 s between requests, identified User-Agent, stop on 429 or 503).
- Never paste or commit the Databricks token or the Firecrawl key. `.env` is git-ignored.
- Each file has one owner. Only the owner edits it. Shared append-only files: `docs/decisions.md`, `requirements.txt`.
- Everyone works under `ATLAS_PATH_PREFIX=dev/<yourname>`. Only the final demo run uses the empty prefix.
- Do not say "works" until you ran it. Report in the format at the end of this file.

## 3. Architecture after this stage

```
settings
   |
   +--> for each company: does its own website allow us?
          |
          +-- YES -> Gate -> Collect -> Extract (BRAIN scores every sentence) -> Clean -> Filter -> Stories -> Validate
          |
          +-- NO  -> B: SEC filings (free)
                       search the company (SEARCH LAYER, saved, credit-counted)
                       pick top 5 headlines, search each headline
                       for every result website: ACCESS CHECK
                            allowed -> read it with the same pipeline (BRAIN again)
                            not     -> keep headline and link only
                       merge copies, grade, show where it came from
                       person marks Correct / Wrong
   C (button): search new websites -> ACCESS CHECK -> shortlist of 2 or 3 -> Add -> joins the next run
   results -> website (Overview, Facts, Sources, Companies, Report, Blocked, Find sources)
```

## 4. The brain layer

### 4.1 What "a good fact" means
A sentence is **good** when it is a complete sentence, says who did what, has a concrete detail (a number, date, name or place),
makes sense on its own, and reports news. It is **bad** for one of these reasons (the `bad_reason` codes):

| Code | Meaning | Example (real, from our runs) |
|---|---|---|
| `question` | a question | "What Is a Heatless Desiccant Air Dryer?" |
| `how_to_advice` | advice, tips, "learn how" | "Explore how FS-Elliott's online tools can simplify airflow conversions..." |
| `advertising` | slogan or sales language | "...a comprehensive portfolio of solutions, including custom hoses and fittings..." |
| `vague_reference` | starts with "These", "It", "They" and cannot stand alone | "These 125, 150, 175 hp models are available air- and water-cooled..." |
| `cut_off` | incomplete or garbled | a sentence ending mid-thought or with leftover markup |
| `page_text` | navigation, legal, cookie, contact text | "Subscribe to our newsletter" |
| `off_topic` | not about compressors or the industry | an unrelated product or event |
| `no_detail` | generic opinion or statement with nothing concrete | "Efficiency matters to every operation." |

Whether a claim is true is **not** the question. "Fact or claim" stays a separate label. The brain judges quality and
concreteness only.

### 4.2 The model, in plain words
1. **Hard rules** reject obvious junk and name the reason (question mark, "you/we", leftover `<PERSON>`, opening with "These/It/They",
   teaser phrases, too short or too long).
2. **Grammar features** (spaCy, already installed): a named subject, a verb, an object or number, sentence length, starts with a
   pronoun, imperative verb, quotes, whether the company is mentioned.
3. **Embedding model** (small and pre-trained, runs on CPU) turns the sentence into numbers that carry its meaning. It is **not**
   retrained. A small classifier (logistic regression to start) learns on top of the embedding plus the grammar features.
4. **Score** from 0 to 1. Above the threshold (default 0.5, in settings) and not hard-rejected means keep.
5. Every rejected sentence carries `reasons`: the hard-rule code, or `low_score`.

Why this and not a deep network: with a few hundred examples a pre-trained embedding plus a simple classifier does as well, trains
in seconds, and can be explained. A fine-tuning method for few examples (SetFit) is the upgrade if the target is missed.

### 4.3 Data
| Set | Size | Made by | Used for |
|---|---|---|---|
| Synthetic | 600 (300 good, 300 bad spread over the 8 bad codes, with "hard negatives": bad sentences that look like facts) | AI, reviewed by the team | training only |
| Real, labelled | 300 sentences from our own articles | the four of us | half train, half hidden test |
| Decisions | grows | Facts page clicks (`settings/fact_decisions.json`) | retraining, later |

Real sample (300): drawn from sources we may legally read, three groups of 100: what today's rules keep (top 3 per article),
what passes the loose test but is not kept, what the rules reject. Spread over all sources and companies. This also measures
**today's real accuracy** (the baseline).

### 4.4 Evaluation
- Test = the hidden half of the real sentences, split so that **whole sources** are in test only where possible.
- **Precision** of kept facts, target at least 0.90. **Recall** of good sentences, target at least 0.70.
- Report the same numbers for today's rules (baseline) and for the model. If the model does not beat the baseline on precision with
  recall within 0.05, the rules stay the default and the report says so.
- Also report: recall of rejection per bad code, per-source results, and how many sentences per second.
- Written to `docs/brain_results.md` with the dataset id and model version.

### 4.5 Fitting it into extraction
- `extract_item` stays callable as before. When the brain is on (`fact_brain = "brain"` in settings), it takes **all** sentences
  (at least 20 characters, not boilerplate), scores them, stores the 6 best as `fact_candidates` (short, name-removed), and sets
  `key_facts` to the top 3 that pass the threshold. If none pass, `key_facts` is empty.
- When the brain is off (`"rules"`, the default), behaviour is exactly today's. A test proves it.
- If the brain is on and its weights or embedding model cannot be loaded, the run **stops with a clear error**. No silent fallback.
- The Facts page shows each fact's score and, on request, the rejected candidates with their reasons.
- Reports and the app mark facts chosen by the model (`fact_model` field).

## 5. The backend layer

### 5.1 B: the blocked-website pipeline
Targets: competitor sources the gate refuses or that give nothing, which belong to one company (`company_of` in `atlas/blocked.py`).
Publishers (a trade magazine that blocks us) are not searched; they are listed as blocked with the reason. Today the targets are
Ingersoll Rand and Sundyne.

Steps for each target company (ABC):
1. **Official filings** (US-listed only): SEC 8-K filings through `atlas/channels.py` (built, free). Each becomes a fact record with grade `official`.
2. **Search ABC**: three queries (`"ABC" news`, `"ABC" acquisition OR launch OR expansion`, `"ABC" press release`), 10 results each, via the
   search layer. Saved and reused.
3. **Pick up to 5 headlines**: drop results on ABC's own domain (kept as the "original link, not opened"), social media, the drop list, and
   duplicates; rank by company in the title, recency, site priority (section 5.4) and event words.
4. **Search each headline** (quoted), 10 results each. These are the "other websites telling the same story".
5. **Access check** for every distinct result website (section 5.3). Allowed: read the article with the normal collector and extractor
   (extract, clean, filter, brain). Not allowed: keep a headline-only record.
6. **Keep only items that name ABC** (title, key facts or company field).
7. **Merge copies.** Two items whose text is a near copy (RapidFuzz `token_set_ratio` of 90 or more on title plus first fact) count as one
   independent source.
8. **Grade the story**: `official` (a filing), `read` (at least one readable website), `headline_only` (nothing readable).
9. **Write** `blocked/<run_id>/<company_id>.json` (section 6.4). Items use the existing `via_fallback` and `fallback_for` fields plus the new
   `evidence_grade` and `blocked_original_url`.
10. **Review.** A person marks each of the top 5 stories Correct, Wrong or Unsure (`settings/blocked_reviews.json`). Wrong stories are hidden from
    reports; Correct ones are marked "checked by <name>".

Budget per company: 3 + 5 = 8 searches = 16 credits; at most 15 pages read. Run cap and month cap come from settings.

### 5.2 C: find more sources
1. Person clicks **Find more sources**. The screen shows the credit cost first (about 10) and credits left this month.
2. `find_sources` runs 5 searches (from `config/search_queries.yaml`: competitors, technologies, regions, event words) and collects result websites
   not already known.
3. Drop the unwanted kinds (section 5.4), run the access check, and keep the 2 or 3 best valid ones (priority tier, then trust score).
4. Shortlist saved to `scout/shortlist.json`. Each shows the website, the kind, why it was suggested, and one sample headline.
5. **Add** records an `accepted` decision and the candidate. From the next run it is a normal source (A, or B if it later blocks us). Nothing is
   added without the click. Candidates found by the search (`discovered_via == "search_api"`) are used only after an `accepted` decision;
   seed and link candidates keep today's rule.

### 5.3 The access check
`access_verdict(url, gate)` answers "may we read this page?":
- robots.txt allows the URL; and
- the website's terms are positively fine (found, read in full, no ban on robots, bots, scraping, crawling, data mining or automated access; sales and
  purchase terms do not count; a parent company's website terms are followed; Google, Facebook and similar embeds are ignored); and
- the page is public.

No terms page found means `allowed = False`, reason `no_terms_page`: headline and link only. The verdict is cached per website for 30 days in
`scout/access_cache.json`. A person may later record "terms checked by <name>" to turn `no_terms_page` into allowed (decision D3).

### 5.4 Which websites we want
| Tier | Kind |
|---|---|
| 1 | Government and regulators |
| 2 | Competitors' own newsrooms |
| 3 | Compressor and plant trade magazines |
| 4 | Established business news and press-release services |
| 5 | Distributors and partners, only for a deal or product |

Drop list: social media, forums, job and shopping sites, sellers of "market size" reports, automatic stock-news pages, copy-paste blogs, encyclopedias.
Both lists live in `config/site_priority.yaml` (owner Ragini) so they can change without code.

### 5.5 The search layer
One `SearchClient` for B and C. Firecrawl `/v2/search`, **results only** (no scrape options, no stealth or proxy modes). Every call is saved to
`search/<hash>.json`; a repeat of the same query is served from the saved copy for 0 credits unless `use_saved=False`. A ledger
(`search/ledger.json`) counts credits per run and per month, and refuses a call that would pass a cap (`SearchBudgetExceeded`). A 429 stops searching for
the rest of the run. The provider sits behind a small interface so Tavily can be added without touching B or C.

Credits (at most):

| Action | Credits |
|---|---|
| Normal run, opening saved results | 0 |
| One blocked company (3 + 5 searches) | 16 |
| Both blocked companies today | 32 |
| Find more sources (5 searches) | 10 |

## 6. Shared contracts

Nikhil adds these to `atlas/models.py` and `ScoutSettings` on D0 (task N0) and exports JSON Schemas to `docs/schemas/` with
`python -m atlas.contracts`. Everyone codes against these shapes. If a producer's output is not in the repo yet, write a tiny fixture yourself from the
shape below and keep working.

### 6.1 Models (`atlas/models.py`)
```python
class FactCandidate(BaseModel):
    text: str                      # at most 200 characters, names removed
    score: Optional[float] = None  # 0..1, None when the brain is off
    kept: bool = False
    reasons: list[str] = []        # hard-rule code(s) or "low_score"

# on Item (all optional, so old outputs still load)
fact_candidates: list[FactCandidate] = []
fact_model: Optional[str] = None                      # e.g. "fact_scorer_v1"; None = chosen by the rules
evidence_grade: Optional[Literal["official", "read", "headline_only"]] = None
blocked_original_url: Optional[str] = None            # the blocked page we never opened

class SearchResult(BaseModel):
    title: str; url: str; description: str = ""; domain: str; date_hint: Optional[str] = None
class SearchResponse(BaseModel):
    query: str; provider: str; fetched_at: str; credits_used: int; from_cache: bool; results: list[SearchResult]

class AccessVerdict(BaseModel):
    url: str; domain: str; allowed: bool
    robots: Literal["allowed", "disallowed", "unknown"]
    terms: Literal["ok", "forbids_automation", "no_terms_page", "unknown"]
    reason: str; checked_at: str
```

### 6.2 Settings (`ScoutSettings`, defaults keep today's behaviour)
```python
fact_brain: Literal["rules", "brain"] = "rules"
fact_threshold: float = Field(0.5, ge=0, le=1)
fact_candidates_kept: int = Field(6, ge=3, le=10)
facts_shown: int = Field(3, ge=1, le=5)
blocked_pipeline_enabled: bool = True
search_enabled: bool = False                      # off until a key is set and the team switches it on
search_credits_per_run: int = Field(40, ge=0, le=500)
search_credits_per_month: int = Field(900, ge=0, le=1000)
blocked_headlines_per_company: int = Field(5, ge=1, le=10)
blocked_pages_per_company: int = Field(15, ge=1, le=40)
find_sources_queries: int = Field(5, ge=1, le=10)  # searches made by "Find more sources" (2 credits each)
```

### 6.3 Labelling files
`labelling/pool_real.json` (made by `tools/label/build_pool.py`, section 10; the page reads the same data from `tools/label/pool.js`):
```json
{ "pool_id": "pool_20261207", "created_at": "2026-12-07T09:00:00Z", "guide_version": 1,
  "items": [ { "id": "r_0001", "text": "FS-Elliott launched the Polaris P300 AC...",
               "source_id": "fs_elliott_news", "article_url": "https://...", "article_title": "...", "company": "FS-Elliott",
               "group": "kept_by_rules", "kept_by_rules": true, "rank_by_rules": 1,
               "shared": false, "assigned_to": "sachi" } ] }
```
`group` is one of `kept_by_rules`, `borderline`, `rejected_by_rules` and is **hidden** in the labelling tool. `assigned_to` is `nikhil`, `ragini`, `sachi`,
`parth` or `all` (the 30 shared sentences). `text` is at most 200 characters with names removed.

`labels_<name>.json` (exported by the tool):
```json
{ "labeller": "sachi", "pool_id": "pool_20261207", "guide_version": 1, "exported_at": "2026-12-08T10:00:00Z",
  "labels": [ { "id": "r_0001", "label": "good", "bad_reason": null, "labelled_at": "..." },
              { "id": "r_0002", "label": "bad", "bad_reason": "question", "labelled_at": "..." },
              { "id": "r_0003", "label": "unsure", "bad_reason": null, "labelled_at": "..." } ] }
```
`labelling/synthetic.json` (made by Sachi with AI; also kept in the repo as `data/brain/synthetic.json` because it holds no real text):
```json
{ "version": 1, "items": [ { "id": "syn_g_001", "text": "...", "label": "good", "bad_reason": null,
                             "origin": "synthetic", "style": "acquisition", "hard_negative": false } ] }
```
`labelling/dataset.json` (built by Parth):
```json
{ "dataset_id": "ds_20261209", "built_at": "...", "guide_version": 1,
  "counts": { "train": 0, "test": 0, "real": 0, "synthetic": 0 },
  "items": [ { "id": "r_0001", "text": "...", "label": "good", "bad_reason": null, "origin": "real",
               "split": "train", "weight": 3.0, "source_id": "fs_elliott_news", "company": "FS-Elliott",
               "agreement": "unanimous" } ] }
```
`origin` is `real`, `synthetic` or `decision`. `split` is `train` or `test`. Test items are **always** `real`. `agreement` is `unanimous`, `majority` or `single`.

Predictions file (written by the brain and by the baseline, read by the evaluator):
```json
{ "model": "fact_scorer_v1", "threshold": 0.5,
  "items": [ { "id": "r_0001", "score": 0.83, "keep": true, "reasons": [] } ] }
```
The baseline file uses `"model": "rules_baseline"` and `keep = kept_by_rules` from the pool.

### 6.4 Blocked, shortlist and review files
`blocked/<run_id>/<company_id>.json`:
```json
{ "company": "Ingersoll Rand", "company_id": "ingersoll-rand", "blocked_source_id": "ingersoll_rand_news",
  "blocked_group": "B", "original_url": "https://www.irco.com/", "searched_at": "...", "queries": ["..."],
  "credits_used": 16, "notes": ["..."],
  "stories": [ { "story_id": "a1b2c3d4e5f6", "headline": "...", "headline_url": "https://...",
                 "grade": "read",
                 "gathered_from": [ { "name": "Example Trade News", "url": "https://...", "domain": "example.com",
                                      "read": true, "item_id": "x1y2z3", "why_not_read": null },
                                    { "name": "Other Site", "url": "https://...", "domain": "other.com",
                                      "read": false, "item_id": null, "why_not_read": "no_terms_page" } ],
                 "also_reported_by": ["other.com"], "independent_sites": 2, "item_ids": ["x1y2z3"],
                 "review": { "status": "waiting", "by": null, "at": null } } ] }
```
`grade` is `official`, `read` or `headline_only`. `why_not_read` is `robots`, `forbids_automation`, `no_terms_page`, `social_media` or `error`.
`review.status` is `waiting`, `correct`, `wrong` or `unsure`.

`settings/blocked_reviews.json`: `{ "<story_id>": { "status": "correct", "by": "Parth", "at": "..." } }`.

`scout/shortlist.json`:
```json
{ "generated_at": "...", "queries": ["..."], "credits_used": 10,
  "candidates": [ { "candidate_id": "abc123abc123", "name": "...", "url": "https://...", "domain": "...",
                    "tier": 3, "why_wanted": "trade magazine, mentions Kaeser and Sullair",
                    "access": "allowed", "trust_score": 80, "sample_headline": "..." } ] }
```

### 6.5 Reason codes
Brain: `question`, `how_to_advice`, `advertising`, `vague_reference`, `cut_off`, `page_text`, `off_topic`, `no_detail`, `low_score`.
Access: `robots`, `forbids_automation`, `no_terms_page`, `social_media`, `error`.

## 7. File ownership

Only the owner edits a file. Ask the owner for anything else.

```
parent4.md wd4.md onepage4.md nikhil4.md ragini4.md sachi4.md parth4.md       Nikhil (this planning set)
atlas/models.py  atlas/settings.py  atlas/storage.py  atlas/review.py             Nikhil
atlas/scout/settings_store.py  atlas/run.py  atlas/contracts.py                    Nikhil
atlas/blocked.py  atlas/channels.py  atlas/company_scout.py                        Nikhil
docs/schemas/  atlas/brain/embed.py  config/own_brands.yaml                         Nikhil
tests/test_blocked*.py  tests/test_contracts.py  tests/test_brain_embed.py            Nikhil

atlas/scout/search.py  atlas/scout/search_provider.py  atlas/scout/access.py        Ragini
atlas/scout/find_sources.py  atlas/scout/vet.py  atlas/scout/discover.py            Ragini
config/search_queries.yaml  config/site_priority.yaml          Ragini
web/api/routes_search.py  web/src/pages/FindSources.jsx                             Ragini
tests/test_search.py  tests/test_access.py  tests/test_find_sources.py   Ragini

atlas/extract.py  atlas/clean.py  config/keywords.yaml                              Sachi
atlas/brain/__init__.py  rules.py  features.py  train.py  weights/                  Sachi
data/brain/synthetic.json  docs/labelling_guide.md  tests/test_synthetic.py            Sachi
docs/brain.md                                                                       Sachi
tests/test_brain_*.py  tests/test_extract_brain.py                                   Sachi

tools/label/  (index.html, README.md, validate_labels.py, sample files)             Nikhil (built; Parth runs it)
atlas/brain/dataset.py  atlas/brain/evaluate.py  docs/brain_results.md              Parth
web/api/routes_blocked.py  web/api/server.py  web/src/App.jsx                       Parth
web/src/pages/Blocked.jsx  web/src/pages/Facts.jsx                                  Parth
tests/test_dataset.py  tests/test_evaluate.py                                      Parth
tests/test_labelling_tool.py                                                         Nikhil
```
`web/api/server.py` and `web/src/App.jsx` belong to Parth. Ragini and Parth each put their routes in their **own file** exporting a list called
`routes`; Parth adds the one-line include and menu entry. Neither edits the other's file.

## 8. Interfaces (exact signatures)

```python
# atlas/brain/__init__.py  (Sachi)
class ScoredSentence(BaseModel):
    text: str; score: float; keep: bool; reasons: list[str]
def configure(mode: str = "rules", threshold: float = 0.5, candidates: int = 6, shown: int = 3) -> None
def score_sentences(sentences: list[str], context: dict | None = None) -> list[ScoredSentence]
    # context may hold {"company": str|None, "title": str|None}; order of the result equals the input order
def select_facts(scored: list[ScoredSentence], keep: int = 3, candidates: int = 6,
                 threshold: float = 0.5) -> tuple[list[ScoredSentence], list[ScoredSentence]]   # (facts, candidates)

# atlas/brain/embed.py  (Nikhil)
class EmbeddingUnavailable(RuntimeError): ...        # the model cannot be loaded; never returns fake vectors
def embed(texts: list[str], batch_size: int = 64) -> "np.ndarray"   # shape (n, dim), float32, L2-normalised, same order as the input
def model_info() -> dict                                           # {"name", "licence", "dimension", "runtime"}
def use_backend(name: str) -> None                                 # "real" (default) or "hashing" (offline stand-in, tests only)

# atlas/scout/search.py  (Ragini)
class SearchBudgetExceeded(RuntimeError): ...   # the call would pass the per-run or per-month credit cap
class SearchUnavailable(RuntimeError): ...      # no key, or the service said 429 earlier in this run
class SearchClient:
    def __init__(self, provider: str = "firecrawl", per_run_cap: int = 40, per_month_cap: int = 900, http=None) -> None
    def search(self, query: str, limit: int = 10, purpose: str = "blocked", use_saved: bool = True) -> SearchResponse
    def credits_used_this_run(self) -> int
    def credits_left_this_month(self) -> int
def credit_cost(limit: int) -> int          # 2 credits per 10 results, rounded up

# atlas/scout/access.py  (Ragini)
def access_verdict(url: str, gate: ComplianceGate, cache: dict | None = None, today: date | None = None) -> AccessVerdict

# atlas/scout/find_sources.py  (Ragini)
def find_sources(settings: ScoutSettings, gate: ComplianceGate, client: SearchClient,
                 known_domains: set[str], max_valid: int = 3) -> dict      # the shortlist shape in 6.4
def add_to_sources(candidate_id: str, decided_by: str) -> None

# atlas/blocked.py  (Nikhil)
def run_blocked(register, items, log, settings, gate, client, access, run_id, *, collect=None, extract=None,
                search_again: bool = False, today=None) -> dict               # the report shape: {"run_id", "generated_at", "companies": [...]}
# atlas/review.py  (Nikhil)
def load_blocked_reviews() -> dict[str, dict]
def save_blocked_review(story_id: str, status: str, by: str) -> None

# atlas/brain/dataset.py  (Parth)
def build_dataset(pool: dict, label_files: list[dict], synthetic: dict, decisions: dict | None = None, seed: int = 7) -> dict
def agreement_report(pool: dict, label_files: list[dict]) -> dict              # pairwise agreement and Cohen's kappa on the shared items
# atlas/brain/evaluate.py  (Parth)
def evaluate(predictions: dict, dataset: dict, split: str = "test") -> dict    # precision, recall, f1, per bad_reason, per source
```
Everything that calls the network or storage takes it as a parameter (like `run.py` stages), so tests run offline with fakes.

## 9. Storage layout

New folders and files under the Volume prefix:
```
labelling/pool_real.json  pool_all.json  labels/<name>.json  dataset.json  predictions/<model>.json
search/<hash>.json  ledger.json
scout/shortlist.json  access_cache.json
blocked/<run_id>/<company_id>.json
settings/blocked_reviews.json
models/                                   (optional copies of trained weights)
```
`atlas/storage.py` `FOLDERS` gains `labelling`, `search`, `models` (`blocked` already exists). Trained classifier weights (a few KB) are committed in
`atlas/brain/weights/`; the pre-trained embedding model is downloaded on first use and cached by the library (it is a model, not data).

## 10. The labelling tool and procedure

**Status: the tool is already built and tested** (`tools/label/`, `tests/test_labelling_tool.py`). Nobody needs to build it; Parth runs the labelling day and reports problems to Nikhil.

**Tool:** one file, `tools/label/index.html`, no server and no install (plain HTML and JavaScript). Open it in a browser.
1. Open the page; the 300 sentences are already inside it (`tools/label/pool.js`). There is no file to choose.
2. Pick your name from a list (Nikhil, Ragini, Sachi, Parth).
3. It shows only your sentences (`assigned_to` equal to your name, plus the `all` ones), one at a time, large, with the source article link beside it. The `group` field is not shown.
4. Choices as a bullet list: **Good fact**; **Bad**, then one reason from the eight; **Not sure**. Keyboard shortcuts for speed.
5. Progress bar; auto-saves in the browser; works after a refresh.
6. **Download my labels** writes `labels_<name>.json` (6.3). `validate_labels.py` checks a file against the pool.

**Procedure:**
1. **Done.** `python tools/label/build_pool.py` read the Volume, re-read the saved articles through the gate and made 300 sentences (150 the rules chose, 150 they did not; 30 shared by all four, 270 split four ways). It is pushed as `tools/label/pool.js`.
2. Everyone labels their share (about 100 sentences each, 15 to 20 minutes) and presses Submit, which saves `labels_<name>.json` into `labelling/labels/`; they commit and push it.
3. Parth merges them, reports agreement on the 30 shared (if two people disagree on more than 20%, fix `docs/labelling_guide.md` and relabel those), and builds `dataset.json`.
4. After training, the laptop copies of the pool and labels are deleted and the browser data cleared.

## 11. Working with your AI

Follow `parent2.md` section 12 exactly: give your AI `parent4.md`, your own file, `atlas/models.py`, the interfaces you consume, and the kickoff prompt at the top of your file. Complete files only,
exact signatures, offline tests, assumptions listed. New: **ask the AI to state which fixtures it assumes**, and
paste real failures back and ask for the root cause.

## 12. Git workflow and testing

As `parent2.md` sections 13 and 14: commit to `main`, only your own files, `git pull --rebase origin main` before `git push origin main`, message `[name] what changed`, never commit
`.env`, data, tokens, keys or generated reports. Add dependencies by appending **one line** to `requirements.txt` and telling Nikhil.

Testing: offline (`httpx.MockTransport`, mocked storage, synthetic fixtures). Every new module needs a happy path, a "missing data stays empty" case and a failure path. Plus:
- brain off equals today's output exactly (test);
- a refused website is never contacted in B (assert on the mock's request log);
- the search client refuses a call that would pass a cap and serves a repeat from saved results with 0 credits (tests).

## 13. Timeline (D0 is the day this is pushed)

| Stage | Nikhil | Ragini | Sachi | Parth |
|---|---|---|---|---|
| D0 | contracts in `models.py`, settings, `contracts.py`, schemas, push existing work; embedding runtime spike (2 h) | setup, key in `.env`, test search | setup, rules start | setup, try the labelling page |
| D0 to D1 | `embed.py` and its benchmark, then B core with fakes | search client, ledger, saved results | rules and grammar features, the 600 made-up examples, labelling guide | dataset builder starts |
| D1 to D2 | B core, reviews | access check | embedding scorer, training script on synthetic | dataset builder, evaluator, baseline numbers |
| D2 | **team labels the 300** | **team labels the 300** | **team labels the 300** | **team labels the 300**, merge, `dataset.json` |
| D2 to D3 | B with real search, reviews, run wiring | find sources (C), website panel | train on real plus synthetic, evaluate, extraction integration | Blocked screen, Facts scores, routes |
| D3 | end-to-end live run | credits and cap checks | brain results, tune threshold | screens against real data |
| D4 | final run, wording updates, tag | demo support | demo support | demo support |

## 14. Definition of done

- [ ] `pytest -q` passes offline for the whole repo.
- [ ] Brain: precision at least 0.90 and recall at least 0.70 on the hidden real test, **or** an honest report that the target was missed and the rules stay default. Baseline and model numbers side by side in `docs/brain_results.md`.
- [ ] Brain off equals today's output; brain on never invents text; a missing model stops the run with a clear error.
- [ ] B works for Ingersoll Rand with real search: official filings plus at least the honest result of the searches (stories, or "no coverage found"); each story shows where it came from; Correct / Wrong saved.
- [ ] The request log proves no blocked website was contacted.
- [ ] C shows 2 or 3 valid websites with an Add button; an added website is used in the next run.
- [ ] Credits stay under the caps; the screen shows the cost before a click and the credits left.
- [ ] All four people labelled with the page; `dataset.json` is built; agreement reported.
- [ ] Documents and slides no longer say "no AI" for fact selection.
- [ ] No token or key in the repo; no data file left on a laptop except the labelling files, and those deleted after training.

## 15. Decisions (settled on 7 December 2026)

| # | Decision | Settled |
|---|---|---|
| D1 | Labelling files (short, name-removed sentences) may sit on laptops while labelling | Yes. Deleted after training. |
| D2 | Embedding runtime: ONNX Runtime or sentence-transformers | Nikhil decides after the 2-hour test in his task N1 |
| D3 | May a person's "terms checked" note turn `no_terms_page` into allowed? | No. Headline and link only. |
| D4 | Firecrawl's rules on saving and showing search results | Ragini reads them before building the cache; nothing is cached until then. If saving is not allowed, she tells Nikhil and we decide then. |
| D5 | Quincy Compressor belongs to Atlas Copco | Treated as Atlas Copco's own brand: still read, left out of competitor lists and the brief like Atlas Copco's own news (`config/own_brands.yaml`, Nikhil). Ragini marks its register note. |
| D6 | Store 6 scored candidate sentences per item (short, name-removed) | Yes |
| D7 | Show "selected by a scoring model" on facts in reports | Yes, a small label |
| D8 | GDELT news-mention channel | Off |
| D9 | Website changes | The Blocked screen and Find more sources go on the website now. The Facts page scores wait until the model is trained. |
| D10 | Targets for the brain | Precision at least 0.90, recall at least 0.70 on the hidden real test |
| D11 | Labelling sample | 300 real sentences: 30 shared by all four, 270 split four ways (about 100 each) |

## 16. Risks and honest limits

- Search may find nothing about a blocked company; then B says "no coverage found" and shows only official filings. That is a result, not an error.
- Companies not listed in the US (Kaeser and others) have no official filings.
- 300 real labels is small. Disagreement between labellers, or a sample that is not typical, can mislead. The shared 30 and the hidden test guard against this.
- Synthetic sentences are cleaner than the real web; they train but never test.
- The model can be wrong; every rejection is explained and the threshold is a setting.
- Firecrawl free credits renew monthly but the plan can change; Tavily is the backup.
- Reading a result website needs its terms page; many have none, so many results will be headline only.

## 17. Reporting format

As `parent2.md` "Reporting format": who and when; what is done (commit ids, what runs); what works (what you ran, the command, the numbers); what failed; assumptions and decisions needed; next; what you need from others.
