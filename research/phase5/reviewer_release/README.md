# Reviewer Release Package (Phase 5 candidate)

**Status:** Maintainer-prepared. No independent review has occurred. Not independently validated. Not confirmatory-ready.

## Included
Only tasks with `review_release_status=eligible_for_independent_review` in `../benchmark_eligibility.json` are included.
Excluded post-hoc-tuned tasks are NOT included:
- research.stepfork_overview.v1
- research.mutation_trace_level.v1
- research.retrieval_evidence_supported.v1

## Files
- `tasks/*.spec_only.json` — Phase A (spec adequacy). No labels/rationales/ground truth/oracle outcomes.
- `tasks/*.variants_blinded.json` — blinded variants (IDs/callables only). No labels/rationales/outcomes.
- `tasks/*.with_variant_claims.json` — Phase B only (maintainer labels/rationales). No oracle outcomes.
- `REVIEW_FORM.md`, `ADJUDICATION_PROTOCOL.md`, `REVIEWER_INDEPENDENCE_PROTOCOL.md`.
- `release_manifest.json` — SHA-256 hashes of reviewer-visible artifacts.

## Rules
- Do not share or view hidden outcomes (`research/experiments/phase2_pilot/raw/`, not included).
- Reviewers must not see each other's responses before submission.
- Do not compute confirmatory performance statistics from pilot data.
