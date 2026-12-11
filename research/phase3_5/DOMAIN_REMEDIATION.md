# Domain Remediation Plan

**Date:** 2026-12-11  
**Status:** Proposal; no new tasks implemented in this pass.

## Evaluation of proposed domains

| Domain | Verdict | Reason |
|---|---|---|
| Scheduling | **Adopt (priority 1)** | Distinct constraints (conflicts, availability, time windows). Supports realistic benign ordering/alternate-slot variants and real regressions (double-book/conflict ignore). |
| Database/API operations | **Adopt (priority 2)** | Distinct stateful read/write invariants (filter-before-write, idempotency, no destructive unscoped action). Good for trajectory+state assertions. |
| Document extraction | **Adopt with caution (priority 3)** | Useful for structured outputs and benign normalization, but ground-truth ambiguity risk is high. Needs strict schemas and narrow tasks. |

## Why no new tasks added now

Phase 3.5 constraints prioritize defensibility over count. Adding tasks now without independent spec review would repeat maintainer-authored leakage risk. Existing 3 post-hoc-tuned tasks also need disposition first.

## Minimum next additions (after review of revised specs)

- 2 scheduling tasks (conflict rejection, valid booking/reschedule) with deterministic calendar fixtures.
- 2 DB/API tasks (guarded update, idempotent create) with in-memory DB fixtures.
- 1 document extraction task (strict schema extraction + missing-field abstention) only if schema removes ambiguity.

Each new task must include: fresh spec, reference, >=2 buggy, >=2 benign, fixture hashes, rationale, tests, and reviewer adjudication before use.

## Primary benchmark boundary

Keep Stepfork-self-referential research-doc tasks in a separate "tool-semantic" appendix set. Primary confirmatory benchmark should be application domains (support/scheduling/DB-API/document) with no Stepfork product knowledge dependence.
