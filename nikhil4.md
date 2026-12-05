# nikhil4.md: contracts, the blocked pipeline (B), running the English model, wiring

**Person:** Nikhil. Read `onepage4.md`, then `parent4.md` fully. This file is your task spec and the prompt kit for your AI.

## Using this file with your AI
Give your AI, in order: (1) all of `parent4.md`, (2) this file, (3) `atlas/models.py`, `atlas/run.py`, `atlas/blocked.py`, `atlas/channels.py`,
`atlas/review.py`, `atlas/scout/settings_store.py`, `atlas/scout/fallback.py`, `atlas/scout/stories.py`, (4) `docs/new_pipeline.md`, (5) the kickoff prompt below.
Demand the output format from `parent2.md` section 12.

### Kickoff prompt (paste as-is)
> You are helping me add a blocked-website pipeline and shared data shapes to a market-scouting pipeline. I pasted the master brief (`parent4.md`), my task file and the current code.
> Implement exactly the shapes in `parent4.md` section 6 and the signatures in section 8. Rules that cannot bend: a website that refuses us is never contacted (no archive, cache, mirror or proxy);
> a website with no terms page gives headline and link only; LinkedIn is never opened; everything that touches the network or storage is passed in as a parameter so tests run offline with fakes;
> no data files are written to local disk; short facts and links only, never article text; no silent fallbacks, record failures. I also own `atlas/brain/embed.py`, which runs a small pre-trained English sentence-embedding model on a CPU for a teammate's scorer: `embed(texts)` returns L2-normalised float32 vectors in input order; if the model cannot load it raises `EmbeddingUnavailable` and never returns fake vectors (the `hashing` backend exists only for tests and early plumbing). Return each file in full under a heading with its repo path,
> with offline pytest tests (happy path, missing data stays empty, failure path), the commands to run, and a list of assumptions. If a requirement is ambiguous, ask me instead of choosing.

## Your files
| File | What |
|---|---|
| `atlas/models.py`, `atlas/scout/settings_store.py`, `atlas/review.py`, `atlas/storage.py` | change (shapes, settings, reviews, folders) |
| `atlas/contracts.py`, `docs/schemas/` | new: exports JSON Schemas from the models |
| `atlas/blocked.py`, `atlas/channels.py` | rewrite B; keep SEC |
| `atlas/run.py` | wiring |
| `atlas/brain/embed.py`, `tests/test_brain_embed.py` | new: runs the English embedding model on the CPU |
| `config/own_brands.yaml` | new: Atlas Copco's own brands (Quincy Compressor and others) |
| `tests/test_blocked*.py`, `tests/test_contracts.py` | tests |
| `docs/decisions.md`, `README.md`, `GUIDE.md` and other wording | maintain |

## Task N0: Contracts and pushing existing work (do first, D0)
1. Commit and push the work that is only on your laptop today: `atlas/channels.py`, `atlas/company_scout.py`, `config/official_channels.yaml`, the `atlas/profile.py` fix, the storage folder change, `tests/test_blocked_and_scout.py`, `docs/new_pipeline.md`, `docs/new_pipeline.pdf`, `docs/images/new_pipeline.png` and its script. (The Streamlit pages are optional; the website is the app.)
2. Add to `atlas/models.py` exactly the models and Item fields in `parent4.md` 6.1, and to `ScoutSettings` the fields in 6.2. All optional with the defaults shown, so old outputs still load. A test loads an old output file.
3. `atlas/storage.py`: add `labelling`, `search`, `models` to `FOLDERS`.
4. `atlas/contracts.py` (`python -m atlas.contracts`): write JSON Schemas to `docs/schemas/` for every shape in 6.1, 6.3 and 6.4 (pydantic models for the file shapes too: `PoolFile`, `LabelsFile`, `SyntheticFile`, `DatasetFile`, `PredictionsFile`, `BlockedReport`, `Shortlist`, `ReviewsFile`). The file models live in `atlas/models.py`.
5. Tell the team D0 is done.
**Acceptance:** `pytest -q` passes; `python -m atlas.contracts` writes the schemas; the shapes in the repo match `parent4.md` section 6 field for field.

## Task N1: Running the English model (`atlas/brain/embed.py`, D0 to D1)
This is decision D2 and it is yours. Sachi's scorer and training call your module, so push the first version early.
- **Spike (about 2 hours):** compare two ways to run a small English embedding model on a CPU: (a) **ONNX Runtime** (already installed) with an exported model and `tokenizers`; (b) **sentence-transformers** (needs PyTorch). Measure for each: extra install size, load time, sentences per second on 3,000 real sentences, memory. Candidate models: `sentence-transformers/all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`. Pick the lighter option that does 3,000 sentences in 90 seconds or less on this laptop CPU. **Record the choice, the numbers and the model's licence** in `docs/decisions.md`. Append any new package (`tokenizers` or `sentence-transformers`) to `requirements.txt`.
- **The module** (signatures in `parent4.md` section 8): `embed(texts, batch_size=64)` returns a float32 array of shape (n, dim), L2-normalised, in the same order as the input, CPU only. `model_info()` returns name, licence, dimension and runtime (Sachi puts it in the model card). The real model is downloaded on first use and cached by the library. If it cannot be loaded, raise `EmbeddingUnavailable` with the reason; never return fake or empty vectors.
- **Test backend:** `use_backend("hashing")` switches to a deterministic offline stand-in (hashed words turned into a fixed-size vector). It exists so Sachi and the tests can run without the real model; it must be impossible to leave on by accident in a real run (a run that uses it prints a warning and `model_info()` says `"hashing (test only)"`).
- **Benchmark:** `python -m atlas.brain.embed --benchmark` prints load time, sentences per second and memory.
**Tests (offline):** output shape, normalisation and order with the hashing backend; the same input gives the same output; an unavailable model raises `EmbeddingUnavailable`; a marked test (`@pytest.mark.model`, skipped by default) runs the real model.
**Acceptance:** the benchmark meets the target; Sachi confirms `embed` works inside her training; no data file is written to the laptop except the library's model cache.

## Task N2: B, the blocked pipeline (`atlas/blocked.py`, D1 to D3)
Implement parent4 5.1 with the signature in section 8.
- Dependencies are parameters: `client` (search), `access` (callable `(url, gate) -> AccessVerdict`), `collect`, `extract`. Tests use fakes; build against the fixture search response from `parent4.md` 6.1 until Ragini's client is pushed, and against a fake `access` until her `access.py` is pushed.
- Targets: competitor sources the gate refused or that gave nothing, with a company (keep `company_of` and the group A to E in `blocked_group`). Publishers are listed as blocked with the reason, not searched. **Remove the permission-letter output.**
- SEC filings through `channels.sec_filings` (grade `official`). The three searches, then up to `blocked_headlines_per_company` headline searches. Drop results on the blocked company's own domain (they become `blocked_original_url`, "not opened"), social media (`why_not_read = "social_media"`), the drop list from `config/site_priority.yaml`, duplicates.
- For each allowed result: read through the normal collector and extractor with a probe `Source`, keep the item only if it names the company, set `via_fallback`, `fallback_for`, `evidence_grade = "read"`, `blocked_original_url`. For each not allowed result: a headline-only `Item` (`key_facts = []`, `evidence_grade = "headline_only"`, `label = "claim"`).
- Merge copies (`token_set_ratio` of 90 or more on title plus first fact = one independent site). Use `build_stories` per company, then the story grade: `official`, `read`, or `headline_only`.
- Write `blocked/<run_id>/<company_id>.json` (6.4). CLI: `python -m atlas.blocked [--run-id ID] [--company NAME] [--search-again] [--no-search]`. Default uses saved search results (0 credits); `--search-again` refreshes; `--no-search` does SEC and classification only. Respect `search_credits_per_run`; stop gracefully on `SearchBudgetExceeded` and say so in `notes`.
**Tests (offline):** a refused host and its archive or cache variants are never requested (assert on the request log); a result with no terms page becomes headline-only; two copies count once; an item that does not name the company is dropped; a repeated run uses saved results and 0 credits; the report validates against its schema; missing search key gives a clear note, not a crash.

## Task N3: Reviews, provenance and the search-found source rule (D2)
- `atlas/review.py`: `load_blocked_reviews()` and `save_blocked_review(story_id, status, by)` for `settings/blocked_reviews.json` (status must be `correct`, `wrong` or `unsure`; invalid values raise).
- The run's `SourceSummary` gets a row for each blocked company (reuse `kind="fallback"`, `fallback_for` = the blocked source id, note says "gathered from N websites").
- `usable_sources`: a candidate with `discovered_via == "search_api"` is used only if an `accepted` decision exists; other candidates keep today's rule.
- Reports and the output mark facts that came through B (existing fields plus `evidence_grade`).
- **Own brands (decision D5):** `config/own_brands.yaml` lists Atlas Copco and its own brands (Quincy Compressor and others you confirm). The one-page summary, the brief and the Companies view treat them as "Atlas Copco's own news": they are still read, but left out of the competitor lists.
**Acceptance:** tests for each of the above; a story marked `wrong` is excluded from `output` items and reports; marked `correct` it carries "checked by <name>".

## Task N4: Wiring (`atlas/run.py`, D2 to D3)
- Flags `--no-blocked` and `--search-again`. After the main loop: if `settings.blocked_pipeline_enabled` and there are targets, call `run_blocked` (with a `SearchClient` only if `settings.search_enabled` and a key exist; otherwise SEC and classification only), write the files, print one summary block ("Blocked: Ingersoll Rand -> 3 stories (1 official, 2 read), 14 credits"), add `RunLog.notes`.
- Call `atlas.brain.configure(settings.fact_brain, settings.fact_threshold, settings.fact_candidates_kept, settings.facts_shown)` before extraction.
- Exit code rules unchanged: refusals and "no coverage" are findings, not errors; a missing brain model with `fact_brain = "brain"` is an error that stops the run.
**Acceptance:** default settings give today's output (test); `test_run.py` extended with mocked stages for B on, B off, and brain misconfigured.

## Task N5: Wording and docs (D3 to D4)
Replace "rule-based, no AI" for **fact selection** with "model-assisted selection (the model only chooses existing sentences)" in `README.md`, `GUIDE.md`, `prepare.md`, `docs/demo_note.md`, `docs/guide.md`, `docs/new_pipeline.md`; keep "no AI writes text". Update `docs/decisions.md` with every decision in `parent4.md` section 2. Update the "Where we are" table in `docs/new_pipeline.md`.

## Task N6: Integration and the final run (D3 to D4)
1. As each teammate pushes: `git pull --rebase origin main`, install requirements, run the tests. If an interface does not match `parent4.md` section 8, ask the **owner** to fix it.
2. With the Firecrawl key, run B for Ingersoll Rand under `dev/nikhil` and hand-check 3 stories against their pages. Record the result honestly, including "no coverage found" if that is what happens.
3. Check credits used against the ledger.
4. Final run with an empty prefix, tag it, give Parth the numbers for the demo.

## Acceptance criteria (yours)
- [ ] `pytest -q` passes offline for the whole repo.
- [ ] All shapes in `parent4.md` section 6 exist in code and as JSON Schemas; old outputs still load.
- [ ] `embed.py` meets the speed target (3,000 sentences in 90 seconds or less) and its tests pass.
- [ ] B runs end to end on fixtures and live; the request log proves no blocked website was contacted.
- [ ] Default settings reproduce today's output.
- [ ] Wording updated; decisions recorded.

## Do not
- Do not open a blocked website, its archive, cache or a proxy of it, or LinkedIn, by any route.
- Do not draft permission letters or show them.
- Do not call the search service without going through Ragini's client (credit counting) once it exists.
- Do not edit other people's files; ask the owner.
- Do not print or commit any token or key.
