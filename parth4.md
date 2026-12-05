# parth4.md: the dataset, the evaluator, labelling day, and the website screens for B and the Facts page

**Person:** Parth. Read `onepage4.md`, then `parent4.md` fully (sections 4.3, 4.4, 5.1 and 10 are yours; the labelling page in section 10 is already built, you run it). This file is your task spec and the prompt kit for your AI.

## Using this file with your AI
Give your AI, in order: (1) all of `parent4.md`, (2) this file, (3) `atlas/models.py`, `atlas/review.py`, `web/api/server.py`, `web/src/App.jsx`, `web/src/pages/Facts.jsx`,
`web/src/pages/Sources.jsx`, `web/src/api.js`, `web/src/components/ui.jsx`, (4) the kickoff prompt below. Demand the output format from `parent2.md` section 12.

### Kickoff prompt (paste as-is)
> You are helping me build (1) a dataset builder and an evaluator for a sentence-scoring model, and (2) website screens for a market-scouting app. I pasted the master brief (`parent4.md`), my task file and the current code.
> The dataset builder and evaluator are Python with offline tests. **The test split contains real
> sentences only and is never used for training.** Website routes go in `web/api/routes_blocked.py` and export a list called `routes`; screens follow the existing React pages and plain wording (no jargon, no emojis).
> Nothing is written to local disk except the labels file the person downloads. A blocked website is never opened by anything I build. Return each file in full under a heading with its repo path, with tests, commands and a list of assumptions.
> If a requirement is ambiguous, ask me instead of choosing.

## Your files
| File | What |
|---|---|
| `tools/label/` (already built and tested by Nikhil; you only run it) | the labelling page and its checker |
| `atlas/brain/dataset.py` | merge labels, agreement, split, `dataset.json` |
| `atlas/brain/evaluate.py`, `docs/brain_results.md` | the evaluator and its report |
| `web/api/routes_blocked.py`, `web/src/pages/Blocked.jsx` | the Blocked screen and its routes |
| `web/src/pages/Facts.jsx` | scores and reasons |
| `web/api/server.py`, `web/src/App.jsx` | include the new routes and menu entries (yours) |
| `tests/test_dataset.py`, `tests/test_evaluate.py`, `tests/test_routes_blocked.py` | tests |

## Task P0: Setup (D0)
`parent.md` section 12 setup; `storage_check` PASS under `ATLAS_PATH_PREFIX=dev/parth`; run the website (`cd web`, `npm install`, `npm start`) and look at every page so you know the style.

## Task P1: Try the labelling page (`tools/label/`, already built, D0 to D1)
Nikhil built it and its tests (`tests/test_labelling_tool.py`, 19 pass). You do not write it. Your part:
- Open `tools/label/index.html` with `sample_pool.json`, choose your name, label the 14 sample sentences, download, and run `python tools/label/validate_labels.py tools/label/sample_pool.json labels_parth.json --require-complete`. Do the same with one teammate in another browser.
- Run `pytest tests/test_labelling_tool.py -q`. Report anything confusing (wording, buttons, keyboard keys) to Nikhil; he fixes the page. Do not edit files in `tools/label/`.
- The behaviour is in `parent4.md` section 10 and `tools/label/README.md`.
**Acceptance:** all four names work; the export validates; you can explain to the team in one minute how to use it.

## Task P2: The dataset builder (`atlas/brain/dataset.py`, D1 to D2)
`build_dataset(pool, label_files, synthetic, decisions=None, seed=7) -> dict` and `agreement_report(pool, label_files) -> dict`; CLI `python -m atlas.brain.dataset --pool P --labels L1 L2 L3 L4 --synthetic data/brain/synthetic.json --out labelling/dataset.json [--include-decisions]` (read and write through `atlas.storage`; local paths allowed only for the labels the team sends you).
- **Real labels:** a shared item (`assigned_to == "all"`) takes the majority of the non-unsure labels; a tie, or fewer than two non-unsure labels, leaves it out and lists it. A unique item takes its single label; `unsure` items are left out and counted. `agreement` is `unanimous`, `majority` or `single`.
- **Agreement report** on the shared 30: percent agreement and Cohen's kappa for each pair, a list of the items people disagreed on (id, text, each person's label), and a flag if disagreement is above 20%. The CLI exits with code 2 and says "fix the guide and relabel these" in that case.
- **Split:** the real labelled items are split into train and test, **50/50**, stratified by `group`, with at least two whole sources held out entirely in test where the data allows (say which). Test is **always real**. Synthetic items are train only; decision items are train only.
- **Weights:** real 3.0, decision 2.0, synthetic 1.0 (constants at the top of the file).
- `--include-decisions` reads `settings/fact_decisions.json` and the key facts of those items from the latest output: approved becomes `good`, denied becomes `bad` (reason null), origin `decision`.
- The output follows 6.3 and carries counts.
**Tests:** majority and tie handling; unsure left out; test has no synthetic or decision items; same seed same split; weights applied; agreement and kappa on a hand-calculated example; the flag at 20%.

## Task P3: The evaluator (`atlas/brain/evaluate.py`, D1 to D3)
`evaluate(predictions, dataset, split="test") -> dict`; CLI `python -m atlas.brain.evaluate --predictions FILE [--baseline POOL] --dataset FILE --write-doc docs/brain_results.md`.
- A prediction counts as "keep" when `keep` is true. Good = positive. Report precision, recall, F1, accuracy and the confusion counts on the chosen split, plus a 95% bootstrap interval for precision and recall (1,000 resamples, fixed seed), because the test set is small.
- Per `bad_reason`: how many of those bad sentences were correctly rejected. Per source: precision and recall.
- `baseline_predictions(pool) -> dict` makes a predictions file from the pool (`keep = kept_by_rules`, model `"rules_baseline"`), so you can compute **today's real accuracy** the moment the labels exist. You do not need Sachi's model for this.
- The report `docs/brain_results.md`: baseline and model side by side, the counts, and one honest sentence: either "the model beats the rules on precision with recall within 0.05, so it becomes the default" or "the model does not, so the rules stay the default".
- Predictions ids missing from the dataset, or test items missing from the predictions, are errors that name the ids.
**Tests:** precision and recall on a hand-made example; bootstrap is deterministic; missing ids raise; the baseline file is built from a pool; the verdict sentence is right in both cases.

## Task P4: Labelling day (D2)
Run the session: send everyone the pool file and the page, collect the four label files, run the validator and the dataset builder, show the agreement result, fix the guide with Nikhil if needed, publish `labelling/dataset.json`, tell Sachi. After training, make sure the laptop copies of the pool and labels are deleted (decision D1).

## Task P5: The Blocked screen (`web/api/routes_blocked.py`, `Blocked.jsx`, D2 to D3)
- Routes (Starlette `Route` list called `routes`): `GET /api/blocked` (the latest run's reports, each story merged with its review), `GET /api/blocked/{run_id}`, `POST /api/blocked/review` (`story_id`, `status` of `correct`, `wrong` or `unsure`, `by`; validates, calls `atlas.review.save_blocked_review`). Same error and JSON style as `web/api/server.py`. Build against a fixture in the shape of `parent4.md` 6.4 until Nikhil's output exists.
- `Blocked.jsx`: one card per story, in plain words, laid out as in the pipeline plan:
  - the headline; a grade label ("Official filing", "Read from another website", "Headline only");
  - "**ABC's website blocked us:** link (not opened)";
  - "**Information gathered from:**" the links that were read, then "**Not read:**" the others with the reason in words (robots.txt says no, its terms forbid automation, no terms page found, social media, error);
  - the facts; "Also reported by"; when it was searched and the credits used;
  - **Correct / Wrong / Unsure** buttons that save with the person's name (a small name box remembered in the browser);
  - a calm empty state: "No coverage found for this company. The search returned nothing we may read." and the official filings if any.
- Wrong stories can be shown or hidden with a toggle.

## Task P6: Facts page scores and wiring (D3)
**Decision D9:** the Facts page scores wait until Sachi's trained model exists (`atlas/brain/weights/` is in the repo and a brain run has produced `fact_candidates`). Do the `server.py` and `App.jsx` wiring first; do the scores last, and skip them if the model is not ready by D3.
- `Facts.jsx`: next to each fact show its score (a small bar and the number) and a line "selected by a scoring model" when `fact_model` is set. A toggle "Show rejected candidates" lists `fact_candidates` that were not kept, each with its reasons in words (a question, advice, vague opening...). Facts from the rules (no model) look as today.
- `server.py` and `App.jsx`: include `routes_blocked.routes` and Ragini's `routes_search.routes`; add menu entries "Blocked" and "Find more sources" (Ragini's `FindSources.jsx` component); keep the localhost, password and JSON-only protections for the new routes.
**Tests:** route tests with Starlette's test client and fake storage (review saved, invalid status refused, empty state). `npm run build` passes.

## Task P7: Live check (D3 to D4)
With real files under `dev/parth`: show the Blocked screen for Ingersoll Rand, mark one story each way, check the review file; open the Facts page on a brain run and compare 10 facts with their scores. Take two screenshots for the team's slides. Report honestly what was missing.

## Acceptance criteria
- [ ] `pytest tests/test_dataset.py tests/test_evaluate.py tests/test_routes_blocked.py -q` passes offline; `npm run build` passes; `pytest tests/test_labelling_tool.py -q` still passes.
- [ ] The labelling day ran: all four label files validate.
- [ ] `dataset.json` is built with agreement reported; the test split is real only.
- [ ] The evaluator gives baseline and model numbers with intervals and the right verdict sentence.
- [ ] The Blocked screen saves Correct, Wrong and Unsure; the Facts page shows scores and reasons.
- [ ] No token or key anywhere.

## Do not
- Do not put synthetic or decision items in the test split.
- Do not show the `group` of a sentence to the person labelling it.
- Do not edit the labelling page; ask Nikhil.
- Do not open any website that refuses us from the app or the routes.
- Do not edit other people's files (`models.py`, `blocked.py`, `search.py`, `extract.py`); ask the owner.
