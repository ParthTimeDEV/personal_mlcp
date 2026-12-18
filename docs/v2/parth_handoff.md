# Parth V2 Deliverable Review & Handoff Note

- **Branch:** `v2/parth` (branched from `upstream/main` at `df1ce52`, preserving all Stage 4 commits & local V1 files)
- **Author / Owner:** Parth
- **Date:** `2026-12-17`
- **Governing Docs:** `00_PARENT.md` (authoritative agreement) and `parth.md`
- **Reviewers:** Sachi (`config/v2/trl.yaml`), Ragini (`config/v2/profile.yaml`), Nikhil (shared contracts & store)

---

## 1. Deliverables Completed & File Paths

| Task | Deliverable File | Status | Ready for Review By |
|---|---|---|---|
| Task 1 — TRL Rules | [`config/v2/trl.yaml`](../../config/v2/trl.yaml) | Complete (provisional YAML schema + 3 verified examples) | **Sachi** (`assess.py`) |
| Task 2 — Scouting Profile | [`config/v2/profile.yaml`](../../config/v2/profile.yaml) | Complete (provisional YAML schema + mandatory constraints) | **Ragini** (`engine.py`, `research.py`) |
| Task 3 — Test Plan & 5 Companies | [`docs/v2/test_plan.md`](./test_plan.md) | Complete (5 verified startups across 41 `field_id`s + 8 checklists) | **All** |
| Task 4 — Whole-Flow Tests Spec | Documented in [`docs/v2/test_plan.md`](./test_plan.md) §5 (`tests/test_v2_flow.py` deferred) | Specification complete; executable `.py` blocked on missing Step A skeleton | **Nikhil, Ragini, Sachi** |
| Handoff Note | [`docs/v2/parth_handoff.md`](./parth_handoff.md) | Complete | **All** |

---

## 2. Verified Facts vs Provisional Decisions

### Verified Facts
- `upstream/main` (`df1ce52`, `Ragini Final ui`) in `nikhil191206/personal_mlcp` contains V1 + Stage 4 + `Final_UI/` (`port 5180`), and currently contains **no** `atlas/v2/`, `config/v2/`, or `tests/test_v2_*.py` files.
- Because `atlas/v2/` does not yet exist in `personal_mlcp`, **no V2 Python loader or engine exists to test against**. All key names in `config/v2/trl.yaml` and `config/v2/profile.yaml` are explicitly labelled `status: "provisional"` (`consumer_inspected: false`).
- All 8 public reference websites used across `config/v2/trl.yaml` (3 TRL examples) and `docs/v2/test_plan.md` (5 test startups) were verified HTTP 200 and `robots.txt` allowed via `AtlasCopcoStudentPoC` User-Agent on `2026-12-17`:
  - `carnotcompression.com`, `rejool.de`, `hydrostor.ca` (TRL examples)
  - `storelectric.com`, `hyethydrogen.com`, `grz-technologies.com`, `skyre-inc.com`, `polastech.co.jp` (Test plan startups)
  - *(Verified exclusion check: initial candidate `lontra.co.uk` was discovered during verification to be serving unrelated spam/casino content and was immediately excluded.)*
- Personal data fields (`ceo`, `contact`) and unverified metrics stay `"to complete"` across every test company.

### Provisional Decisions Made So Work Can Proceed Safely
1. **TRL Primary Public Standard (`config/v2/trl.yaml`):** Adopted the **European Commission Horizon Europe General Annexes TRL 1–9** verbatim `official_meaning`, cross-referenced with the **NASA Systems Engineering Handbook (SP-2016-6105)**, plus strict Atlas Copco industrial scouting anti-hype guardrails.
2. **Safe-by-Default Profile (`config/v2/profile.yaml`):**
   - `CP1`, `CP2`, `CP3` default to `"on"` (`auto_approve.enabled: false`).
   - `CP4` is locked to `mode: "on"`, `allow_auto: false`, `allow_off: false`, `mandatory: true`.
   - `reruns.max_reruns_per_checkpoint: 3`, `reruns.max_total_reruns_per_job: 6`, `reruns.scope_on_reject: "step_only"`.
   - `reminders`: initial 24h, repeat 24h, max 3, escalate 72h.
   - `channels`: `web_search` defaults to `false` (protects Firecrawl credits); `linkedin`, `blocked_domains`, `login_or_paywall`, `paid_databases` are `prohibited: true`, `locked_off: true`.
   - `search.max_search_calls_per_job: 5`, `request_delay_seconds: 3.0`, `compliance_and_privacy.save_quotes: false`, `allow_personal_data: false`, `allow_external_llm: false`.
3. **Deferring Executable `tests/test_v2_flow.py`:** Rather than fabricating imports or method signatures for `atlas.v2.*`, the exact 11 test cases and fixture contracts (`mem_store`, `no_network`, `fake_gate`, `step_call_counter`) are specified in `docs/v2/test_plan.md` §5 and ready for immediate coding once Step A lands.

---

## 3. Pending Confirmation from Sachi (Reviewing `config/v2/trl.yaml`)

When wiring `atlas/v2/assess.py`, please reply/confirm (no meeting required — annotate or comment on the PR):
1. Does the top-level `levels:` list (`level: 1..9`, `official_meaning`, `required_evidence`, `suggestive_keywords`, `insufficient_evidence`) match how `assess.py` will load `config/v2/trl.yaml`, or do you prefer a dict keyed by integer/string (`1: ...`)?
2. Should `assess.py` keep `trl: null` (None) when evidence is insufficient rather than forcing a guess, matching `Assessment.trl?` in `00_PARENT.md` §4.2?
3. Are the 3 manually assessed startups in `manual_validation_examples` (`Carnot Compression` TRL 6, `REJOOL PIONYR` TRL 7, `Hydrostor Goderich A-CAES` TRL 9) clear for testing your TRL scorer?

---

## 4. Pending Confirmation from Ragini (Reviewing `config/v2/profile.yaml`)

When wiring `atlas/v2/engine.py` and `atlas/v2/research.py`, please confirm on the PR:
1. Do you prefer nested YAML sections (`checkpoints`, `auto_approve`, `reruns`, `reminders`, `channels`, `search`) or flat Pydantic settings keys on a `V2Profile` model?
2. Should `auto_approve.confidence_threshold` be a float (`0.85`) or align with `DataPoint.confidence` strings (`"high"` / `"medium"` / `"low"`)?
3. Confirm exact channel names expected by `ResearchPlan.channels[]` and `research.collect` (`company_website`, `sec_edgar`, `gdelt`, `trade_rss_feeds`, `web_search`).
4. Does `reruns` enforce per-checkpoint caps (`3`), a job-wide cap (`6`), or both?

---

## 5. Dependencies & Blockers for Task 4 (`tests/test_v2_flow.py`)

| Missing Module / Dependency | Owner | Needed Before `tests/test_v2_flow.py` Can Run |
|---|---|---|
| `atlas/v2/models.py`, `atlas/v2/store.py` (with in-memory store) | Nikhil | Required for `Job`, `Decision`, `DataPoint`, `Document`, `Assessment`, `Report`, and offline persistence. |
| `atlas/v2/engine.py`, `research.py`, `registry.py` | Ragini | Required for `create_job`, `decide`, step-only reruns, profile loading, and blocked-domain filtering. |
| `atlas/v2/fields.py`, `planner.py`, `llm.py`, `extract.py`, `assess.py`, `review.py`, `report.py` | Sachi | Step A placeholder implementations needed so an end-to-end job transitions `QUEUED -> DONE` offline. |
| `python-docx` package (`requirements.txt`) | Nikhil / Sachi | Currently missing in `.venv` (`ModuleNotFoundError: No module named 'docx'`), needed before testing `report.export(job, "docx")`. |

---

## 6. Version 1 Regression & Stage 4 Preservation

- No Version 1 source files, models (`atlas/models.py`), configs (`config/*.yaml`), or Stage 4 label/dataset artifacts were modified or deleted on `v2/parth`.
- Pre-existing local untracked Stage 4 files (`labelling/labels/labels_parth_revised.json` and 4 local audit reports under `labelling/reports/`) remain untouched in the local working directory and are excluded from V2 commits.

---

## 7. Validation & Test Results (`2026-12-17`)

- `yaml.safe_load` & schema/constraint validation on `config/v2/trl.yaml`: **OK** (9 levels, zero duplicates, public references cited, 3 manual examples verified).
- `yaml.safe_load` & constraint validation on `config/v2/profile.yaml`: **OK** (CP4 locked `"on"`, explicit rerun/search limits, prohibited channels locked off, zero PII/raw text/external LLM flags enabled).
- `docs/v2/test_plan.md` completeness & URL compliance check: **OK** (41/41 V2 `field_id`s verified, zero disallowed hosts, `ceo`/`contact` kept `"to complete"`).
- `python -m atlas.contracts --check`: **Exited 0** (all V1 JSON Schemas up to date).
- Full Version 1 regression suite (`python -m pytest -q`): **798 passed, 1 skipped, 1 warning in 85.27s**.
