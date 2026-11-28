# Behavioral Diff

The diff compares what two agent runs *did*, not just their final output. It
ignores noisy fields such as timestamps, event IDs, run IDs, and wall-clock
durations, and focuses on dependency order, tool names, LLM models, inputs,
outputs, error types, state changes, and run status.

## Change categories

The diff reports deterministic step categories:

- `unchanged`: aligned step with no meaningful payload difference.
- `changed`: aligned step with argument/output/status/state/run differences.
- `added`: step present only in the candidate trace.
- `removed`: step present only in the baseline trace.
- `reordered`: identical step moved to a different position.

Alignment is deterministic and offline. It uses exact payload matching first,
then conservative similarity matching for modified same-type/same-label steps.
Ambiguous repeated identical calls prefer stable positions to avoid spurious
churn. `DiffResult.first_divergence_index` points to the earliest non-unchanged
step in the aligned report.

## Python API

```python
from stepfork import diff_traces

result = diff_traces("baseline.sftrace", "candidate.sftrace")
if not result.equivalent:
    for step in result.steps:
        for change in step.changes:
            print(step.label, change.path, change.expected, change.actual)
```

`diff_traces(baseline, candidate)` accepts `.sftrace` paths or in-memory
`Trace` objects. It returns a `DiffResult`:

- `equivalent`: `True` when no step was added, removed, changed, or reordered.
- `baseline` / `candidate`: `TraceSummary` identity metadata.
- `steps`: aligned `StepDiff` entries covering tool calls, LLM calls, state
  changes, errors, and the terminal run result.
- `added`, `removed`, `changed`, `reordered`, `unchanged`: step counts.
- `first_divergence_index`: earliest non-unchanged aligned step, or `None`.

Each `StepDiff` carries `index`, `kind`, `step_type`, `label`, optional
`baseline_index`/`candidate_index`, compared `fields`, `changes`, and a concise
deterministic `explanation`.

## CLI

```bash
stepfork diff baseline.sftrace candidate.sftrace
stepfork diff baseline.sftrace candidate.sftrace --json
```

Exit codes:

- `0`: behavior equivalent.
- `1`: meaningful behavioral difference.
- `2`: invalid or unreadable input.

`--json` emits the serialized `DiffResult` to stdout with no Rich markup.
