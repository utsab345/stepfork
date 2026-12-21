# Replay

Replay executes a trusted, locally defined entrypoint while dependency calls are
served according to the recording. Trace bundles are treated as data; Stepfork
never executes code embedded in a trace.

## Python API

```python
from stepfork import ReplaySession

with ReplaySession.from_trace("failure.sftrace", mode="frozen") as replay:
    result = run_agent()
    replay.verify_complete()
```

`ReplaySession.from_trace(source, mode="frozen")` accepts either a path to a
bundle or an in-memory `Trace`. The active session is held in a context variable, so
instrumented tools and `llm_request` calls inside `run_agent()` observe it.

Async agents can use `async with ReplaySession.from_trace(...)` and await
`allm_request` or async `@trace_tool` functions. The pytest exporter and replay
CLI accept `async def` entrypoints. Matching still uses one strict call cursor:
calls must reach instrumented boundaries in the same order and with the same
inputs. Task scheduling is not frozen; concurrent calls may diverge if their
order changes. Inner calls in a frozen dependency body are skipped because that
body is not executed during replay.

## Trajectory assertions

```python
from stepfork.assertions import (
    assert_max_steps,
    assert_tool_arguments,
    assert_tool_call_count,
    assert_tool_called,
    assert_tool_not_called,
    assert_tool_order,
    assert_tool_sequence,
)

with ReplaySession.from_trace("failure.sftrace") as replay:
    run_agent()
    replay.verify_complete()

assert_tool_called(replay, "search_flights")
assert_tool_not_called(replay, "charge_card")
assert_tool_call_count(replay, "search_flights", 1)
assert_tool_arguments(replay, "search_flights", {"city": "Paris"}, occurrence=1)
assert_tool_order(replay, "search_flights", "book_flight")
assert_tool_sequence(replay, ["search_flights", "book_flight"], strict=False)
assert_max_steps(replay, 4)
```

Assertions use the calls actually reached during replay. Failed tool calls
count, and a caught replay mismatch still invalidates the assertions. Exact
sequence matching is the default; `strict=False` allows other tools between
the named calls. Step limits count instrumented tool and LLM calls, not local
Python statements. Frozen replay still cannot demonstrate that a prompt change
improves model judgment because recorded LLM responses are substituted.

`verify_complete()` raises `ReplayMismatchError` if recorded dependency calls
were left unmatched, which catches agents that skip a recorded step.

## Matching guarantees

Replay is strict about the recorded dependency sequence. For each intercepted
dependency call, Stepfork checks:

- call order,
- dependency kind (`tool` or `llm`),
- tool name,
- LLM provider and model,
- redacted canonical JSON input, including prompt payloads passed to
  `llm_request`,
- recorded input and output fingerprints when the bundle contains them.

Tool arguments are normalized with Python signature binding before recording
and replay. Defaulted parameters are included in the normalized input, so a
changed tool default is treated as argument drift instead of silently reusing a
stale result.

When a call diverges, diagnostics show the expected and actual call metadata,
redacted input previews, and SHA-256 fingerprints of the redacted canonical
inputs or recorded outputs. LLM model/provider diagnostics also include a model metadata
fingerprint. These fingerprints help compare runs without adding new secret
material to the trace.

Legacy or hand-built traces that do not contain input hashes remain replayable
when their full recorded input still matches the live call. The diagnostic
marks those fingerprints as computed from the loaded trace. If a stored input
or output fingerprint is present but does not match the recorded payload,
replay rejects the bundle and recommends `stepfork validate --verify-integrity`.

## Dependency-aware replay (experimental)

Strict replay remains the default. Frozen replay can opt into dependency-aware
matching:

```python
with ReplaySession.from_trace(
    "failure.sftrace",
    comparison="dependency-aware",
) as replay:
    run_agent()
    replay.verify_complete()
```

```bash
stepfork replay failure.sftrace \
  --entrypoint mypkg.agent:run \
  --comparison dependency-aware
```

The session loads `dependencies.json` from the bundle when present (or accepts
`dependency_metadata=` explicitly). A live call may consume a later recorded
call only when:

1. all declared predecessors of that recorded call are already consumed, and
2. every skipped unconsumed call is proven independent from it.

Declared write/read, write/write, and authorization conflicts block reordering.
Undeclared or unknown effects block it too, raising `ReplayDependencyError`;
the session does not guess. Missing calls still fail `verify_complete()`, and
extra calls still raise `ReplayExhaustedError`.

Dependency-aware comparison requires `mode="frozen"`. It is rejected for `live`
and `hybrid` replay. See [Dependency-aware comparison](dependency-aware.md) for
the sidecar format.

## Modes

| Mode | Behavior |
| --- | --- |
| `frozen` | Return the recorded result; never execute the dependency body. |
| `hybrid` (Python API) | Run explicitly selected LLMs again; keep tools frozen. See [Hybrid replay](hybrid.md). |
| `live` | Match against the recording, then execute LLMs; tools execute only when named in `allow_live_tools`. |
| `forbidden` | Reject any dependency call with `ReplayPolicyError`. |
| `manual` | Reject dependency calls that are not explicitly approved. |
| `derived` | Reserved; not supported in v0.1. |

## Stateful dependencies and idempotency

Frozen replay returns the recorded result and never executes the dependency
body. That is safe for idempotent, read-only, or safely-retryable calls, but it
means a stateful dependency such as a SQLite write is not re-performed during
replay. The persisted database state is therefore not reproduced by replay and
must be asserted independently, through a fresh connection, against the actual
database rather than against the recorded output.

Stepfork's model separates three ideas that are easy to conflate:

* **Idempotent retry.** Retrying the same operation with the same idempotency
  key and an identical payload is safe. The second attempt observes the result
  of the first (for example an existing row) and reports success without
  inserting a duplicate.
* **Duplicate suppression.** A uniqueness constraint on the idempotency key
  (for example `operation_id TEXT PRIMARY KEY`) is what prevents a duplicate
  row when the same key is reused.
* **Idempotency-key payload conflict.** Reusing a key with a *different*
  payload is not a retry; it is an explicit conflict. The original row must
  remain intact and the result must be reported as a conflict, never
  normalized into a success.

Because a transport timeout is caller-visible but the commit decision is not,
the same caller-visible timeout can hide two different persistent states:

* the transaction was rolled back before the timeout, so no row exists and a
  later retry inserts successfully; or
* the transaction was committed before the timeout, so a row exists and a
  later retry is deduplicated.

Stepfork distinguishes correct recovery from a behavioral regression by
preserving the recorded structured result through frozen replay — a recorded
`conflict` is substituted as `conflict` and is never upgraded to `inserted` or
`deduplicated` — and by requiring database-state assertions to use an
independent fresh-connection query. Replay marks external state as unverified
rather than treating a matching recorded output as proof of a side effect.

## Forked traces and stale evidence

When replay loads a forked `.sftrace` bundle with persisted fork provenance, it classifies substituted dependency outputs:

- `recorded`: substituted from a recording with no upstream fork override affecting that output and no provenance trust failure.
- `potentially_stale`: substituted from a recording, but an upstream override changed earlier state; this is not verified evidence for the modified path.
- `freshly_executed`: produced during replay (live tool or hybrid live LLM).
- `unavailable`: fork provenance could not be read or parsed, or its parent bundle digest check failed, so substituted outputs cannot be classified from provenance.

Parent bundle digest verification outcomes are reported separately in provenance
summary as `verified`, `mismatch`, `unavailable`, `legacy`, or
`not_applicable`. A mismatch means the locally available parent bundle digest
differs from the recorded `parent_bundle_digest`; replay marks affected
substituted evidence as `unavailable` with reason
`parent_bundle_digest_mismatch`. A mismatch invalidates trust in the parent
reference, but it does not prove child events are corrupted and is not a
cryptographic authenticity claim. A missing/unavailable parent bundle is not a
mismatch and does not by itself invalidate legacy or otherwise readable
provenance.

If fresh execution is unavailable or disabled, frozen replay may still complete, but potentially stale or unavailable substitutions are reported as unverified. This is an upper-bound classification based on fork provenance, not dependency-aware invalidation.

## Historical evidence

When `evidence.json` is present, replay also reports retrieval and node-context
records from the bundle. Their status is `historical` for retained boundaries,
`historical_overridden` when `fork.json` shows the joined event was overridden,
and `unavailable` when the sidecar is malformed, invalid, or not covered by a
trusted integrity record. The roll-up `evidence_status` is `recorded`,
`overridden`, `unavailable`, or `not_applicable`.

Evidence is a record of what the bundle observed. Frozen replay still returns
recorded dependency outputs without querying a vector store, index, model
provider, or any other current source. A matching historical digest is not proof
that the external source still contains the same document, ranking, or prompt
context. Evidence is never treated as a current-source assertion.

Use `--json` for a machine-readable replay report:

```bash
stepfork replay fork.sftrace --entrypoint mypkg.agent:run --json
```

The JSON report includes replay status/behavior, per-call evidence, digests when
available, fork provenance summary, and `evidence`, `evidence_status`, and
`evidence_error` for the historical sidecar. Human CLI output remains the default
and prints one historical-evidence line without claiming current-source
verification.

In `frozen` and `live`, a call whose name, provider, model, inputs, or
fingerprints do not match the recording raises `ReplayMismatchError` before
the dependency body executes. `manual` and `forbidden` reject calls before
matching because those modes require explicit policy handling.

`mode="live"` is an existing API. It previously executed every matching tool
body. It now denies tools by default. To migrate an intentional live-tool run,
name each authorized tool explicitly:

```python
with ReplaySession.from_trace(
    "failure.sftrace", mode="live", allow_live_tools={"sandbox_search"}
) as replay:
    run_agent()
    replay.verify_complete()
```

The CLI equivalent is `stepfork replay failure.sftrace --entrypoint
my_agent:run --mode live --allow-live-tool sandbox_search`. Repeat the flag for
additional tools. The exporter accepts the same flag and writes the allowlist
into the generated test. Authorization is by tool name and applies to every
matching occurrence of that name. Recorded order and inputs must still match.
An unauthorized call raises `ReplayPolicyError` before its body runs or its
recorded response is consumed. Authorizing a name does not sandbox the tool,
limit its side effects, or make live execution deterministic. Review the named
entrypoint and each tool implementation before running against real services.

## Errors

- `ReplayMismatchError`: the entrypoint diverged from the recording (wrong tool
  name, LLM provider/model, inputs, prompt payload, fingerprint, or a recorded
  result is missing.
- `ReplayExhaustedError`: a recorded call was consumed twice, or
  `verify_complete()` found unmatched calls.
- `ReplayPolicyError`: the mode or per-call policy forbids execution.
- `ReplayDependencyError`: dependency-aware replay cannot safely consume a
  call because a declared dependency is violated or independence is unknown.
- `RecordedDependencyError`: a dependency that failed during recording is
  represented by a dedicated replay exception carrying the recorded error type
  and sanitized message.
- `ReplayError`: base class for all of the above.

## CLI

```bash
stepfork replay failure.sftrace --entrypoint examples.booking_agent:run_agent
stepfork replay failure.sftrace --entrypoint mypkg.agent:main --mode frozen
stepfork replay failure.sftrace --entrypoint mypkg.agent:main \
  --comparison dependency-aware
```

`--entrypoint` is a trusted `MODULE:FUNCTION` resolved against the current
working directory. Only that callable is imported and run.

Exit codes:

- `0`: the run completed, or it reproduced the recorded failure.
- `1`: the run diverged from the recording.
- `2`: invalid mode, unreadable trace, or unresolvable entrypoint.

The report separates entrypoint execution, dependency-call matching, and the
comparison with the recorded run output. A completed entrypoint with all calls
matched can still return a different value; the CLI reports `DIVERGED` and exits
`1` in that case. When the successful trace has no final output, the comparison
is `NOT RECORDED`. A reproduced exception currently matches the recorded
failure **type**, not the full exception message or every side effect.

Frozen replay does not intercept `random.random()`, time, files, environment
variables, network calls outside instrumented boundaries, or arbitrary Python
side effects. Record a final output with `session.set_output(...)` so the CLI
can detect changes to that value. A matching final output is evidence about
the recorded return value after secret redaction; it does not prove that every
side effect or a redacted secret value matched.

CLI diagnostics abbreviate SHA-256 fingerprints for readability. Pass
`--verbose` to see the full fingerprints. The Python replay exceptions retain
full fingerprints for programmatic diagnostics.
