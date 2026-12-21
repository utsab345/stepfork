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

- `run_variant_study.py`: `03ecfe83d8cc90662f91c3a062515d1225393e89a1a532ecd4a7ae9b7a8b41b4`
- `test_naive_comparator.py`: `cd529cbbe68ac2ca94e641e351c4f25f180d0c468466ac9cbda54539d01b72de`
- `VARIANT_STUDY_PREREGISTRATION.md`: `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`
- `VARIANT_STUDY_READINESS.md`: `fb85e7e3733c6a2fd091bedebd5ee65e7eeb4ae954cb9a41d210e31eef151a84`

---

## 3. Implementation summary

### 3.1 Runner (`run_variant_study.py`)

- Defines the 8 preregistered scenarios C1–C8 with exact calls, effect declarations, expected outcomes, and external-state expectations.
- Runs all 24 `scenario/approach` combinations with N=5 repetitions, in deterministic order by scenario, approach (A, B, C), and repetition.
- Approach A: strict production replay via `ReplaySession.from_trace(..., comparison="strict")`; refuses calls requiring live execution.
- Approach B: production `compare_traces_dependency_aware` with identical effect declarations.
- Approach C: `decide_output_only` with exact preregistered parameters `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`.
- Records the actual B verdict plus a preregistration conformance warning for the precedence-dependent C8/B case rather than forcing `UNCERTAIN`.
- Supports `--arm {algorithmic,practical,both}` (default `algorithmic`) and `--out-dir` (default `research/experiments/variant_study_results/`).
- Writes `raw/results.jsonl`, `raw/summary.json`, and `manifest.json`; includes artifact hashes for the runner, naive comparator, preregistration, and design when present, plus embedded expected-outcomes hash, dependency versions (`stepfork`, `pydantic`, `rich`, `typer`), actual Git HEAD/branch/dirty status, and fixed trace/design timestamps (no hardcoded commit SHA).
- Fails closed on missing/invalid scenarios, missing effect metadata, non-JSON inputs, preregistration SHA mismatch, or infrastructure errors; failed observations are recorded, never silently excluded.
- Exit behavior: `0` on completion, `2` on setup/infrastructure errors or error/invalid units; mismatches are recorded as results.
- Does not modify historical results, labels, preregistration, or production source.
- **RUN-READINESS: No.** Final audit found a fatal `RepetitionResult` conformance-construction TypeError at `research/experiments/run_variant_study.py:1086`, no retry implementation despite prereg 7.2, dropped per-run conformance, and hardcoded expected outcomes. It must be fixed and tested before any execution; execution remains unauthorized anyway.

### 3.2 Naive comparator (`test_naive_comparator.py`)

- Test-only reference implementing the naive output-only semantics with `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`.
- No top-level pytest import; `_raises()` lazily imports pytest so the module is importable without pytest.
- Validation: list/tuple of `Call`, non-empty string tool names, mapping args with string keys, JSON-scalar values only; rejects nested containers and unhashable args.
- Covers exact parameters via mock, benign reorder PASS, dependent reorder PASS (designed naive false negative), changed payload FAIL, missing call FAIL, extra duplicate FAIL, parameter effects, boundary cases, malformed inputs (non-list/tuple, non-string args keys, nested containers/unhashable args). Empty tool name is implemented but untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, and case sensitivity are untested. Same-call output mismatch is documented as out of scope; runtime outputs are ignored by design, so "output-only" is a misnomer for `(tool,args)` multiset comparison.

### 3.3 Results directory (`variant_study_results/`)

Separate from historical `research/experiments/results/`. Initially contains only `.gitkeep`; no experimental results exist there.

---

## 4. Verification results

| Check | Result |
|---|---|
| `python3 -m py_compile research/experiments/run_variant_study.py research/experiments/test_naive_comparator.py` | OK |
| `run_variant_study.py --help` | OK; defaults `algorithmic`, N=5, output `variant_study_results/` |
| `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_naive_comparator.py -q` | **20 passed in 0.11s** |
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

1. The runner has not been executed or end-to-end smoke-tested. Manifest contents, exit codes for mismatch vs setup error, and actual B/preregistration conformance behavior for all 24 cells are unverified.
2. Naive comparator tests mock the production `decide_output_only` for exact-parameter checks; they do not execute the production oracle.
3. The naive comparator is at `research/experiments/test_naive_comparator.py`, not the originally planned `tests/unit/benchmark_v2/test_naive_comparator.py`; the runner hashes the actual path. This is a deviation from the earlier plan and should be noted by reviewers.
4. P11 remains outstanding: no experiment artifacts committed and no reproducibility commit SHA identified.
5. P2 (genuine independent design review) and P4 (independent third-party label review) remain outstanding. P4 package preparation is not P4 completion; no approval is claimed.
6. P5/P6/P10 are implementation/preparation items only; they do not constitute review or authorization.

---

## 6. GO/NO-GO decision

**NO-GO for experiment execution.**

Rationale: P3 (preregistration) is complete and P6/P10 are complete for their scopes. P5 exists but is **NOT run-ready** (fatal conformance defect at `run_variant_study.py:1086`, no retries, no runner tests). P4 independent third-party review is Pending — the package is author-prepared, not a review, and no independent reviewer has signed. P2 genuine independent design review is not met, and P11 reproducibility commit identification is outstanding. No execution has occurred and no results exist. No third-party approval is claimed.

**Path to GO:**

1. P4: independent third-party review by a reviewer who did not author the design, remediation, preregistration, or prior reviews; complete the 24-cell template and attestation; sign. Do not fabricate approval.
2. P2: genuine independent design review by a non-implementer; record sign-off or conditions.
3. P5 remediation before any execution: fix the fatal conformance defect at `run_variant_study.py:1086`, implement retries per prereg 7.2, persist per-run conformance, and add runner tests for exit codes, ordering/schema/hashes, fail-closed setup, C8/B conformance, aggregation/tie, practical-arm effects matrix, and no historical writes. Re-run `py_compile`/`--help`/20 naive-comparator tests; still no study execution until authorized.
4. P11: identify reproducibility commit SHA once experiment artifacts are committed; record preregistration SHA-256 in the results manifest.
5. Re-assess P2/P4/P5/P11 and issue a fresh GO/NO-GO. P3/P5/P6/P10 completion alone is not sufficient. Any future execution still requires separate authorization.

**Independent labeling or third-party review remains outstanding → retain NO-GO.**

**The experiment is not authorized and has not been run.**

---

## 7. Reproduction commands (tests only)

```bash
PYTHONPATH=src:. python3 -m py_compile research/experiments/run_variant_study.py research/experiments/test_naive_comparator.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_naive_comparator.py -q
```

The runner may be inspected with:

```bash
PYTHONPATH=src:. python3 research/experiments/run_variant_study.py --help
```

Do not run the runner or any study until P2/P4 are complete and the experiment is separately authorized.