# Specification Freeze Record

**Date:** 2026-12-11  
**Status:** NOT FROZEN

## Scope

All 12 Phase 2 pilot tasks under `research/benchmark/tasks/` and any future Phase 3.5 tasks.

## Freeze criteria (required before "frozen")

- [ ] Revision history complete for every retained/revised/excluded task.
- [ ] Post-hoc tuned tasks either excluded or reworked and re-reviewed.
- [ ] Trajectory contracts declarative and schema-validated.
- [ ] No task-family-specific hidden evaluator logic.
- [ ] Ground-truth labels independently adjudicated.
- [ ] Reviewer package leakage audit completed.
- [ ] Freeze commit hash recorded.
- [ ] No further edits after freeze except versioned superseding tasks.

## Current state

- Revision history: created (initial, maintainer-authored).
- Post-hoc tuned tasks identified: 3 (`research.stepfork_overview.v1`, `research.mutation_trace_level.v1`, `research.retrieval_evidence_supported.v1`).
- Exclusion/rework decisions: documented as proposed in `EXCLUDED_TASKS.md`; not independently adjudicated.
- Declarative trajectory evaluator: implemented for pilot schema; limitations remain (see `TRAJECTORY_EVALUATOR_AUDIT.md`).
- Independent review: not started.
- Freeze commit hash: not recorded (working tree contains unrelated user changes; no commit created).

## Decision

**No specification is frozen.** The benchmark MUST NOT be used for confirmatory claims until freeze criteria are met and recorded.
