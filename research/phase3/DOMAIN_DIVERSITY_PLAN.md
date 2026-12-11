# Domain Diversity Plan

**Date:** 2026-12-11  
**Status:** Proposal only. No new tasks implemented.

## Current coverage (Phase 2 pilot)

- **Support/refund (5 tasks):** deterministic policy lookup + order lookup + refund/deny decision. Narrow but coherent.
- **Research/doc QA (7 tasks):** Stepfork-doc factual QA with search/read/cite/abstain. Self-referential and narrow.

Gaps: no stateful multi-step workflows, no scheduling/calendar constraints, no DB/API mutation correctness beyond in-memory refund list, no document extraction/transformation, no mixed tool-error recovery.

## Candidate additional domains

| Domain | Behavioral requirements (different from pilot) | Why useful | Risk |
|---|---|---|---|
| Scheduling/calendar agent | time windows, conflicts, timezone/availability constraints, reschedule vs cancel, idempotent booking | Natural benign variants (equivalent slot ordering) and real regressions (double-book, wrong timezone) | Needs careful time fixtures |
| E-commerce order agent | cart/inventory/reservation, price/discount rules, address/shipping selection, idempotent checkout | Multi-step state and side effects; common real bugs | Can become too templated |
| Database/API ops agent | query-before-write, schema-aware updates, pagination/filter correctness, safe delete/rollback | Tests tool args/state transitions; relevant to coding agents | Needs deterministic DB mock |
| Document processing agent | extract fields from fixtures, validate schema, transform/route, redact PII | Different output structure; benign formatting variants | Ground truth can become fuzzy |
| Workflow/ticket routing agent | classification, SLA/priority rules, escalation, duplicate detection | Realistic support-adjacent but different from refunds | Label ambiguity risk |

## Recommended next domains (2-3)

1. **Scheduling/calendar agent** (highest priority) — introduces constraint satisfaction and conflict detection; benign variants include equivalent ordering/alternate valid slot selection when spec allows.
2. **Database/API operations agent** — introduces stateful read/write correctness and argument validation; regressions include wrong filter/update target/missing guard.
3. **Document processing/extraction agent** — introduces structured extraction with schema constraints; benign variants include field ordering/acceptable normalization.

Do **not** add more Stepfork-self-referential QA tasks or more refund-policy clones.

## Proposed task additions (max 9-12, only after review)

- Scheduling: 4 tasks (book available slot, reject conflict, reschedule preserves constraints, timezone-aware booking). 2 buggy + 2 benign each.
- DB/API: 4 tasks (safe update with precondition, paginated retrieval completeness, idempotent create, avoid destructive delete without filter). 
- Document extraction: 3-4 tasks (extract required fields, abstain on missing field, normalize date/currency per spec).

Total target: 23-24 tasks across 5 domains (including revised pilot survivors). Do not inflate with minor variants.

## Quality gate for new tasks

- Spec written before implementation/variants.
- No post-hoc tuning after seeing oracle outcomes.
- At least one benign variant that a run-pinned oracle would reject.
- At least one buggy variant that output-only oracle would miss but trajectory/state spec catches, and vice versa.
- Independent review before inclusion.
