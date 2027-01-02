# StepFork independent replication

This directory prepares independent execution of four historical-bug preflights. The existing preflight results are **author-run** evidence; none of the four cases has an independent reviewer or independent replication recorded.

| Case | Author status | Independent status |
|---|---|---|
| OpenAI Agents SDK tool-boundary validation (`sdk`) | CONDITIONAL PASS | PENDING |
| Agno multi-passage retrieval (`agno`) | CONDITIONAL PASS | PENDING |
| crewAI mixed-response dispatch (`crewai`) | CONDITIONAL PASS | PENDING |
| OpenAI Python stream aggregation (`openai_python`) | CONDITIONAL PASS | PENDING |

## Select and execute a case

1. Read `independence_requirements.md` and `replication_protocol.md`.
2. Select one case directory. Before opening its evidence inventory or the original author-run reports, inspect the upstream source and record an independently derived oracle and predicted observations in the case reviewer form.
3. Use the case's `replication_instructions.md` for the exact source revisions, recorded environment and commands, case-specific boundaries, and any disclosed preparation gap. Do not treat a package with an unresolved blocker as turnkey. Follow its staged-disclosure note: do not compare against author outcomes until the pre-execution record is complete.
4. Keep all new outputs separate under `reviewer_submissions/<case>/<reviewer_id>/`. Do not edit the existing case evidence.
5. Submit the completed case form, raw evidence, environment record, and a SHA-256 manifest. The coordinator records status in `tracking.md`; reviewers do not self-upgrade author status.

## What successful replication means

Successful independent replication requires the source revisions to be independently verified, the defect reproduced, the fixed behavior verified, the oracle accepted with justification, and the StepFork regression test to detect the reintroduced defect. Preserve failures and unexpected outputs. See `decision_policy.md` for status rules.

Replay completion, trace fidelity, behavioral correctness, and regression detection are distinct observations. A replay that completes can still contain an incorrect result; a faithful trace does not by itself establish the independent oracle; and a passing trace test is insufficient if the buggy behavior was not reintroduced and detected.

Independent execution is not an endorsement of the report. Reviewing documentation alone, repeating the author's interpretation, or relying on author-produced outputs does not count as independent replication. Disclose prior involvement, conflicts, author-assisted debugging, deviations, and any unperformed steps. Do not mark any case VALIDATED automatically.

## Reporting failures and disagreements

Record exact commands, exit codes, stdout/stderr, environment details, and raw-output paths. Do not clean up or replace failed attempts. Explain disagreement with the original report by citing the source revision, oracle, and artifacts. Use `BLOCKED` when an external or environment issue prevents a defensible run; use `INSUFFICIENT EVIDENCE` when available evidence cannot support a conclusion.
