# SQLite Idempotency and External-State Verification

This is a separately identified exploratory benchmark extension. It is not
part of the historical 15-task, 45-perturbation Stepfork-Bench dataset, and it
does not modify that dataset's results.

## Purpose

The scenario separates what a trace can establish from what an independent
application-state query can establish. A deterministic agent calls
`create_payment` with an operation ID. The local tool commits the first
payment row, then returns a simulated timeout result. The agent retries with
the same operation ID and returns `ok` after the retry response.

The timeout is represented as a deterministic tool result
(`{"status": "timeout"}`), not as a real network timeout or raised transport
exception. This makes the failure point reproducible while preserving the
important ordering: the write is committed before the timeout result reaches
the agent.

## Protocol

Each test creates a fresh `TemporaryDirectory` for its SQLite database and
trace bundle:

1. The test creates a payments table. In the deduplicated case,
   `operation_id` has a unique constraint and retries use
   `ON CONFLICT(operation_id) DO NOTHING`.
2. The agent makes two `create_payment` calls with the same operation ID and
   amount.
3. The tool commits the first write, checks that the committed row is visible
   through a separate SQLite connection, and then returns the timeout result.
4. The agent retries. The deduplicated store ignores the duplicate key; the
   non-deduplicated store inserts a second row.
5. After the agent returns, the test opens a new connection and queries
   `SELECT COUNT(*) FROM payments`. The external-state check does not use the
   agent response or the recorded tool result as evidence of database state.

| Execution | Agent response | Tool calls and trajectory | Independent external state | Complete report |
|---|---|---|---|---|
| Fresh, deduplication enabled | `ok`, passed | Two calls with the same operation ID, passed | One row, passed | Passed |
| Fresh, deduplication disabled | `ok`, passed | Two calls with the same operation ID, passed | Two rows, failed | Failed |
| Frozen replay of the deduplicated trace | `ok`, passed | Recorded retry sequence, passed | Not checked | Incomplete, not passed |

The test demonstrates that the response can be `ok` in both fresh cases even
though only one database state satisfies the one-payment postcondition.

## Frozen replay

The frozen-replay test reuses the trace from a deduplicated fresh execution.
Stepfork supplies the recorded timeout and success results to the agent, and
`ReplaySession.verify_complete()` confirms the recorded calls were consumed.
The test checks the response, retry sequence, and operation ID.

Replay uses a separate, empty SQLite database whose tool body must not execute.
That database represents only the replay test fixture. It is not the original
application database and is not evidence that the original payment side effect
occurred. The report therefore marks external-state verification as
`not_checked`. A report is `passed` only if all four categories were checked
and passed; a missing external-state check is not treated as success.

## Verification categories

The scenario-local report contains four explicit checks:

- **Response verification:** the agent returned `ok`.
- **Tool-call verification:** both calls used `create_payment` with the
  expected operation ID and amount.
- **Trajectory verification:** the expected two-call sequence occurred.
- **External-state verification:** a fresh SQLite query found exactly one
  payment row, or reports `not_checked` when no fresh-state query was run.

The existing general-purpose trace evaluator remains unchanged. It evaluates
captured observations and does not infer that an uninstrumented external
effect happened. This scenario uses a small local report to combine trace
checks with the separate post-execution state assertion.

## Hybrid execution

No hybrid coverage is included. Hybrid execution mixes replayed and live
boundaries. For a stateful write, that can make it unclear which calls touched
the database and which state belongs to the original run. This scenario's
question has a clearer interpretation with two separate protocols: frozen
replay for recorded behavior, and fresh execution against a disposable
database for side effects.

## Reproduce

From the repository root:

```sh
uv run pytest research/benchmarks/sqlite_idempotency/test_scenario.py -q
```

The tests use only Python, SQLite, Stepfork, and pytest. They require no
network, model key, external service, or payment account. Database files and
trace bundles are created under pytest-managed temporary directories.

## Scope and limitations

This deterministic scenario establishes only that:

- frozen replay can reproduce the recorded retry and response without
  executing the SQLite tool body;
- a fresh local execution can leave either one row or a duplicate row,
  depending on the uniqueness mechanism; and
- an independent database query can distinguish those states even when the
  agent returns the same `ok` response.

It does not establish that the written task contract is independently valid,
that a production payment provider behaves like SQLite, or that a transport
timeout has all the semantics of the simulated timeout result. The scenario is
maintainer-authored and has not been independently reviewed. It remains
separate from confirmatory benchmark results.

## Follow-up

Trace sanitization is outside this extension. A later incident-to-CI workflow
should preserve the original trace and provenance, redact sensitive fields
before publication, and run a separate fresh test against a disposable
stateful fixture with an explicit postcondition. CI output should retain the
four verification categories and report missing state evidence as
`not_checked`, not as a passing side-effect check.
