# Stepfork

Your agent failed. Make the failure a test.

Stepfork is a local-first, open source tool for behavioral regression testing
of AI agents. It records what an agent actually did during a run (instrumented
tool calls, instrumented LLM requests, the final output), then turns the run
into a pytest regression test that encodes the corrected behavior.

## See a regression caught

In the offline LangGraph tutorial, a high-priority ticket should escalate. The
buggy agent returns `queue`, so the separately supplied expected decision
`escalate` fails the test:

```text
E       AssertionError: behavior mismatch at 'decision':
        expected "escalate", got "queue"

FAILED test_triage.py::test_stepfork_regression_triage
1 failed in 0.35s
```

After correcting the decision rule, the same expected behavior passes against
the fixed entrypoint:

```text
1 passed in 0.32s
```

The trace records what ran; it does not decide which behavior is correct. The
expected output is supplied separately. Follow the
[complete LangGraph tutorial](tutorials/langgraph-triage.md) for recording,
frozen replay, export, and the fix.

## The problem

AI agents fail in ways unit tests miss. A flight-search agent books the wrong
flight. A refund agent denies an eligible claim. When you diagnose such a
failure you usually hand-write a fix and hope the regression is covered.

## The Stepfork answer

![Stepfork workflow: failed agent run, record, inspect, validate, frozen replay, behavioral diff, exported pytest regression test, and verified fix](assets/stepfork-workflow.png)

```text
failed agent run
       ↓
record          capture instrumented tools, LLM calls, output, and failure
       ↓
inspect         review events, integrity, and optional evidence
       ↓
validate        verify integrity metadata and event digests
       ↓
frozen replay   rerun without executing recorded dependency bodies
       ↓
diff            compare buggy and corrected behavior
       ↓
pytest          export a regression test and verify the fix
```

- **Record** a buggy run into a portable `.sftrace` bundle, including runs
  that raise.
- **Replay** it with instrumented dependencies frozen: recorded tool and LLM
  calls are answered from the recording, so their real bodies do not run again.
- **Diff** the buggy behavior against a corrected run to see exactly what
  changed.
- **Export** a pytest regression test that fails on the buggy code and passes
  on the fix.

Stepfork tooling does not send trace data to a remote service. Traces, diffing,
replay, and test export run locally. Your own agent code can still make network
calls outside instrumented boundaries.

## Key features

### In v0.3.0

- Typed `.sftrace` v0.1 trace format with canonical JSON persistence.
- Best-effort secret redaction and SHA-256 integrity verification.
- Frozen replay that never executes recorded instrumented dependency bodies.
- Behavioral diffing across equivalent dependency calls.
- Executable pytest export with corrected expectations.
- Named local baselines, a [standalone example](baseline-example.md), and CI
  gates.
- Optional OpenAI Python SDK and LangGraph adapters for non-streaming calls.
- Optional retrieval evidence and per-node context through LangGraph
  `traced_node`, `capture_retrieval`, and `record_assembled_context`; see
  [RAG evidence](rag.md).
- Python 3.11, 3.12, and 3.13 support.

## Get started

Install v0.3.0 with `pip install "stepfork==0.3.0"`. Then run the
[five-minute quickstart](getting-started.md) and the six runnable offline demo
agents in [Examples](examples.md).

For the latest development changes, install from source with
`pip install "git+https://github.com/utsab345/stepfork.git@main"` or follow the
[development guide](development.md).

## Explore

- [Concepts](concepts.md) for the vocabulary.
- [Recording](recording.md), [Replay](replay.md), [Diff](diff.md), and
  [pytest export](pytest-export.md) for the core workflow.
- [Behavioral baselines](baselines.md) and the
  [baseline example](baseline-example.md) for regression gates.
- [RAG evidence](rag.md) for v0.3.0 retrieval and node-context capture from
  issue #31.
- [Trace format](trace-format.md) for what a `.sftrace` bundle contains.
- [Security](security.md) for redaction, integrity checks, and their limits.
- [Troubleshooting](troubleshooting.md) for common errors and fixes.
- [Architecture](architecture.md) and [Development](development.md) for
  contributors.

Stepfork is experimental. See the
[changelog](https://github.com/utsab345/stepfork/blob/main/CHANGELOG.md) and the
[v0.3.0 release notes](releases/v0.3.0.md) for what shipped in the current
release.
