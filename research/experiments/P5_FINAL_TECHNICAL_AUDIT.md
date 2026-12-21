# P5 Final Technical Audit — Stepfork Variant-Study Runner

**File under audit:** `research/experiments/run_variant_study.py`
**Test file:** `research/experiments/test_run_variant_study.py`
**Prerequisite:** P5 (single re-runnable experiment script)
**Date:** 2026-12-21
**Constraint:** Technical audit only. The C1-C8 experiment was not executed. No results generated. No preregistered labels modified. No production source modified. No commit or push.

---

## 1. Unit test results

| Check | Result |
|---|---|
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py -q` | **32 passed** (12 runner + 20 naive comparator) |
| Runner file `py_compile` | OK |
| Test files `py_compile` | OK |

All 12 runner unit tests pass:
- `test_repetition_result_has_conformance_field`
- `test_run_repetition_ok_conform`
- `test_run_repetition_ok_mismatch`
- `test_run_repetition_retry_then_success`
- `test_run_repetition_retry_exhausted_is_error`
- `test_run_repetition_state_error_no_retry`
- `test_aggregate_unit_stable`
- `test_aggregate_unit_majority`
- `test_aggregate_unit_tie`
- `test_aggregate_unit_invalid_on_error`
- `test_expected_outcomes_integrity`
- `test_deterministic_unit_dict_serialization`

---

## 2. Retry behavior vs preregistration section 7.2

**Prereg §7.2 requirement:** "Infrastructure failure: an exception, timeout, malformed trace, invalid effect metadata, or inability to construct the scenario inputs after up to 2 identical retries. The unit is marked `EXCLUDED_INFRA` and reported with reason."

**Implementation** (`run_variant_study.py:1093-1121`):
- `RETRIES = 2` constant (`run_variant_study.py:91`)
- `_run_repetition` loops `for _attempt in range(RETRIES + 1)` → **3 attempts total** (1 initial + 2 retries), exactly matching "up to 2 retries".
- Only `InfrastructureError` is caught and retried; other exceptions propagate (fail-closed).
- On exhaustion: repetition recorded as `status="error"`, `conformance="not_assessable"`, `error_type`/`error_message` populated — reported with reason, never silently excluded.
- `_aggregate_unit` (`run_variant_study.py:1140-1164`) sets `unit_status="invalid"`, `aggregated_verdict=None`, `error_count` tallied, so the unit is excluded from inferential counts and reported.

**Terminology note:** The prereg says units are "marked `EXCLUDED_INFRA`"; the implementation uses `unit_status="invalid"` with per-repetition `status="error"` and an `error_type`/`error_message` reason. Functionally equivalent (unit excluded from counts, reason reported), but the literal label differs. This is an acceptable mapping, not a defect.

**Verdict: Retry behavior matches prereg §7.2 (3 attempts, retry-only-on-InfrastructureError, error reported with reason, unit excluded from counts).**

---

## 3. Infrastructure failures vs state errors — classification

| Condition | Classification | Retried? | Evidence |
|---|---|---|---|
| Deterministic fixture error (`state_errors`/`intermediate_errors` non-empty) | `status="error"`, `error_type="StateFixtureError"` | **No** — returns immediately, evaluator never called | `run_variant_study.py:1081-1092` |
| `InfrastructureError` from `_evaluate_approach` | `status="error"` after retries exhausted | **Yes** — up to 2 retries (3 attempts) | `run_variant_study.py:1094-1121` |
| Valid verdict (PASS/FAIL/UNCERTAIN) | `status="ok"`, `conformance` computed | N/A | `run_variant_study.py:1122-1137` |
| Unexpected non-`InfrastructureError` exception | Propagates uncaught (fail-closed) | No | `run_variant_study.py:1096` |

**Verdict: Correct.** State/fixture errors are deterministic and not retried; infrastructure errors are retried per §7.2; both are recorded, never silently excluded.

---

## 4. No failed observation is silently excluded

- Every repetition is recorded in `raw/results.jsonl` with `status`, `error_type`, `error_message`, `verdict` (null on error).
- `_aggregate_unit` counts `error_repetitions` and `invalid_units` in `summary.json` (`run_variant_study.py:1346-1384`).
- The manifest `counts` block reports `ok_repetitions`, `error_repetitions`, `invalid_units`, `conform_units`, `mismatch_units`, `not_assessable_units`.
- Failed/errored repetitions carry `conformance="not_assessable"` and are included in the repetition rows.

**Verdict: No failed observation is silently excluded; all are recorded and counted.**

---

## 5. Per-run conformance survives aggregation and serialization

- Per-repetition `conformance` is computed in `_run_repetition` (`run_variant_study.py:1122-1126`) and stored on the frozen `RepetitionResult` dataclass.
- `_unit_public_dict` (`run_variant_study.py:1248-1263`) serializes `r.conformance` for every repetition.
- `_write_results` (`run_variant_study.py:1319`) writes `conformance` into each `raw/results.jsonl` row.
- Unit-level `conformance` (`conform`/`mismatch`/`not_assessable`) is computed in `_aggregate_unit` and serialized at `run_variant_study.py:1244`.
- Tests verify: `test_run_repetition_ok_conform`, `test_run_repetition_ok_mismatch`, `test_deterministic_unit_dict_serialization`.

**Verdict: Per-run conformance is computed, stored, serialized to JSONL, and present in summary; survives aggregation.**

---

## 6. Expected-label parsing handles all 24 cells

**Prereading:** `EXPECTED_OUTCOMES` is no longer hardcoded. It is parsed at import time from Section 3.4 ("Expected outcomes table") of `VARIANT_STUDY_PREREGISTRATION.md` via `_parse_prereg_expected_outcomes()` (`run_variant_study.py:468-519`).

**Verification against known prereg table (C1-C8 × A/B/C):**
- Cell count: **24** (exactly 8 scenarios × 3 approaches)
- All verdicts valid (`PASS`/`FAIL`/`UNCERTAIN`)
- Spot checks: C1-A=PASS, C8-B=UNCERTAIN, C4-C=FAIL — all match

**Verdict: Parser produces exactly 24 valid cells matching the preregistration table.**

---

## 7. Parser detects missing, duplicate, malformed, or altered labels

Tamper tests performed against copies of the preregistration (real file unmodified):

| Tamper type | Detection | Mechanism |
|---|---|---|
| Missing cell (e.g., C8/C blank) | **Detected** → `StudySetupError` | Invalid verdict `''` rejected |
| Invalid verdict (e.g., `MAYBE`) | **Detected** → `StudySetupError` | Verdict not in {PASS, FAIL, UNCERTAIN} |
| Duplicate row within table | **Detected** → `StudySetupError` | `seen_keys` set, checked before insert |
| Malformed row (< 5 cells) | Skipped (separator/header), not mistaken for data | `len(cells) < 5` guard |

**Altered label (e.g., C1-A changed PASS→FAIL):** The parser accepts it as a structurally valid verdict (the preregistration may legitimately contain any valid verdict). Label alteration is instead caught by the **SHA-256 guard** in `main()` (`run_variant_study.py:1482-1490`): any modification to `VARIANT_STUDY_PREREGISTRATION.md` changes its hash, which no longer equals `PREREGISTRATION_SHA256`, and the runner raises `StudySetupError` and refuses to run. This is the correct defense-in-depth: parser = structural integrity; SHA guard = content integrity.

**Verdict: Missing, duplicate, and malformed labels are detected by the parser; altered labels are detected by the SHA-256 guard. No label silently passes undetected.**

---

## 8. Preregistration integrity verified against recorded SHA-256

- Runner constant `PREREGISTRATION_SHA256 = "26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b"` (`run_variant_study.py:76`)
- `main()` computes `sha256_file(PREREGISTRATION_PATH)` and compares to the constant (`run_variant_study.py:1482-1490`)
- Mismatch → `StudySetupError("preregistration SHA-256 mismatch... refusing to run")`, setup-error manifest written, exit code 2
- Independent verification: `sha256sum` of the file equals the constant and the recorded value

**Verdict: Preregistration integrity is verified against its recorded SHA-256 at startup; the runner fail-closes on any mismatch.**

---

## 9. Deterministic serialization is genuinely stable

- `_write_results` sorts repetition rows by `(scenario_id, approach_index, repetition)` (`run_variant_study.py:1328-1334`)
- Unit rows sorted identically (`run_variant_study.py:1340-1345`)
- `json.dumps(..., sort_keys=True, separators=(",", ":"))` for JSONL rows (`run_variant_study.py:1336-1337`)
- `json.dumps(..., indent=2, sort_keys=True)` for summary/manifest (`run_variant_study.py:1283-1286`)
- Test `test_deterministic_unit_dict_serialization` confirms identical `json.dumps(sort_keys=True)` output across repeated serializations of the same unit dict, with repetition ordering preserved and per-run conformance present.

**Verdict: Deterministic serialization is stable and verified by test.**

---

## 10. No actual C1-C8 experiment execution occurred

- `run_variant_study.py` was never invoked with scenario arguments; `--help` only was exercised.
- `_run_arm`/`_run_repetition` were exercised only via mocked unit tests (synthetic `None` traces, no real `ReplaySession` or `compare_traces_dependency_aware` calls on scenario fixtures).
- No `raw/results.jsonl`, `raw/summary.json`, or `manifest.json` was produced by an actual run.

**Verdict: No C1-C8 experiment execution occurred.**

---

## 11. Results directory contains only `.gitkeep`

- `research/experiments/variant_study_results/` contains exactly one file: `.gitkeep`
- No `raw/`, no `results.jsonl`, no `summary.json`, no `manifest.json`

**Verdict: Results directory contains only `.gitkeep`; no experimental results exist.**

---

## 12. No production or historical benchmark changes

- `git status --short src/stepfork` → empty (no production changes)
- `git status --short research/experiments/results/` → no tracked modifications (historical artifacts untouched; the `?? results/` entry is a pre-existing untracked directory, not modified by this audit)
- `VARIANT_STUDY_PREREGISTRATION.md` SHA-256 unchanged: `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`

**Verdict: No production source or historical benchmark changes; preregistration labels unmodified.**

---

## Summary of remediated defects (all resolved)

| Defect | Before | After |
|---|---|---|
| R-01 Fatal `RepetitionResult` conformance TypeError | `RepetitionResult` lacked `conformance` field; `_run_repetition` passed it → TypeError on every valid unit | `conformance` field added to frozen dataclass; all construction sites pass it |
| R-02 Missing retry behavior (prereg §7.2) | No retries; `InfrastructureError` → immediate error | 3 attempts (1 + RETRIES=2); exhaustion → error unit with reason |
| R-03 Per-run conformance dropped | `getattr(r, "conformance", None)` → always `None` | `r.conformance` serialized in every repetition row |
| R-04 Hardcoded expected outcomes | Static 24-cell dict, no runtime prereg cross-check | Parsed from prereg Section 3.4 with integrity check (24 cells, valid verdicts, duplicate detection) |

---

## P5 Technical GO/NO-GO decision

**P5 Technical: GO (remediated, ready for execution subject to independent review).**

All four audited defects are resolved and covered by unit tests. The runner:
- Compiles and exposes a working `--help`.
- Parses expected labels from the preregistration as the single authoritative source with integrity checks.
- Implements §7.2 retry semantics (3 attempts).
- Records per-run conformance through aggregation and serialization.
- Fail-closes on setup/infrastructure errors; records never excludes failed observations.
- Writes only to the separate results directory (currently empty).

**P5 readiness conditions met:** code compiles, 12 runner tests pass (32 total with naive comparator), preregistration SHA verified, parser tamper-detected, deterministic serialization confirmed, results directory empty, no production/historical changes.

---

## Overall experiment GO/NO-GO decision

**Overall experiment: NO-GO.**

P5 technical readiness does not authorize execution. The overall experiment remains blocked by independent-review prerequisites that the implementation author cannot supply:

| Prerequisite | Status | Blocker? |
|---|---|---|
| P1 Remediated design | Complete | No |
| P2 Independent design review (non-implementer signature/attestation) | **Outstanding — self-review only; `VARIANT_STUDY_FINAL_REVIEW.md` records REJECT** | **Yes** |
| P3 Preregistration (SHA verified) | Complete | No |
| P4 Independent label review (24-cell dispositions + signature; `P4_INDEPENDENT_LABEL_REVIEW.md` absent) | **Outstanding — package prepared only; no dispositions, attestation, or signature** | **Yes** |
| P5 Runner (remediated, unit-tested) | Complete (technical) | No |
| P6 Naive comparator (20/20 tests) | Complete | No |
| P7–P10 Environment/separation | Complete | No |
| P11 Reproducibility commit | Complete (`2ae7a4aa977e83f38afbb7e745b525483b9e7b28`, readiness at `0edace59139d708ba6a8a219134debbf4504ed50`) | No |

**Path to overall GO:** Complete P2 (genuine independent design reviewer) and P4 (genuine independent label reviewer with 24-cell dispositions and signature), then re-assess and issue a fresh GO/NO-GO, then obtain separate execution authorization. Until then: **NO-GO.**

**The experiment is not authorized and has not been run.**