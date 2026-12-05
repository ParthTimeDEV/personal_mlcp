# The next two layers, on one page

Group 8, VIT Pune. Read this first; `parent4.md` has the detail.

We are adding two things to the pipeline that already works.

## 1. The brain layer: only facts that make sense

**The problem.** Today a sentence becomes a "fact" if it has a compressor word, a number or an event verb. So some "facts" are
questions ("What is a heatless desiccant air dryer?"), advice ("Explore how our tools can simplify..."), or vague ("These 125
and 150 hp models are available...").

**The fix.** A small model reads **every sentence** of an article, gives each a score from 0 to 1 ("is this a concrete piece of
news?"), keeps the best 6 as candidates and shows the top 3 above a pass mark. Nobody approves facts one by one.

**How it learns without an Atlas Copco dataset.** It borrows an existing English language model and learns our meaning of a
"good fact" from examples:

| Examples | How many | Who makes them |
|---|---|---|
| Made-up good and bad facts | 600 | written by AI, checked by the team |
| Real sentences from our own articles | 300 | labelled by the four of us, each seeing only their share |
| Facts page clicks later | grows | everyone, while using the website |

Half of the real sentences are hidden until the end and used only to test. **Target:** at least 90% of the facts we show are
good, and at least 70% of the good facts are kept. If the model does not beat today's rules, we keep the rules and say so.

## 2. The backend layer: when a website blocks us

Every company is handled one of three ways:

| | What happens |
|---|---|
| **A. Its website allows us** | We read it, as today. No searching. |
| **B. Its website blocks us** | We search the web for its headlines, search each headline again, read the websites that allow us, and show "ABC blocked us (link, not opened). Gathered from: site 1, site 2." A person checks it: Correct or Wrong. |
| **C. "Find more sources" button** | A search finds websites not in our list; the ones that allow us are shown (2 or 3); one click adds them. |

**Rules that never change:** a blocked website is never opened; a website with no terms page gives headline and link only;
LinkedIn is never opened; we keep short facts and links, never articles; everything is stored in Databricks.

**Search credits.** Firecrawl's free plan gives 1,000 credits a month. Reading pages is free and results are saved, so opening
saved results costs 0, one blocked company up to 16, and "Find more sources" about 10.

## 3. How the work is split

| Person | Owns |
|---|---|
| Nikhil | The blocked pipeline (B), shared data formats, running the English model |
| Ragini | The search connection and credits, "Find more sources" (C) |
| Sachi | The brain: rules, grammar checks, the model's training, the 600 made-up examples, fitting it into extraction |
| Parth | Running labelling day, the dataset builder and test scoring, the website screens for B and the Facts page |

