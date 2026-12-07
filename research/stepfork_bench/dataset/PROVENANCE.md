# Stepfork-Bench provenance and review status

This registry documents authorship and review status for benchmark tasks. It
does not infer or fabricate external participation.

## Status vocabulary

- `maintainer-authored`: the task package was created by a project maintainer.
- `externally-authored`: the task package was created by a contributor outside
  the maintainer team.
- `independently-reviewed`: a reviewer who did not author or score the task
  approved the contract and adjudication package.
- `pending-independent-review`: no independent review has been recorded.
- `rejected-or-revised`: the task was reviewed and revised or withheld; do not
  present it as accepted evidence.

## Dataset v1

All 15 executable tasks in `manifest.json` are:

| Field | Recorded value |
|---|---|
| Task author | `project_maintainer` |
| Independent reviewer | none recorded |
| Review status | `pending_independent_review` |
| External author | none |
| External review | none |

This status is explicit in every task JSON. The repository must not describe
the dataset as independently validated, externally adopted, or
independently reviewed until role-separated records exist.

## External contributions

External task and review submissions must include:

1. a stable contributor ID or pseudonym selected by the contributor;
2. whether the submitter authored, reviewed, mutated, or scored the package;
3. the frozen task hashes and the reviewer/adjudicator identities or
   pseudonymous IDs;
4. role overlap and conflicts of interest;
5. the accepted, revised, rejected, or pending status.

No external task, author, reviewer, or institution is listed here unless a
signed repository record and the contributor's opt-in attribution exist.
