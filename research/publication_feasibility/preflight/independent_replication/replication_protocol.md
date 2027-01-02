# Common replication protocol

Apply this protocol to one case at a time. Preserve original author-run evidence and write all reviewer outputs to `reviewer_submissions/<case>/<reviewer_id>/`.

## Before execution: preregister the assessment

1. **Verify source repository and revisions.** Record the repository URL, full buggy and fixed commit SHAs, clean checkout state, tags/version metadata, and the exact code paths used. Do not substitute a release or commit.
2. **Inspect upstream context.** Read the issue and fix/PR, inspect the relevant source and tests, and record any version or ancestry discrepancy.
3. **Independently interpret the defect.** Describe the faulty behavior in your own words and identify what should be observable at the tested boundary.
4. **Assess the oracle.** State its evidence basis, inputs, positive criteria, negative cases, error behavior, and whether it is independent of StepFork. Record predicted buggy/fixed outcomes before consulting the author-run outcomes or raw results.
5. **Reconstruct the isolated environment.** Record OS/container identity, runtime, exact dependency versions, lockfile hashes, environment variables, and any dependency overrides. Use isolated source checkouts and do not install candidate code into the StepFork working environment.

## During execution: preserve observations

6. **Reproduce the bug** on the exact buggy revision and record the actual output, exceptions, tool/provider boundary inputs, side effects, and exit status.
7. **Verify the fix** on the exact fixed revision with the same oracle and comparable inputs.
8. **Run the StepFork evaluation** using the case instructions. Preserve capture files, traces, replay logs, expected/actual comparisons, and test output.
9. **Reintroduce the defect** using the exact buggy revision or documented patch procedure; verify that the trace-derived regression test detects the behavioral regression. Do not treat replay completion alone as detection.
10. **Repeat deterministic runs** at least three times when the case instructions identify deterministic execution. Record run-to-run variation and explain any omitted repetition.
11. **Preserve all raw evidence.** Save exact commands and unedited stdout/stderr, environment records, source SHA verification, and SHA-256 manifest in the reviewer submission directory. Do not overwrite or regenerate author evidence.

## After execution: assess, compare, report

12. Only after the preregistered oracle and predictions are saved, compare them with the author reports and expected-outcome sections. Explain every discrepancy; do not silently adjust the oracle.
13. Complete the case reviewer form and report deviations, uninstrumented calls, limitations, and conflicts. Keep unsuccessful attempts.
14. Distinguish all four observations in the report:

| Observation | What to record |
|---|---|
| Replay completion | Whether replay/test process completed and its exit status |
| Trace fidelity | Whether captured events match the source behavior and what was not instrumented |
| Behavioral correctness | Whether the independent oracle accepts the actual output/side effects |
| Regression detection | Whether reintroducing the defect causes the trace-derived test to fail for the intended behavioral reason |

Do not infer one observation from another. A successful replay can preserve incorrect output; correct behavior on the fixed revision does not prove that the regression test is sensitive; and a regression-test failure unrelated to the target behavior is not detection.

## Execution safety and scope

Use temporary/disposable checkouts and case-specific pinned environments. Do not run live provider calls or external tools unless the case instructions explicitly require them; these four preflights are local/mock-oriented. Do not modify StepFork production code/tests, original experiment evidence, or upstream revisions. No Habitat experiments are part of these cases.
