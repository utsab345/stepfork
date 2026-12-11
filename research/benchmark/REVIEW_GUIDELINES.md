# Benchmark Review Guidelines (Independent Validation Protocol)

**Status:** protocol only. No external validation has occurred for the Phase 2 pilot tasks.

## Purpose
Provide a checklist for external reviewers to assess whether benchmark tasks, labels, and oracle comparisons are scientifically valid.

## Reviewer inputs
- `research/protocol/PROTOCOL_V1.md`
- `research/benchmark/SCHEMA.md`
- task JSON files under `research/benchmark/tasks/`
- case implementations under `research/benchmark/cases/`
- fixtures and hashes
- raw experiment outputs (when available)

## 1. Task validity
- Is the task realistic and clearly scoped?
- Is the domain/context understandable?
- Are inputs/fixtures deterministic and sufficient?
- Can an independent engineer run the case?

## 2. Behavioral specification correctness
- Is the spec written independently of recorded traces?
- Are required/forbidden behaviors complete enough to judge correctness?
- Does the spec avoid overfitting to one accidental output when multiple outputs are acceptable?
- Are error/retrieval/state expectations explicit?

## 3. Bug validity (buggy variants)
For each buggy variant:
- Does the implementation actually violate the written spec?
- Is the violation realistic/plausible for an agent implementation?
- Is the label "buggy" correct (not merely different)?
- Is the root cause described accurately?

## 4. Benign variation validity
For each benign variant:
- Does it preserve all required spec behaviors?
- Is the variation plausible (format/order/benign refactor) rather than semantic drift?
- Would accepting it be correct under the spec?

## 5. Oracle independence
- Are spec-derived oracles based only on task spec/contract?
- Are run-pinned oracles clearly labeled as run-pinned?
- Is any oracle using the evaluated trace as its own ground truth? (must be no)
- Are all oracle conditions evaluated on the same cases?

## 6. Leakage and bias
- Any overlap between spec author and oracle tuning?
- Are mutation rationales/post-hoc labels influenced by observed oracle outcomes?
- Are tasks/templates duplicated in ways that inflate sample size?
- Are maintainer-authored tasks incorrectly presented as independently validated?

## 7. Reproducibility
- Can the reviewer reproduce case execution from documented commands?
- Do fixture hashes match?
- Are raw results preserved and versioned?
- Are invalid cases reported?

## Reviewer report template
For each task:
- Task ID:
- Reviewer:
- Date:
- Spec valid? (yes/no/needs revision):
- Buggy labels valid? (per variant):
- Benign labels valid? (per variant):
- Oracle independence concerns:
- Leakage/bias concerns:
- Reproducibility issues:
- Overall disposition: accept / revise / reject

## Integrity statement
A review is only claimed when reviewer identity, date, scope, and disposition are recorded. Pilot maintainers must not label tasks "independently validated" without these records.
