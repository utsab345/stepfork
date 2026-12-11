# Specification Freeze Candidate (Phase 5)

**Date:** 2026-12-11  
**Status:** TECHNICAL FREEZE CANDIDATE ONLY — NOT scientifically validated, NOT independently reviewed.

## What is frozen (candidate)

Machine-readable artifact identity is recorded in `research/phase5/freeze_manifest.json` (SHA-256 for each task JSON, specification object, trajectory contract, output contract, and fixture hashes). Reviewer-visible package hashes are recorded in `research/phase5/reviewer_release/release_manifest.json`.

## What a hash means

A hash establishes **artifact identity** (the bytes/content reviewed or executed). It does **not** establish correctness, fairness, independence, validity, or suitability for confirmatory claims.

## Freeze scope

- 15 task JSONs under `research/benchmark/tasks/` (including 3 excluded tasks retained as records).
- Associated fixtures under `research/benchmark/fixtures/`.
- Case implementations under `research/benchmark/cases/`.
- Declarative trajectory evaluator `research/experiments/phase2_pilot/trajectory.py`.
- Harness evaluator `research/experiments/phase2_pilot/harness.py`.

## Revisions recorded

See `research/phase3_5/SPECIFICATION_REVISION_HISTORY.md` (includes Phase 2 post-hoc tuning incident and Phase 3.5/4 administrative/candidate additions).

## Known non-frozen issues

- All included tasks are maintainer-authored; expected outcomes were known during same-session spec+implementation for Phase 4 candidates.
- 3 excluded tasks remain contaminated by post-hoc tuning (excluded, not repaired).
- No independent review occurred.
- No freeze commit hash (working tree contains unrelated user changes; no commit made).

## Freeze rule

Any change to a candidate spec/contract/fixture/case after this point requires: new hash, revision-history entry, version bump, and reset of review status for affected task.
