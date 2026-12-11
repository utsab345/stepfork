# Benchmark Eligibility (Phase 5)

**Date:** 2026-12-11  
**Source:** `research/benchmark/manifest.json`, task `provenance` fields, Phase 3.5/4 audits.  
**Machine-readable:** `research/phase5/benchmark_eligibility.json`.

## Status definitions (separate)

- `eligible_for_independent_review`: candidate may enter reviewer release package for independent spec/variant adjudication. **Does not mean confirmatory-eligible or validated.**
- `excluded_post_hoc_tuning`: excluded from independent review release and confirmatory selection due to post-hoc tuning/leakage.
- `pending_revision`: known issues require revision before review.
- `pending_independent_review`: not independently reviewed/adjudicated; cannot enter confirmatory set.

## Task decisions

| Task | Domain | Review release status | Confirmatory status | Rationale |
|---|---|---|---|---|
| `support.refund_eligible_window.v1` | support | eligible_for_independent_review | pending_independent_review | No known post-hoc tuning; maintainer-authored; needs independent review. |
| `support.refund_outside_window.v1` | support | eligible_for_independent_review | pending_independent_review | Same. |
| `support.refund_digital_goods.v1` | support | eligible_for_independent_review | pending_independent_review | Same. |
| `support.refund_not_delivered.v1` | support | eligible_for_independent_review | pending_independent_review | Same. |
| `support.refund_duplicate_charge.v1` | support | eligible_for_independent_review | pending_independent_review | Same. |
| `research.replay_modes.v1` | research | eligible_for_independent_review | pending_independent_review | No post-hoc tuning record in this pass; self-referential domain risk noted; needs review. |
| `research.evaluation_assertions.v1` | research | eligible_for_independent_review | pending_independent_review | Same. |
| `research.unknown_question_abstain.v1` | research | eligible_for_independent_review | pending_independent_review | Same. |
| `research.frozen_replay_semantics.v1` | research | eligible_for_independent_review | pending_independent_review | Same. |
| `scheduling.conflict_detection.v1` | scheduling | eligible_for_independent_review | pending_independent_review | New neutral-domain candidate; maintainer-authored same-session; needs review. |
| `stateful_db.suspended_account_block.v1` | stateful_db | eligible_for_independent_review | pending_independent_review | Same. |
| `doc_extraction.invoice_fields.v1` | doc_extraction | eligible_for_independent_review | pending_independent_review | Same; strict schema, no benign variant. |
| `research.stepfork_overview.v1` | research | excluded_post_hoc_tuning | excluded_post_hoc_tuning | Spec relaxed after observed pilot FP. |
| `research.mutation_trace_level.v1` | research | excluded_post_hoc_tuning | excluded_post_hoc_tuning | Spec relaxed after observed pilot FP. |
| `research.retrieval_evidence_supported.v1` | research | excluded_post_hoc_tuning | excluded_post_hoc_tuning | Spec adjusted after missed buggy case. |

## Confirmatory selection rule

A task may be selected for confirmatory experiments only when: not excluded, independently reviewed/adjudicated, frozen after review decisions, and included in a versioned frozen manifest. **No task currently meets this rule.**
