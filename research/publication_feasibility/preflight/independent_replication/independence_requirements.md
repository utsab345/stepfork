# Independence requirements

An independent replication must be a new inspection and execution by a reviewer who did not author or execute the original experiment.

- The reviewer must disclose prior involvement, collaboration, conflicts, and author-assisted debugging.
- The reviewer must not rely solely on the author's report, oracle, or interpretation. Inspect the upstream issue, exact source revisions, patch, and relevant tests independently.
- Before consulting author outcomes, independently assess the behavioral oracle and record predicted buggy/fixed observations.
- Execute the case in an isolated environment and record exact commands, full source SHAs, dependency versions, environment details, and raw outputs.
- Preserve failed runs and disagreements. Do not silently change the protocol, inputs, oracle, or revision pair to obtain a pass.
- Independent review of documentation, hashes, or raw artifacts alone is not independent execution.
- Reproducing author commands with author-provided outputs, without independently executing the candidate and regression test, does not count.
- Author assistance may be appropriate for debugging setup problems, but disclose the assistance and separate it from reviewer-generated evidence.
- Record every deviation, uninstrumented boundary, and limitation in the reviewer form.
- Do not identify a case as VALIDATED automatically. Independent replication and study-level validation are separate judgments.

For staged disclosure, a coordinator may initially provide only the case README, replication instructions, common protocol, reviewer form, environment inputs, and necessary harness/fixture files. Withhold author result reports, outcome logs, traces, and evidence inventory until the reviewer has saved the pre-execution oracle and predictions. This does not justify hiding source code or information needed to understand the defect.
