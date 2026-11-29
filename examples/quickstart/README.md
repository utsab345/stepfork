# Quickstart agent

A minimal, fully offline agent that demonstrates the Stepfork workflow. No API
keys, no network, no cloud account, no LLM dependency.

The agent answers a single question: should we notify the customer about an
order?

- The order has already shipped (status `shipped`, carrier `FedEx`).
- `run_agent` has a bug: it only notifies once the order is *delivered*, so a
  shipped order is skipped.
- `run_agent_fixed` is the corrected implementation: it notifies on
  *shipped*.

## Files

- `agent.py`: the agent, its single instrumented dependency
  (`order_status`), and both implementations.
- `demo.py`: a self-checking demonstration of the failure-to-test workflow.
- `record_candidate.py`: records the corrected deterministic agent for the
  baseline CI example.
- `baseline.sftrace`: reviewed known-good trace used by the baseline workflow.
- `expected.json`: corrected expected output used by
  `stepfork export --expect-output`.

## Five-minute path

From the repository root:

```bash
uv sync
uv run python examples/quickstart/demo.py
uv run stepfork inspect examples/quickstart/.artifacts/quickstart_failure.sftrace --json
```

The demo performs the workflow with real subprocesses and real exit codes:

1. Records the buggy run to `examples/quickstart/.artifacts/quickstart_failure.sftrace`.
2. Records the corrected run to `examples/quickstart/.artifacts/quickstart_fixed.sftrace`.
3. Validates both bundles and verifies integrity.
4. Replays the buggy agent with frozen dependencies and verifies the tool body
   did not run.
5. Diffs buggy and corrected behavior.
6. Exports pytest regression tests that expect `should_notify: true`.
7. Runs the test against the buggy code, which fails, and the corrected code,
   which passes.

The final `stepfork inspect` command shows the recorded events for the buggy
run. pytest is not a runtime dependency of the Stepfork package itself, but
`uv sync` installs it for this repository.

For the same workflow from a clean directory with only `stepfork` and `pytest`
installed, follow the [five-minute quickstart](../../docs/getting-started.md).

## Extended workflow

- Record a fresh candidate for baseline comparison with
  [`record_candidate.py`](record_candidate.py), then follow the
  [standalone baseline example](../../docs/baseline-example.md).
- Read about [behavioral baselines](../../docs/baselines.md) and the
  [GitHub Actions baseline gate](https://github.com/utsab345/stepfork/blob/main/.github/workflows/baseline-regression.yml).
- Explore the other offline demos in the [examples guide](../../docs/examples.md).

## Key concepts shown

- `stepfork.record` wraps an agent call and saves a `.sftrace` bundle.
- `@trace_tool` marks an external dependency as recordable and replayable.
- `ReplaySession` reruns the agent with recorded responses, executing no
  dependency bodies.
- `stepfork diff <buggy> <fixed>` reports which behaviors changed.
- `stepfork export --pytest --expect-output <expected.json>` turns a recorded
  failure into a regression test for the corrected behavior.
