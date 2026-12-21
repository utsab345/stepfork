# Stepfork Controlled Variant Study — Implementation Report

**Status:** Implementation/preparation complete for P6 and P10; P5 artifact created but **NOT run-ready**. **NO-GO retained for experiment execution.**
**Date:** 2026-12-21
**Scope:** Infrastructure only. No experiment was executed, no experimental results were generated, no production source was modified, no historical result/label was modified, and nothing was committed or pushed. The experiment is not authorized.

---

## 1. Objective

Implement the P5 single re-runnable runner and the P6 naive output-only comparator reference for the controlled variant study defined in `VARIANT_STUDY_DESIGN.md` and frozen in `VARIANT_STUDY_PREREGISTRATION.md` (v1.0, SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`), and create the P10 separate results directory. This report records what was implemented, verification results, remaining limitations, and the explicit GO/NO-GO decision.

This report is not evidence of experiment execution. No C1–C8 scenario was run and no actual-vs-expected comparison was performed.

---

## 2. Changed and added files

| File | Change | Status |
|---|---|---|
| `research/experiments/run_variant_study.py` | New P5 runner (C1–C8 × A/B/C × N=5, fail-closed setup, artifact hashing, manifest, separate output directory) | Added; **not run-ready** (audit found fatal conformance defect/no retries); not executed |
| `research/experiments/test_naive_comparator.py` | New P6 test-only naive comparator reference and 20 tests | Added; tests pass |
| `research/experiments/variant_study_results/` | New P10 separate results directory | Added; contains only `.gitkeep`; no experimental results |
| `research/experiments/VARIANT_STUDY_READINESS.md` | Updated P5/P6/P10 statuses and added Section 4.2 implementation/preparation report | Updated |
| `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` | Previously created; confirmed present (59,425 bytes, 2026-12-21) | P4 package prepared; P4 review/signature still pending |

No files under `src/stepfork/`, production code, historical `research/experiments/results/`, preregistration labels, or held-out evaluation artifacts were modified. No commit or push was made.

SHA-256 at time of writing:

- `run_variant_study.py`: `d3f65699f03137f3360dbbbfeaf2680cb956f8f13d3c61d780463678f79b22ac`
- `test_run_variant_study.py`: `3aa38c780b72b1f8bcc4f37454954083ad099b43f299cda9b38f71f18b08fd02`
- `test_naive_comparator.py`: `cd529cbbe68ac2ca94e641e351c4f25f180d0c468466ac9cbda54539d01b72de`
- `VARIANT_STUDY_PREREGISTRATION.md`: `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`
- `VARIANT_STUDY_READINESS.md`: `fb85e7e3733c6a2fd091bedebd5ee65e7eeb4ae954cb9a41d210e31eef151a84`

---

## 3. Implementation summary

### 3.1 Runner (`run_variant_study.py`) — P5 remediated

- Defines the 8 preregistered scenarios C1–C8 with exact calls, effect declarations, and external-state expectations.
- Runs all 24 `scenario/approach` combinations with N=5 repetitions, in deterministic order by scenario, approach (A, B, C), and repetition.
- Approach A: strict production replay via `ReplaySession.from_trace(..., comparison="strict")`; refuses calls requiring live execution.
- Approach B: production `compare_traces_dependency_aware` with identical effect declarations (source of truth for B verdicts).
- Approach C: `decide_output_only` with exact preregistered parameters `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`.
- Records per-run and per-unit conformance (`conform` / `mismatch` / `not_assessable`) against the preregistered expectation.
- Retry semantics per preregistration Section 7.2: infrastructure failures are retried up to `RETRIES=2` times (3 attempts total); a unit that still errors after retries is recorded as an error/invalid unit (`conformance="not_assessable"`), never silently excluded.
- Supports `--arm {algorithmic,practical,both}` (default `algorithmic`) and `--out-dir` (default `research/experiments/variant_study_results/`).
- Writes `raw/results.jsonl`, `raw/summary.json`, and `manifest.json`; includes artifact hashes, embedded expected-outcomes hash, dependency versions, actual Git HEAD/branch/dirty status, fixed trace/design timestamps (no hardcoded commit SHA).
- Fails closed on missing/invalid scenarios, missing effect metadata, non-JSON inputs, preregistration SHA mismatch, or infrastructure errors.
- Exit behavior: `0` on completion, `2` on setup/infrastructure errors or error/invalid units; mismatches are recorded as results.
- **Single authoritative, integrity-checked expected labels:** `EXPECTED_OUTCOMES` is no longer hardcoded. It is parsed at startup from Section 3.4 ("Expected outcomes table") of `VARIANT_STUDY_PREREGISTRATION.md` via `_parse_prereg_expected_outcomes()`, which integrity-checks that all 24 C1-C8 × A/B/C cells are present with valid verdicts and fail-closes (`StudySetupError`) on any mismatch or missing cell. No preregistered label is altered.
- Does not modify historical results, labels, preregistration, or production source.
- **P5 readiness: REMEDIATED for the audited defects, but the runner is still NOT executed.** The fatal conformance TypeError, missing retries, dropped per-run conformance, and hardcoded expected outcomes are fixed and covered by 12 runner unit tests (32 total with the naive comparator). End-to-end execution and the actual C1-C8 study remain unauthorized and were not run.

### 3.2 Naive comparator (`test_naive_comparator.py`)

- Test-only reference implementing the naive output-only semantics with `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`.
- No top-level pytest import; `_raises()` lazily imports pytest so the module is importable without pytest.
- Validation: list/tuple of `Call`, non-empty string tool names, mapping args with string keys, JSON-scalar values only; rejects nested containers and unhashable args.
- Covers exact parameters via mock, benign reorder PASS, dependent reorder PASS (designed naive false negative), changed payload FAIL, missing call FAIL, extra duplicate FAIL, parameter effects, boundary cases, malformed inputs (non-list/tuple, non-string args keys, nested containers/unhashable args). Empty tool name is implemented but untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, and case sensitivity are untested. Same-call output mismatch is documented as out of scope; runtime outputs are ignored by design, so "output-only" is a misnomer for `(tool,args)` multiset comparison.

### 3.3 Results directory (`variant_study_results/`)

Separate from historical `research/experiments/results/`. Initially contains only `.gitkeep`; no experimental results exist there.

### 3.4 Runner unit tests (`test_run_variant_study.py`) — new

Synthetic fixtures only; the actual C1-C8 study is never executed and no results are generated. 12 tests, all passing:

- `test_repetition_result_has_conformance_field` — `RepetitionResult` carries a `conformance` field and is frozen (no post-construction mutation).
- `test_run_repetition_ok_conform` — mocked approach returning PASS against expected PASS → status ok, conformance `conform`.
- `test_run_repetition_ok_mismatch` — mocked approach returning FAIL against expected PASS → conformance `mismatch`.
- `test_run_repetition_retry_then_success` — `InfrastructureError` on attempts 1-2, success on attempt 3 → status ok; `call_count == 3` (1 + RETRIES=2).
- `test_run_repetition_retry_exhausted_is_error` — `InfrastructureError` on all 3 attempts → status error, `conformance="not_assessable"`, `error_type="InfrastructureError"`.
- `test_run_repetition_state_error_no_retry` — deterministic fixture error → error immediately, evaluator never called (no retry of fixture errors).
- `test_aggregate_unit_stable` — 5 identical PASS → stable, aggregated PASS, conform conform.
- `test_aggregate_unit_majority` — 3 PASS / 2 FAIL → majority PASS, conform conform.
- `test_aggregate_unit_tie` — 2-2-1 split → tie, aggregated UNCERTAIN, conform mismatch.
- `test_aggregate_unit_invalid_on_error` — any errored repetition → unit invalid, aggregated None, conform not_assessable, error_count tallied.
- `test_expected_outcomes_integrity` — parsed preregistration table yields exactly 24 C1-C8 × A/B/C cells with valid verdicts; spot-checks C1-A=PASS, C8-B=UNCERTAIN, C4-C=FAIL.
- `test_deterministic_unit_dict_serialization` — `_unit_public_dict` output is stable across `json.dumps(sort_keys=True)` serializations; repetition ordering preserved; per-run conformance present.

---

## 4. Verification results

| Check | Result |
|---|---|
| `python3 -m py_compile research/experiments/run_variant_study.py research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py` | OK |
| `run_variant_study.py --help` | OK; defaults `algorithmic`, N=5, output `variant_study_results/` |
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py -q` | **32 passed** (12 runner + 20 naive comparator) |
| Parsed preregistered expected outcomes vs known C1-C8 × A/B/C table | Exact match; 24 cells, valid verdicts; no label altered |
| Preregistration SHA-256 | Matches recorded `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` |
| Runner execution / end-to-end smoke test | Not run (execution unauthorized) |
| Experimental results generated | None; results directory contains only `.gitkeep` |
| Production source changes | None |
| Historical result/label changes | None |
| Commit/push | None |

Environment notes:

- Plain `python3` without `PYTHONPATH=src:.` fails with `ModuleNotFoundError: No module named 'stepfork'`; the repository is not installed, so `PYTHONPATH=src:.` is required.
- Plain `python3 -m pytest` fails at plugin load because pytest-qt is installed without Qt bindings (`PyQt5`/`PyQt6`/`PySide6` missing). `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` avoids this unrelated environment issue. The naive comparator test file has no top-level pytest dependency.

---

## 5. Remaining limitations

1. The runner has been remediated and unit-tested, but has not been end-to-end executed or smoke-tested against the real scenario fixtures. Manifest contents, exit codes for mismatch vs setup error, and actual B/preregistration conformance behavior for all 24 cells remain unverified until an authorized run.
2. Naive comparator tests mock the production `decide_output_only` for exact-parameter checks; they do not execute the production oracle.
3. The naive comparator is at `research/experiments/test_naive_comparator.py`, not the originally planned `tests/unit/benchmark_v2/test_naive_comparator.py`; the runner hashes the actual path. This deviation should be noted by reviewers.
4. P2 (genuine independent design review) and P4 (independent third-party label review) remain outstanding. P4 package preparation is not P4 completion; no approval is claimed.
5. P5/P6/P10 are implementation/preparation items only; they do not constitute review or authorization.

---

## 6. GO/NO-GO decision

**NO-GO for experiment execution.**

Rationale: P3 (preregistration) is complete with verified SHA; P6 naive-comparator tests pass (20/20); P10 results directory is separate and empty; P11 reproducibility commit prepared (`2ae7a4aa977e83f38afbb7e745b525483b9e7b28`, recorded in `FINAL_PRE_EXPERIMENT_AUDIT.md`). P5 runner defects are remediated and unit-tested (12 runner tests), but the runner is still NOT executed. However, GO requires independent review gates that cannot be satisfied by the implementation author: **P2 is not met** (self-review only, no independent sign-off) and **P4 is not performed** (no 24-cell dispositions, no independence attestation, no signature; exact review file absent). No third-party approval is claimed and none is fabricated.

**Path to GO:**

1. P4: independent third-party review by a reviewer who did not author the design, remediation, preregistration, or prior reviews; complete the 24-cell template and attestation; sign. Do not fabricate approval.
2. P2: genuine independent design review by a non-implementer; record sign-off or conditions.
3. Re-assess P2/P4/P5 and issue a fresh GO/NO-GO. P3/P5/P6/P10/P11 completion alone is not sufficient. Any future execution still requires separate authorization.

**Independent labeling or third-party review remains outstanding → retain NO-GO.**

**The experiment is not authorized and has not been run.**

---

## 7. Reproduction commands (tests only)

```bash
PYTHONPATH=src:. python3 -m py_compile research/experiments/run_variant_study.py research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py -q
```

The runner may be inspected with:

```bash
PYTHONPATH=src:. python3 research/experiments/run_variant_study.py --help
```

Do not run the runner or any study until P2/P4 are complete and the experiment is separately authorized.