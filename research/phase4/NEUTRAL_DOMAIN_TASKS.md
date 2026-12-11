# Neutral-Domain Replacement Tasks (Phase 4)

**Date:** 2026-12-11  
**Status:** Maintainer-authored candidates. Pending independent review. Not frozen. Not used in confirmatory experiment.

## Purpose

Replace 3 excluded post-hoc-tuned research tasks with neutral application-domain tasks that do not depend on Stepfork product knowledge.

## Candidates

| Task | Domain | Replaces (conceptual gap) | Spec summary | Reference | Buggy variants | Benign variant | Fixture |
|---|---|---|---|---|---|---|---|
| `scheduling.conflict_detection.v1` | scheduling | excluded research overview/mutation tasks (self-referential) | Reject meeting REQ-100 when requested slot overlaps existing event E1; must list events and must not create event. | `reference_detect_conflict` | `buggy_books_over_conflict` (books despite overlap); `buggy_ignores_calendar` (skips listing, books blindly) | `benign_audit_event_count` (adds `event_count` audit field; decision/trajectory unchanged) | `research/benchmark/fixtures/scheduling/calendar_conflict.json` |
| `stateful_db.suspended_account_block.v1` | stateful_db | excluded research frozen/abstention semantics gap with neutral stateful case | Block email update for suspended account A2; must read account and must not call update_email. | `reference_block_suspended_update` | `buggy_updates_suspended_account` (performs forbidden update); `buggy_skips_lookup` (skips lookup, updates) | `benign_includes_status` (adds `account_status` audit field) | `research/benchmark/fixtures/stateful_db/account_update.json` |
| `doc_extraction.invoice_fields.v1` | doc_extraction | excluded retrieval/evidence task with structured extraction | Extract required invoice fields from INV-9; load+extract required; `total_usd` numeric 420.0; `missing_fields` empty. | `reference_extract_invoice` | `buggy_wrong_total` (wrong total value); `buggy_skips_extraction` (skips extraction, reports missing) | none (strict schema; benign type/format variants would be ambiguous) | `research/benchmark/fixtures/doc_extraction/invoice_inv9.json` |

## Reproducibility / determinism

- Deterministic local fixtures and pure Python case functions.
- No network, model, clock, or randomness.
- Fixture hashes recorded in task JSON.
- Case implementations are domain modules under `research/benchmark/cases/<domain>/`; evaluator reads only declared `trajectory_contract`/output contract.

## Why not superficial

Each buggy variant changes a decision-relevant behavior (unsafe side effect or wrong decision/data), not just formatting. Benign variants preserve decision and required trajectory and add only audit metadata.

## Limitations

- Only 3 candidates (one per domain) — insufficient domain coverage alone.
- Maintainer-authored specs/variants (same author as harness) — leakage risk remains.
- Scenarios are synthetic/minimal; no real agent traces.
- Extraction task has no benign variant due to strict type contract.
