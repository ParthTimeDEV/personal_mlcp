# The fact brain

The fact brain decides which sentences of an article become its key facts. It only selects. It never writes, rewrites or shortens a sentence with a model; the one change a stored sentence gets is the existing cut to 200 characters in `atlas/extract.py`.

Status on 2026-12-05: the code, tests, made-up training data and labelling guide are in. The real model has not been trained yet, because the embedding model has to run on a laptop with internet access the first time. The results section below stays empty until Parth's evaluator has run on the hidden test split.

## How it works

1. Candidates. `_candidate_sentences` in `atlas/extract.py` takes every sentence of the cleaned article that has at least 20 characters, is not boilerplate, is not all capitals and is not a piece of the title. Names are removed again and each sentence is cut to 200 characters.
2. Hard rules (`atlas/brain/rules.py`). Narrow rules reject what is clearly not a fact and name the reason: `question`, `how_to_advice`, `advertising`, `vague_reference`, `cut_off`, `page_text`. A rejected sentence gets score 0.
3. Features. Each remaining sentence becomes the 384-number embedding from `atlas/brain/embed.py` (all-MiniLM-L6-v2, Apache-2.0, not retrained) plus 20 grammar features from spaCy (`atlas/brain/features.py`).
4. Score. A logistic regression gives a score from 0 to 1. A sentence is kept when its score is at or above the threshold; otherwise its reason is `low_score`.
5. Selection. `select_facts` sorts by score, drops near copies (RapidFuzz `token_set_ratio` 92 or more), stores the best 6 as `fact_candidates` and the best 3 kept ones as `key_facts`. `fact_model` records the model name.

Mode `rules` (the default) runs today's code line for line. Mode `brain` needs the weights and the embedding model; if either is missing, `configure` raises `BrainNotAvailable` and the run stops. There is no fallback.

## Data

- `data/brain/synthetic.json`: 300 good and 300 bad made-up sentences with invented company names, built by `data/brain/make_synthetic.py` (seed 7). The bad ones cover all eight codes (37 or 38 each); 154 are hard negatives that contain numbers or event verbs.
- `labelling/dataset.json` (Parth): the real labelled sentences, split into train and test, plus the synthetic ones as train with lower weight.
- `tests/fixtures/brain_examples.json`: 87 real sentences (parent4.md 4.1 and the labelling pool) used only to test the rules. On it the rules reject none of the 31 good sentences and catch 52 of 55 bad ones with the right code.

## Training

`python -m atlas.brain.train` reads the dataset, picks the regularisation strength C from 0.1 to 10 by 5-fold cross-validation grouped by source, then holds out a quarter of the train sources to pick the threshold: the smallest score at which precision is 0.90 or more. Probabilities are calibrated (sigmoid) when each class has at least 100 train examples. The final model is fitted on all of train. The test split is only scored, for the predictions file. Same data and seed give the same weights.

Outputs: `atlas/brain/weights/fact_scorer_v1.joblib`, the model card `fact_scorer_v1.json`, and `labelling/predictions/fact_scorer_v1.json` for Parth's evaluator.

## Speed

Measured in the cloud sandbox with the hashing stand-in for the embedding: rules and grammar features for 3,000 sentences take about 4 seconds, and a 30-sentence article about 0.05 seconds. Nikhil measured the real embedding at about 220 sentences a second, which adds about 14 seconds for 3,000 sentences. Both are inside the targets (90 seconds and 0.5 seconds); this needs confirming on the laptop.

## Results

Pending the first real training run and Parth's evaluator. This section will hold precision and recall for the rules baseline and the model on the hidden test, recall of rejection per bad code, per-source numbers, five real mistakes, and the next step if precision 0.90 or recall 0.70 is missed.

## Known limits

- The `<PERSON>` rule (team rule in sachi4.md) rejects every sentence that still holds a removed name. The scrubber sometimes removes company words too ("<PERSON> Copco"), so some real news is lost. In the labelling pool 23 of the 300 sentences contain `<PERSON>`, 15 of them ones the old rules kept.
- `vague_reference` treats any capitalised word as a name, so "He grew up in Colorado" passes the rules and is left to the model.
- Sales language next to a number or a news verb is left to the model on purpose, so dated press-release sentences are not lost.

## How to retrain

```
python data/brain/make_synthetic.py
python -m atlas.brain.train --synthetic-only
python -m atlas.brain.train
python -m pytest tests/test_brain_*.py tests/test_extract_brain.py tests/test_synthetic.py -q
```

The second command is for the first day only. The third needs `labelling/dataset.json`. Add `--include-decisions` once clicks from the Facts page are in the dataset.
