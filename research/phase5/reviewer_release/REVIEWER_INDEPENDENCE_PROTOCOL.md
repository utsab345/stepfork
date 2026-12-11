# Reviewer Independence Protocol

**Status:** Protocol only. No reviewers engaged. No results collected.

## Reviewer requirements

- At least 2 independent reviewers.
- No reviewer may be the benchmark/task author or have edited the evaluated specs/variants.
- Reviewers must confirm no access to hidden outcomes or pilot scoring summaries.

## Blinding and sequence

1. **Phase A (independent):** each reviewer receives only `*.spec_only.json` and `REVIEW_FORM.md` sections for spec adequacy. No variant labels/rationales, no other reviewer's responses.
2. Reviewer submits Phase A responses.
3. **Phase B (independent):** each reviewer receives `*.with_variant_claims.json` (maintainer labels/rationales) and adjudicates each variant. No oracle outcomes, no hidden mappings, no other reviewer's responses.
4. Reviewer submits Phase B responses.
5. **Maintainer reveal:** after both submissions, maintainer may reveal hidden mappings/outcomes for transparency; revealed data cannot change submitted reviews.

## What reviewers assess

- Spec clarity/completeness/testability.
- Whether buggy variants truly violate the spec.
- Whether benign variants preserve the spec.
- Ambiguities, implementation leakage, unrealistic faults, missing constraints.

## Disagreement handling

- Record per-task reviewer decisions independently.
- Compute agreement only after submissions.
- Adjudicate disagreements with a documented third-party or maintainer rationale labeled as post-independent-adjudication.
- Do not overwrite original reviewer responses.

## Prohibited

- Fabricated reviewers/responses/agreement.
- Sharing pilot outputs before submission.
- Editing specs during review without version bump and reset.
- Treating maintainer adjudication as independent review.
