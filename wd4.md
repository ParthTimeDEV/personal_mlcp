# wd4.md: work distribution for the brain layer and the backend pipeline (one page)

Read `onepage4.md`, then `parent4.md` (the full brief), then your own file. The earlier stages are done and on `main`.

**New work:** (1) the brain layer, which picks only facts that make sense; (2) the backend pipeline: B (blocked websites), C (find more sources), and the search layer.
**Already done, so nobody waits:** the pipeline, `atlas/channels.py` (SEC filings), the website, the one-page report. Nikhil pushes the data shapes on D0.

## Who does what

| Person | Area | Main deliverables |
|---|---|---|
| **Nikhil** | Contracts, blocked pipeline B, running the English model | shared data shapes and schemas; B end to end (SEC, search, headline follow-up, copies merged, grading, reviews); `embed.py` (the English embedding model on the CPU, with a benchmark); own-brands list; settings and `run.py` wiring; wording updates |
| **Ragini** | Search layer, find more sources C | Firecrawl client with saved results and a credit ledger; the access check; C and its website panel |
| **Sachi** | The brain, and the 600 made-up examples | rules, grammar features, scorer training, evaluation numbers for the model, fitting it into `extract.py`; `synthetic.json` and the labelling guide |
| **Parth** | Labelling, dataset, evaluation, website screens | running the labelling day (the page is already built); dataset builder with agreement; evaluator and baseline; Blocked screen and Facts scores on the website |

## How the work connects (nobody waits idle)

```
Nikhil: shapes (D0) ---------------------------------------------- everyone codes against them
Nikhil: pool.js (done) --> [team labels] --> Parth: dataset.json --> Sachi: training --> brain --> extract.py
Sachi: synthetic.json -------------------------------------------^   (she trains on it first)
Nikhil: embed.py --------------------------------------------------^   (Sachi calls embed(); she uses a fake until it is pushed)
Ragini: search client + access check --> Nikhil: B --> blocked/*.json --> Parth: Blocked screen
Ragini: find sources (C) --> scout/shortlist.json --> Ragini: website panel
Parth: evaluator reads predictions files from Sachi and from the baseline
```
Every arrow is a **file in a fixed format** (parent4 section 6), so each person builds against a small fixture and does not wait.
The only real wait is the labelling day, when everyone labels.

## Load check (roughly equal)

| Person | Size |
|---|---|
| Nikhil | one large module (B), contracts, the embedding runtime and benchmark, wiring |
| Ragini | three medium modules (search, access check or C, pool) and one panel |
| Sachi | one large (model and training), three medium (rules and features, the 600 examples and guide, extraction fit) |
| Parth | two medium (dataset builder, evaluator), labelling day, and two screens |

## Stages (D0 is the day this is pushed)

| Stage | Nikhil | Ragini | Sachi | Parth |
|---|---|---|---|---|
| D0 | shapes, settings, schemas; push existing work; embedding runtime spike | key in `.env`, test search | setup, rules start | setup, try the labelling page |
| D0 to D1 | `embed.py` and benchmark | search client, ledger | rules and features, 600 examples, guide | dataset builder starts |
| D1 to D2 | B with fakes | access check | scorer and training on synthetic | dataset builder, evaluator, baseline |
| D2 | **everyone labels** | **everyone labels** | **everyone labels** | **everyone labels**, merge |
| D2 to D3 | B with real search, reviews, wiring | C and panel | train on real, evaluate, extraction fit | Blocked screen, Facts scores |
| D3 | end-to-end run | cap checks | results, threshold | screens on real data |
| D4 | final run, wording, tag | demo support | demo support | demo support |

## Shared rules (short version)

- A blocked website is **never opened**, by any route. A website with no terms page gives headline and link only. LinkedIn is never opened.
- The brain only **selects** sentences. It never writes or changes one. A model that cannot load stops the run with an error.
- Search credits are limited: Nikhil's and Ragini's code must obey the caps and the saved results.
- Short facts and links, never articles. Keys and tokens only in `.env`, never in chat or in git.
- Each file has one owner; ask the owner for changes. Commit only your own files; `git pull --rebase origin main` before `git push origin main`.
- Report in the format at the end of `parent4.md`. Do not say "works" until you ran it.
