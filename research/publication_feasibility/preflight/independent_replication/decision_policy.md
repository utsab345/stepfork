# Independent validation decision policy

## Case-level replication statuses

- **INDEPENDENTLY REPLICATED**: a qualified independent reviewer completed the required source verification, reproduced the defect, verified the fix, accepted a defensible oracle, ran the StepFork regression test, reintroduced the target defect and observed target-specific detection, repeated deterministic runs where applicable, and preserved raw evidence plus environment details.
- **PARTIALLY REPLICATED**: meaningful independent execution succeeded for only some required stages, or an important limitation prevents the full criterion. Name completed and missing stages.
- **NOT REPLICATED**: execution completed but the reported defect/fix behavior or target-specific regression detection was not reproduced.
- **BLOCKED**: provenance, access, or environment constraints prevented a defensible execution.
- **INSUFFICIENT EVIDENCE**: available reviewer records are too incomplete or ambiguous to classify the experiment.

## Minimum evidence for INDEPENDENTLY REPLICATED

All of the following are required:

1. Reviewer independently verifies the repository and exact full buggy/fixed SHAs.
2. Reviewer inspects the upstream defect and corresponding fix, including any version/ancestry discrepancy.
3. Bug is reproduced on the selected buggy revision and the corrected behavior is verified on the fixed revision.
4. The oracle is independently assessed as appropriate for the reported behavior and does not rely solely on StepFork.
5. StepFork trace-derived regression testing is run, and reintroducing the target behavior produces a failure attributable to that behavior.
6. Replay completion, trace fidelity, behavioral correctness, and regression detection are reported separately.
7. Reproducible environment details, exact commands, raw outputs, and a verified evidence manifest are provided.
8. Deterministic repetitions and deviations are documented.

Partial results stay partial; author-run results cannot fill missing independent stages.

## Independent review versus study validation

Independent replication is not the same as independent review of the study's evidence or a study-level VALIDATED decision. VALIDATED requires a separate assessment against the project's prespecified criteria after the complete reviewer evidence has been examined. No status is upgraded automatically from a submitted form or a successful replay.
