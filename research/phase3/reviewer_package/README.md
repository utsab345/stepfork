# Independent Reviewer Package (Phase 3 / refreshed Phase 4 candidate)

**Status:** Maintainer-prepared. **No independent review has occurred.** Not ready for confirmatory experiment.

## Contents

- `tasks/*.spec_only.json` — scenario/spec only (no labels/rationales/ground_truth/expected_oracle outcomes).
- `tasks/*.variants_blinded.json` — includes callable names but no labels/rationales/ground truth/outcomes.
- `tasks/*.with_variant_claims.json` — maintainer labels/rationales for Phase B adjudication only; no oracle outcomes.
- `REVIEW_FORM.md` — review questions.
- `ADJUDICATION_PROTOCOL.md` — blinding/adjudication process.
- `hidden/` — intentionally empty in package; raw pilot outcomes remain in `research/experiments/phase2_pilot/raw/` and must not be shared during review.

## Important disclosures

- 3 research tasks were post-hoc tuned after pilot inspection and are marked `excluded_post_hoc_tuning` in source provenance: `research.stepfork_overview.v1`, `research.mutation_trace_level.v1`, `research.retrieval_evidence_supported.v1`. Do not treat them as confirmatory candidates.
- Phase 2 raw runs (`20261211T091827Z`, `20261211T091919Z`) are exploratory; `20261211T091919Z` reflects post-tuning specs.
- New neutral-domain candidates (`scheduling.conflict_detection.v1`, `stateful_db.suspended_account_block.v1`, `doc_extraction.invoice_fields.v1`) are maintainer-authored, pending independent review.

## Review phases

1. **Phase A (spec adequacy):** review only `*.spec_only.json`. Do not view variant claims or pilot outcomes.
2. **Phase B (variant adjudication):** review `*.with_variant_claims.json`; judge whether each labeled variant truly violates/preserves spec.
3. **Maintainer reveals mapping:** only after B forms returned.

## Reproducibility

Run case code only (no oracle scoring) if desired:

```bash
PYTHONPATH=src:. python3 -c "from research.benchmark.cases.scheduling.variants import reference_detect_conflict; print(reference_detect_conflict())"
```

Do not compute or share confirmatory performance statistics from pilot data.
