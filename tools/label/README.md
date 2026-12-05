# Labelling page

1. `git pull`, then double-click `tools/label/index.html` (use Chrome or Edge).
2. Choose your name and press Start. Your sentences are already in the project; there is nothing to load.
3. Click an answer (or press G, 1 to 8, U). It moves on by itself; Back lets you change one. Answers are kept in the browser as you go.
4. Press **Submit my labels**, choose the `labelling/labels` folder of the project (once), and `labels_<yourname>.json` is saved there. Then commit and push it.

The sentences live in `pool.js`, made by one command: `python tools/label/build_pool.py` (reads the chosen facts from Databricks, picks up to 300 at random, shares them out). Check a labels file with
`python tools/label/validate_labels.py pool_real.json labels/labels_<yourname>.json --require-complete`.
`sample_pool.json` and `sample_labels.json` are made-up examples for tests.
