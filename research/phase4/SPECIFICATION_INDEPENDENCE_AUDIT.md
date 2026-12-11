# Specification Independence Audit (Phase 4)

**Date:** 2026-12-11

## Scope

Three new neutral-domain candidate tasks plus existing 12 tasks.

## New tasks

| Task | Spec author | Impl author | Authored before implementation? | Expected outcomes known during spec writing? | Revisions after first draft | Leakage risk |
|---|---|---|---|---|---|---|
| `scheduling.conflict_detection.v1` | Maintainer (agent-assisted) | Maintainer (agent-assisted) | **No** (spec and implementation authored in same session) | **Yes** (author knew intended pass/fail behavior) | Yes: schema reshaping to match validator; field names normalized (`result/calls` -> `output/tool_calls`) | High: same author/session as evaluator and cases. |
| `stateful_db.suspended_account_block.v1` | Maintainer (agent-assisted) | Maintainer (agent-assisted) | **No** | **Yes** | Yes: schema reshaping/field normalization | High. |
| `doc_extraction.invoice_fields.v1` | Maintainer (agent-assisted) | Maintainer (agent-assisted) | **No** | **Yes** | Yes: schema reshaping/field normalization; benign variant removed for strict-schema clarity | High. |

## Existing tasks

- 9 support/research tasks not in excluded set: maintainer-authored, pending independent review, authored in same project context as pilot harness.
- 3 excluded research tasks: maintainer-authored and **post-hoc tuned after observed pilot outcomes** (documented in `research/phase3_5/SPECIFICATION_REVISION_HISTORY.md`).

## Controls applied

- Specs stored as JSON with explicit output/trajectory contracts.
- Declarative trajectory evaluator (no task-id family branching).
- Revision/freeze/exclusion docs created.
- Reviewer package separates spec-only / blinded / claims.

## Missing controls (blocking)

- No independent spec author.
- No pre-implementation spec timestamp/commit separate from implementation.
- No independent adjudication of labels/rationales.
- No second author for variants.
- New tasks not frozen; no freeze commit hash.

## Verdict

**No task can be described as independently authored.** All new tasks must be labeled maintainer-authored and pending independent review.
