# Phase 4 Report — Neutral-Domain Replacements & Review Preparation

**Date:** 2026-12-11  
**Status:** Candidate tasks added and validated. **Not independently reviewed. Not confirmatory-ready.**

## Changes made

- Added 3 neutral-domain candidate tasks (maintainer-authored, pending independent review):
  - `scheduling.conflict_detection.v1`
  - `stateful_db.suspended_account_block.v1`
  - `doc_extraction.invoice_fields.v1`
- Added deterministic fixtures/case implementations under `research/benchmark/fixtures/{scheduling,stateful_db,doc_extraction}` and `research/benchmark/cases/{scheduling,stateful_db,doc_extraction}`.
- Extended harness output-contract support minimally for typed/field-equals/status/missing_fields checks (generic, no task-id branching).
- Marked 3 post-hoc-tuned research tasks as `excluded_post_hoc_tuning` in source provenance.
- Updated manifest to include new tasks (15 total) and disclosure note.
- Regenerated reviewer package task copies from current specs.
- Added Phase 4 docs and tests.

## Validation (actual)

- `PYTHONPATH=src:. python3 research/benchmark/validate_benchmark.py` -> `ok`
- `python3 -m py_compile research/experiments/phase2_pilot/harness.py research/experiments/phase2_pilot/trajectory.py research/benchmark/validate_benchmark.py` -> pass
- `PYTHONPATH=src:. uv run pytest tests/research/test_trajectory_schema.py tests/research/test_phase4_candidate_tasks.py -q` -> `17 passed`
- Leakage checks: no `expected_oracles`/`ground_truth` and no `"pass"/"fail"` strings in `research/phase3/reviewer_package/tasks`.

## New candidate smoke (harness evaluation, not confirmatory benchmark)

- Scheduling: reference pass; 2 buggy fail combined spec; 1 benign passes spec/trajectory but fails exact/run-pinned.
- Stateful DB: reference pass; 2 buggy fail combined spec; 1 benign passes spec/trajectory but fails exact/run-pinned.
- Doc extraction: reference pass; 2 buggy fail combined spec; no benign variant.

## Final decision (separate)

1. **Are replacement tasks ready for independent review?** **Partially.** They are structurally valid and test-passing, but maintainer-authored in same session as implementation (leakage risk) and not frozen.
2. **Is the full reviewer package ready to send?** **No.** Needs exclusion filtering/candidate subset manifest, reviewer disclosure tightening, and freeze/version record.
3. **Are the specifications sufficiently frozen?** **No.** Freeze criteria unmet; no freeze commit hash; post-hoc tuning history still unresolved for excluded tasks.
4. **Has independent review actually occurred?** **No.**
5. **Is the benchmark ready for a confirmatory experiment?** **No.** Requires independent review/adjudication, frozen specs, exclusion handling, larger neutral-domain coverage, and confirmatory protocol execution.
