# Adjudication Protocol — Independent Review

**Status:** Protocol draft. No reviewers assigned. No adjudication completed.

## Goals

- Obtain independent judgments about task/spec validity and buggy/benign labels.
- Prevent oracle outcomes from influencing labels.
- Produce auditable agreement/disagreement records.

## Reviewer independence

- Minimum 2 reviewers; preferred 3 for tie-breaking on small benchmark.
- Reviewers must not be benchmark authors and must not have tuned oracle/spec code.
- Reviewers work independently in Phase A/B and submit forms before discussion.
- Conflicts of interest and domain expertise recorded on each form.

## Blinding

- Phase A: reviewers see spec-only tasks, fixtures, code. No labels/rationales/ground truth/oracle outcomes.
- Phase B: reviewers see maintainer-declared labels/rationales. No oracle outcomes.
- Phase C (after B submission): maintainers may reveal oracle outcomes for discrepancy discussion only; original Phase A/B responses remain unchanged.

## What each reviewer evaluates

For each task:
- Specification unambiguous/complete/realistic?
- Independent of trace/output copying?
- Reference satisfies spec?
- Each buggy variant violates an explicit spec requirement?
- Each benign variant preserves spec?
- Label justified?
- Leakage/tuning concerns?

## Agreement measurement

- Per-item categorical agreement: percent agreement and Cohen's kappa (2 reviewers) / Fleiss' kappa (3+) for:
  - task disposition (accept/revise/reject)
  - variant label correctness (yes/no/unsure)
- Report raw counts and disagreements; do not hide unresolved items.
- "Unsure" counted separately and triggers adjudication.

## Disagreement resolution

1. Collect independent forms.
2. Compute agreement metrics.
3. For disagreements: hold adjudication meeting with moderator not acting as reviewer.
4. Reviewers cite spec lines/code lines; moderator records rationale.
5. Possible outcomes: accept maintainer label, revise task/spec/variant, reject variant, reject task.
6. If unresolved after discussion, mark task/variant `excluded_ambiguous`.

## Invalid task/variant handling

- Exclude invalid/ambiguous items from confirmatory metrics.
- Preserve them in repository with disposition and reason.
- Do not silently replace labels after seeing oracle outcomes.
- Any post-review spec/code change creates a new version ID and resets review status for changed items.

## Revision history

Maintain `research/phase3/review_log/` (to be created when review starts) with:
- reviewer form files (redacted if needed)
- agreement summary
- adjudication decisions
- task revision changelog
- final accepted/rejected/excluded list

## Minimum acceptance for confirmatory use

- >=2 independent reviewers completed Phase A/B.
- All confirmatory tasks accepted by both reviewers (or 2/3).
- No unresolved leakage/oracle-independence objection on included tasks.
- All included variants have agreed labels.
- Spec freeze date after final adjudication.
