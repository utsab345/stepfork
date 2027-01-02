# Independent replication reviewer form

Submit one copy per case under `reviewer_submissions/<case>/<reviewer_id>/reviewer_form.md`. Complete the pre-execution sections before reviewing author outcomes. Use only the listed decisions in the final field.

## Reviewer and case

- Reviewer identifier or pseudonym:
- Review date (UTC):
- Case name:
- Prior involvement or conflicts:
- Author-assisted debugging or contact (describe):

## Source and environment

- Source repository URL:
- Buggy full commit SHA:
- Fixed full commit SHA:
- Other relevant source/tag/issue/PR references:
- OS/container and architecture:
- Runtime version:
- Dependency versions / lockfile:
- Environment variables and overrides:
- Source checkout verification command and result:

## Pre-execution interpretation and oracle

Complete before opening author-run outcome reports or raw result directories.

- Reported defect, independently described:
- Relevant source path(s) and contract:
- Oracle criteria and evidence basis:
- Expected observable buggy behavior:
- Expected observable fixed behavior:
- Negative controls / error cases:
- Does the oracle depend on StepFork output? Explain:
- Predicted StepFork capture/replay/regression outcomes:
- Oracle assessment and unresolved assumptions:

## Execution record

- Commands executed (exact, including working directory):
- Bug reproduction result and raw evidence path:
- Fixed revision result and raw evidence path:
- Tool/provider boundary inputs, invocation counts, arguments, side effects, errors:
- StepFork replay completion result:
- Trace fidelity assessment and uninstrumented behavior:
- Behavioral oracle result:
- Regression reintroduction method:
- Regression detection result and reason:
- Repeated-run results and consistency:
- Deviations, failed/incomplete runs, and troubleshooting:

## Evidence and assessment

- Raw evidence references:
- SHA-256 manifest path and verification result:
- Environment manifest path:
- Known limitations:
- Comparison with author-run evidence after preregistration:
- Disagreements and explanation:

## Final decision

Choose exactly one:

- [ ] INDEPENDENTLY REPLICATED
- [ ] PARTIALLY REPLICATED
- [ ] NOT REPLICATED
- [ ] BLOCKED
- [ ] INSUFFICIENT EVIDENCE

- Reviewer explanation:
- Additional reviewer comments:

`INDEPENDENTLY REPLICATED` is not a synonym for VALIDATED. It is subject to the criteria in `decision_policy.md` and subsequent study-level review.
