# Phase 3.5 Report — Spec Remediation & Benchmark Hardening

**Date:** 2026-12-11  
**Status:** Infrastructure hardening in progress. **NOT ready for confirmatory experiment. NOT independently reviewed.**

## Scope / constraints

No `src/stepfork/` changes. No Phase 2 raw results overwritten. No confirmatory benchmark run or significance claims. No fabricated reviews.

## Work completed

1. **Benchmark metadata integrity fix (critical):** `ground_truth.buggy_variants_violate_spec` and `benign_variants_preserve_spec` were swapped in all 12 task JSONs; corrected in place. Validator now checks ground-truth/variant ID consistency.
2. **Declarative trajectory evaluator:** added `research/experiments/phase2_pilot/trajectory.py` (schema validation + evaluator) and refactored `harness.spec_trajectory_pass` to evaluate `specification.trajectory_contract` (no task-family branching).
3. **Task contracts updated:** all 12 task specs now include `trajectory_contract`; research contracts include output-linked citation/used_docs constraints. `oracle_notes` updated.
4. **Tests:** added `tests/research/test_trajectory_schema.py` (13 tests, passing). `research/benchmark/validate_benchmark.py` passes.
5. **Freeze/tuning docs:** `SPECIFICATION_FREEZE.md` (NOT FROZEN), `SPECIFICATION_REVISION_HISTORY.md`, `EXCLUDED_TASKS.md`.
6. **Domain/reviewer audits:** `DOMAIN_REMEDIATION.md`, `REVIEWER_PACKAGE_AUDIT.md`, `REVIEWER_RELEASE_CHECKLIST.md`, `TRAJECTORY_SCHEMA.md`, `TRAJECTORY_EVALUATOR_AUDIT.md`.
7. **Reviewer package regenerated** from current task specs (no `expected_oracles`/`ground_truth` in reviewer copies).

## Post-hoc tuning incident (disclosure)

Phase 2 pilot run `20261211T091827Z` was inspected; 3 research task output contracts were then changed to fix observed benign FP/missed bug (`research.stepfork_overview.v1`, `research.mutation_trace_level.v1`, `research.retrieval_evidence_supported.v1`); rerun produced `20261211T091919Z`. These tasks are **excluded from confirmatory set** pending fresh independent spec/review (see `EXCLUDED_TASKS.md`). Pilot results remain exploratory only.

## Remaining gaps (blocking confirmatory use)

- No independent benchmark review/adjudication.
- 3 post-hoc-tuned tasks excluded but not replaced with neutral-domain tasks.
- Support/research tasks still maintainer-authored, templated/self-referential; benign variants weak.
- Output-contract evaluator still bespoke string-containment (not fully declarative); involved in tuning incident.
- No reviewer leakage disclosure in package README yet (audit flags it).
- No confirmatory-size scenario expansion; power/sensitivity still unvalidated.
- No real-agent trajectory traces.

## Readiness verdict

**Not ready for confirmatory experiment.** Conditionally closer to independent review only after: adding tuning disclosure to reviewer package, independent review of revised/excluded decisions, and replacing/repairing excluded tasks with fresh neutral-domain specs.
