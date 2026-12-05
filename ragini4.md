# ragini4.md: the search layer, the access check, "find more sources" (C)

**Person:** Ragini. Read `onepage4.md`, then `parent4.md` fully. This file is your task spec and the prompt kit for your AI.

## Using this file with your AI
Give your AI, in order: (1) all of `parent4.md`, (2) this file, (3) `atlas/models.py`, `atlas/compliance.py`, `atlas/collect.py`, `atlas/scout/discover.py`, `atlas/scout/vet.py`,
`atlas/scout/search_provider.py`, `atlas/scout/settings_store.py`, `atlas/extract.py` , (4) `docs/scraping_tools_evaluation.md`, (5) the kickoff prompt below.
Demand the output format from `parent2.md` section 12. The AI cannot browse: every claim about a website or about Firecrawl's rules must come from what you or your code saw today.

### Kickoff prompt (paste as-is)
> You are helping me build the search layer for a market-scouting pipeline. I pasted the master brief (`parent4.md`), my task file and the current code. Implement the modules and tests in my task file with the exact
> signatures and file shapes in `parent4.md` sections 6 and 8. The search service is Firecrawl's official `/v2/search`, results only (no scraping options, no stealth or proxy modes), key from `.env` as
> `FIRECRAWL_API_KEY` and never printed. Every search result is saved and reused; a ledger counts credits and refuses a call that would pass a cap. Every page request goes through the existing `ComplianceGate`.
> A website with no terms page is `allowed = False`. Never open LinkedIn or any social media page. Nothing is written to local disk except through `atlas.storage`. Everything that touches the network or storage is
> passed in as a parameter so tests run offline with `httpx.MockTransport` and fakes. Return each file in full under a heading with its repo path, with tests, commands and a list of assumptions.
> If a requirement is ambiguous, ask me instead of choosing.

## Your files
| File | What |
|---|---|
| `atlas/scout/search.py` | new: search client, saved results, credit ledger |
| `atlas/scout/search_provider.py` | keep working; may delegate to `search.py` |
| `atlas/scout/access.py` | new: "may we read this page?" |
| `atlas/scout/find_sources.py`, `config/search_queries.yaml`, `config/site_priority.yaml` | new: C |
| `atlas/scout/vet.py`, `atlas/scout/discover.py` | small changes (expose the terms reader) |
| `web/api/routes_search.py`, `web/src/pages/FindSources.jsx` | new: credits and "Find more sources" panel |
| `tests/test_search.py`, `test_access.py`, `test_find_sources.py` | tests |

## Task R0: Setup (D0)
`parent.md` section 12 setup; `storage_check` PASS under `ATLAS_PATH_PREFIX=dev/ragini`; create a free Firecrawl account and put the key in `.env` as `FIRECRAWL_API_KEY=...` (never in chat or git).
Read Firecrawl's terms on **storing and showing search results** and write what you found in `docs/decisions.md` (decision D4). Do not build the saved-results cache until that is written. Also write "Atlas Copco brand" in the note of Quincy Compressor's row in `config/sources.yaml` (decision D5; Nikhil's `config/own_brands.yaml` does the rest). Nothing to wait for from anyone else.

## Task R1: The search client (`atlas/scout/search.py`, D0 to D1)
Signatures in `parent4.md` section 8.
- `SearchClient.search(query, limit=10, purpose, use_saved=True)` calls `POST https://api.firecrawl.dev/v2/search` with `{"query", "limit"}` only. It returns a `SearchResponse` (6.1) with `results` filtered to http or https and each `domain` set (registered domain).
- **Saved results:** each response is stored with `atlas.storage` at `search/<sha256(provider|query|limit)[:16]>.json`. A repeat with `use_saved=True` returns the saved copy with `from_cache=True` and `credits_used=0`. Show the saved copy's `fetched_at` so the screen can say how old it is.
- **Ledger** at `search/ledger.json`: `{"month": "2026-12", "credits_used": 0, "calls": [{"at", "query", "purpose", "credits"}]}`. `credit_cost(limit)` is 2 credits per 10 results rounded up. Before a call, refuse with `SearchBudgetExceeded` if it would pass `per_run_cap` or `per_month_cap`. The month resets when the month changes.
- **Politeness and limits:** at least 6.5 seconds between calls (the free plan allows 10 per minute). On 429 stop searching for the rest of the run: raise `SearchUnavailable` for every later call. Never retry inside a run.
- The provider hides behind a tiny interface (`SearchProvider.search(query, limit) -> list[dict]`) so Tavily can be added later. Implement `TavilyProvider` only if time remains (1 credit per basic search, key `TAVILY_API_KEY`).
- A small command: `python -m atlas.scout.search "Ingersoll Rand news" --limit 10` prints the results (title, domain, url) and the credits used, so the team can try it.
**Tests (offline):** the request body has only `query` and `limit` and no scrape or proxy option; a repeat is served from saved results with 0 credits; a call that would pass the run cap or month cap raises before any request; a 429 makes later calls raise `SearchUnavailable`; the key never appears in logs, errors or saved files; month rollover resets the count.

## Task R2: The access check (`atlas/scout/access.py`, D1 to D2)
`access_verdict(url, gate, cache=None, today=None) -> AccessVerdict` (6.1). Nikhil's B and your C both use it.
- Social media domains (LinkedIn, Facebook, X, Instagram, YouTube, TikTok, Reddit) return `allowed=False`, `terms="unknown"`, `reason="social_media"` without any request.
- Otherwise: robots.txt for the URL through `gate.can_fetch`; then the **website's** terms (not purchase or sales terms; follow a parent company's terms link; ignore Google, Facebook and similar embeds), reusing the logic in `vet.py`. Expose it as a public function there (for example `read_terms(domain_url, fetcher) -> (status, terms_url, quote)`), keeping the existing tests green.
- `allowed` is true only if robots allows **and** terms are read and clean. Terms not found: `terms="no_terms_page"`, `allowed=False`. Terms ban automation: `terms="forbids_automation"`, quote kept (200 characters at most).
- At most 4 requests per new website. Cache the verdict per domain for 30 days in `scout/access_cache.json` (through `atlas.storage`); `cache` lets tests pass a dict.
**Tests:** a website with a clean terms page is allowed; no terms page is not allowed and says why; a ban deep in a long page is found; robots disallow stops before any terms request; social media makes no request; a cached verdict makes no request.

## Task R3: C, find more sources (`atlas/scout/find_sources.py`, D2 to D3)
- `config/search_queries.yaml`: about 12 queries (competitors by name, technologies, regions, event words). `find_sources` runs `settings.find_sources_queries` of them (default 5, a new setting you ask Nikhil to add) through the client.
- `config/site_priority.yaml`: the five tiers and the drop list from `parent4.md` 5.4 as domain and keyword rules (for example `.gov` is tier 1; a domain of a competitor in the register or watchlist is tier 2; names containing magazine, journal, news plus compressed air or pump or plant are tier 3; known wire services are tier 4; distributors tier 5), and the drop patterns (social media, forums, job and shopping sites, "market size" report sellers, stock-news pages, encyclopedias).
- Pipeline: collect result domains, drop known domains (register, existing candidates) and the drop list, rank by tier then by how many queries returned the website, run `vet_candidate` on the top 6 (it uses at most 8 requests each) and keep those that are `usable`; the shortlist is the best `max_valid` (default 3).
- Write `scout/shortlist.json` (6.4). A result with no usable website returns an honest empty shortlist with a note, not an error.
- `add_to_sources(candidate_id, decided_by)`: stores the candidate in `scout/candidates.json` with `discovered_via = "search_api"`, saves an `accepted` `CandidateDecision`, and is safe to call twice. Nikhil's `usable_sources` uses a search-found candidate only after that decision.
**Tests:** known domains and dropped kinds never reach the shortlist; the shortlist never has more than `max_valid`; an unusable website is not suggested; the credit cap is respected; `add_to_sources` twice makes one decision.

## Task R4: Removed
The 300-sentence sample is already built and pushed by Nikhil (`python tools/label/build_pool.py`; it reads the Volume itself). Nothing for you to do here.

## Task R5: The website panel (D3)
- `web/api/routes_search.py` exports `routes` (Starlette `Route` list): `GET /api/search/credits` (used this month, left, per-run cap), `POST /api/sources/find` (body must have `confirm: true`; refuses if the estimate would pass a cap; returns the shortlist), `GET /api/sources/shortlist`, `POST /api/sources/add` (`candidate_id`, `by`). Follow the pattern of the existing handlers in `web/api/server.py` for errors and JSON; Parth includes your `routes` and adds the menu entry.
- `web/src/pages/FindSources.jsx`: a button "Find more sources" that **shows the cost before the click** ("about 10 credits, N left this month"), the 2 or 3 results with name, kind, why it was suggested, one sample headline, and an Add button; a plain message if nothing valid was found or the cap is reached. Plain wording, no jargon, no emojis.
**Acceptance:** works against fixture JSON without a key; with a key under `dev/ragini` it shows real results.

## Task R6: Live check (D3 to D4)
Run C once for real (about 10 credits) under `dev/ragini` and report the shortlist, the credits used and the ledger, and what you hand-checked (3 suggested websites: terms, robots, feed). Report honestly if the search quality was poor.

## Acceptance criteria
- [ ] `pytest tests/test_search.py tests/test_access.py tests/test_find_sources.py -q` passes offline.
- [ ] Saved results are reused for 0 credits; the caps are enforced; the key never leaks.
- [ ] The access check refuses social media, no-terms-page websites and banned websites, and says why.
- [ ] C returns 2 or 3 usable websites or an honest empty result; Add works and is idempotent.
- [ ] Nothing is stored on a laptop except through `atlas.storage`.

## Do not
- Do not scrape a search engine's result pages; use only the official API.
- Do not ask Firecrawl to scrape pages or use its stealth, proxy or browser modes.
- Do not open LinkedIn or any social media page, or any website that refuses us.
- Do not treat "no terms page" as allowed.
- Do not edit `atlas/extract.py`, `models.py`, `blocked.py` or `web/api/server.py`; ask the owner.
- Do not print or commit any key or token.
