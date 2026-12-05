# sachi4.md: the brain (rules, grammar features, the scorer and its training, the 600 made-up examples, fitting it into extraction)

**Person:** Sachi. Read `onepage4.md`, then `parent4.md` fully (section 4 is yours). This file is your task spec and the prompt kit for your AI.

## Using this file with your AI
Give your AI, in order: (1) all of `parent4.md`, (2) this file, (3) `atlas/models.py`, `atlas/extract.py`, `config/keywords.yaml`, `tests/test_extract.py`,
(4) `atlas/brain/embed.py` once it is pushed (Nikhil, D1), (5) the kickoff prompt below. Demand the output format from `parent2.md` section 12.

### Kickoff prompt (paste as-is)
> You are helping me build a small model that chooses which sentences of a news article are good facts, for a market-scouting pipeline. I pasted the master brief (`parent4.md`), my task file and the current code.
> Implement the modules and tests in my task file with the exact signatures in `parent4.md` section 8. The model only **selects** existing sentences; it never writes or changes one. Pipeline: hard rules that name a reason,
> grammar features from spaCy (already installed), a frozen pre-trained sentence-embedding model, and a small scikit-learn classifier on top. Everything runs locally on a CPU; no sentence is sent to any outside service.
> Training uses a dataset file in the shape of `parent4.md` 6.3; **the test split is never used for training, tuning or choosing the threshold**. If the brain is switched on and its weights or embedding model cannot be loaded, raise a clear
> error (no silent fallback). With the brain off, `extract_item` must behave exactly as before. Everything is deterministic (fixed seeds). The embedding module (`atlas/brain/embed.py`, function `embed(texts)`) is written by a teammate: use it, and build against a fake until it exists. I also generate the 600 made-up training examples (300 good, 300 bad, invented names only). Return each file in full under a heading with its repo path, with offline tests, the commands to
> run, and a list of assumptions. If a requirement is ambiguous, ask me instead of choosing.

## Your files
| File | What |
|---|---|
| `atlas/brain/__init__.py` | the public API: `ScoredSentence`, `configure`, `score_sentences`, `select_facts`, `BrainNotAvailable` |
| `atlas/brain/rules.py` | hard rules that name a reason |
| `atlas/brain/features.py` | grammar features |
| `data/brain/synthetic.json`, `docs/labelling_guide.md` | the 600 made-up examples and the labelling guide |
| `atlas/brain/train.py` | training, validation, predictions file, model card |
| `atlas/brain/weights/` | the trained classifier (small) and its model card |
| `atlas/extract.py` | change: candidates, scoring, `fact_candidates`, `fact_model` |
| `docs/brain.md` | one page: what it is, data, numbers, limits, how to retrain |
| `tests/test_brain_*.py`, `tests/test_extract_brain.py`, `tests/test_synthetic.py`, `tests/fixtures/brain_examples.json` | tests |

## Task S0: Setup (D0)
`parent.md` section 12 setup; `storage_check` PASS under `ATLAS_PATH_PREFIX=dev/sachi`. Append any new package you need (`scikit-learn`, `joblib`) to `requirements.txt` and tell Nikhil. Running the embedding model is Nikhil's (decision D2): you call his `embed()`. Until it is pushed, use a tiny fake embedder inside your own tests; once pushed, `embed.use_backend("hashing")` gives you a stand-in for early plumbing.

## Task S1: Hard rules (`atlas/brain/rules.py`, D0 to D1)
`hard_reject(sentence, context=None) -> list[str]` returns reason codes from `parent4.md` 6.5. **High precision only**: a rule rejects only when it is sure; the model decides the rest.
- `question`: ends with a question mark, or starts with an interrogative and is a single clause.
- `how_to_advice`: teaser and advice phrases ("learn how", "find out", "explore", "discover", "in this article", "we will", "you can"), second person ("you", "your", "we", "our") used as advice, imperative verbs at the start.
- `advertising`: stock sales language ("leading provider of", "comprehensive portfolio of solutions", "world-class", "best-in-class").
- `vague_reference`: starts with These, Those, This, It, They, He, She, There, Here, As, And, But, So and has no named company or product in it.
- `cut_off`: no sentence-ending punctuation and ends on a stopword, unbalanced quotes or brackets, leftover markup or a `<PERSON>`-style placeholder.
- `page_text`: navigation, cookie, subscribe, copyright, privacy, phone numbers, "click here".
- `off_topic` and `no_detail` are **model-only**; the rules never return them.
Build `tests/fixtures/brain_examples.json` from the real examples in `parent4.md` 4.1 plus at least 40 more you collect from our own runs (good and bad). The tests assert each rule fires on its examples and **does not** fire on good examples (for example a good sentence that contains the word "you" inside a quote must not be rejected by a careless rule).
**Acceptance:** zero good fixture examples rejected; at least 80% of the bad fixture examples of the six rule codes rejected with the right code.

## Task S2: Grammar features (`atlas/brain/features.py`, D1)
`features(sentence, context=None) -> dict[str, float]` with a fixed `FEATURE_NAMES` list. spaCy `en_core_web_sm` (already installed). At least: has a named subject (ORG, PRODUCT, GPE or a proper noun) , has a main verb, has an object or a number, has a date or money amount, number of tokens, number of characters, starts with a pronoun or demonstrative, starts with a conjunction, starts with an imperative verb, is a question, uses second person, share of capitalised words, has a quote, mentions the context company, mentions the title's company, sentence ends with punctuation. Tests on 20 hand-checked sentences.

## Task S3: The 600 made-up examples and the labelling guide (D0 to D1)
Generate with your AI in batches, then review at least 10% by hand.
- `data/brain/synthetic.json` in the shape of 6.3: **300 good and 300 bad**. The bad ones cover the eight codes (about 37 each), and at least 60 of them are **hard negatives**: sentences that look like facts (they contain numbers or event verbs) but are advice, a question, advertising or vague.
- Invented company and product names only (no real brands, so nothing false is taught). Styles: acquisition, product launch, expansion or new plant, regulation or standard, partnership, appointment, financial results, product specification, event. Length 40 to 200 characters. English. No personal names.
- Vary wording; no near copies (RapidFuzz `token_set_ratio` below 92 between any two).
- `docs/labelling_guide.md`: one page for people: the definition of good (parent4 4.1), the eight bad codes with two **real** examples each, five tricky cases and the ruling for each (a press-release claim that is concrete is still good; a question is bad even if answered later; a sentence starting "The company..." with no company named earlier is `vague_reference`; and so on). Nikhil, Ragini and Parth read it before labelling day.
- `tests/test_synthetic.py`: counts, schema, unique ids, balance per code, no near duplicates, length bounds, no `@` or digits-only strings.
**Acceptance:** the test passes; a teammate labels a random 30 of your synthetic examples blind and agrees with your label on at least 27.

## Task S4: Training (`atlas/brain/train.py`, D1 to D3)
`python -m atlas.brain.train [--dataset PATH] [--synthetic-only] [--include-decisions] [--out atlas/brain/weights]`.
- **Day 1:** train on `data/brain/synthetic.json` alone so the plumbing and the integration work before real labels exist. You make this file in S3; start with the first 100 examples.
- **D2 onwards:** read `labelling/dataset.json` (Parth). Features are the embedding plus the grammar features. Classifier: logistic regression with `class_weight="balanced"`; per-item `weight` from the dataset (real sentences count more than synthetic ones). Choose settings by cross-validation **grouped by source** on the train split only. Calibrate the probabilities if there is enough data.
- **Threshold:** pick the smallest threshold that gives precision 0.90 or more on the **validation** part of train. **Never touch the test split** for anything except the final predictions file.
- Write `atlas/brain/weights/fact_scorer_v1.joblib` and `fact_scorer_v1.json` (model card: dataset id, counts per origin, validation metrics, embedding model name and licence (from `embed.model_info()`), threshold, date, git commit, seeds).
- Write `labelling/predictions/fact_scorer_v1.json` (6.3) for every dataset item (train and test). Parth's evaluator reads it; you do not compute the final test numbers yourself.
**Tests:** the same seed gives the same weights; test items never enter fitting (assert on ids); a missing dataset gives a clear error; the model card has every field.

## Task S5: The public API (`atlas/brain/__init__.py`, D2)
Exactly the signatures in section 8. `score_sentences` applies the hard rules first (a hard-rejected sentence gets score 0.0, `keep=False`, the rule's reason) and the model for the rest (`keep = score >= threshold`, otherwise `reasons=["low_score"]`). It scores the whole list in one embedding batch. `select_facts` returns the top `keep` kept sentences and the top `candidates` overall, with no near duplicates (`token_set_ratio` below 92). `configure(mode, threshold, candidates, shown)` is called by `run.py`; the default mode is `"rules"`. In `"brain"` mode a missing model raises `BrainNotAvailable` (catch Nikhil's `EmbeddingUnavailable` and re-raise it as `BrainNotAvailable`). Nothing here changes or writes a sentence.

## Task S6: Fitting it into extraction (`atlas/extract.py`, D2 to D3)
- Add `_candidate_sentences(clean_text, title)`: the **same definition Ragini's pool uses**: at least 20 characters, not `BOILERPLATE`, not all capitals, not the title, then names removed and shortened to 200 characters.
- In brain mode, `extract_item` scores all candidates in one batch, stores the best `fact_candidates_kept` as `Item.fact_candidates` (`FactCandidate`: text, score, kept, reasons), sets `key_facts` to the top `facts_shown` that pass, and sets `fact_model` (for example `"fact_scorer_v1"`). If none pass, `key_facts` is empty. The fact-or-claim label logic is unchanged.
- In rules mode the code path is today's, line for line. The signature of `extract_item` does not change.
- Speed: an article of about 30 sentences scores in under half a second on this CPU after the model is loaded.
**Tests:** brain off gives output identical to the current tests; brain on with a fake scorer picks the expected sentences and stores the candidates; no candidate is longer than 200 characters or contains a removed name; a missing model raises `BrainNotAvailable` and `run.py` stops (Nikhil's wiring).

## Task S7: Results and the model card (`docs/brain.md`, D3)
Once Parth's evaluator has run, write one page: what the brain is, the data (counts), precision and recall for the baseline and the model on the hidden test, recall of rejection per bad code, per-source results, what it gets wrong (five real mistakes), speed, how to retrain. If the targets (precision 0.90, recall 0.70) are missed, say so plainly and propose the next step (more labels, or the SetFit fine-tuning); do not tune on the test split to hit them.

## Task S8: Live check (D3 to D4)
Under `dev/sachi` run the pipeline with `fact_brain = "brain"` on 3 sources and hand-check 20 facts (10 chosen, 10 rejected-with-score-near-the-threshold) against their articles. Report precision by eye and any pattern the model misses.

## Acceptance criteria
- [ ] `pytest tests/test_brain_*.py tests/test_extract_brain.py tests/test_extract.py -q` passes offline.
- [ ] Brain off equals today's output; brain on never changes a sentence; a missing model is a clear error.
- [ ] Training is deterministic; the test split is never used to fit, tune or pick the threshold.
- [ ] `synthetic.json` passes its tests and the blind check.
- [ ] Predictions file produced; the evaluator numbers are reported honestly against the baseline.
- [ ] 3,000 sentences score in 90 seconds or less on the laptop CPU.
- [ ] `docs/brain.md` written.

## Do not
- Do not send any sentence to an outside service for scoring or labelling.
- Do not generate, rewrite or shorten sentences with a model; selection only.
- Do not use the test split for training, tuning or choosing the threshold.
- Do not hide a failure with a fallback; stop with a clear error.
- Do not edit `models.py`, `run.py`, `blocked.py` or the website; ask the owner.
