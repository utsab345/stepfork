# Live Replay Evaluation Mixes Current and Historical Outcomes

## Finding

Live replay evaluation can combine the current execution's final return value
with historical per-tool results and historical run failure metadata. This is
reproducible locally with deterministic, CPU-only fixtures.

The exact wording or artifact for John's second evaluation finding was not
included in the prompt or found in the research, docs, and tests paths searched.
This report investigates the inconsistency implied by the supplied focus (live
tool results, individual tool outputs, final returns, and historical failure
status); the mapping to John's specific report is therefore provisional.

## Confirmed data flow

### Historical recording

At recording time, `RecordingSession.record_tool_failure` writes a
`ToolResult` with `status=ERROR` and an error payload, then a linked
`ErrorEvent` (`src/stepfork/recorder/session.py:309-329`). On context exit,
`_finalize` writes a failed `RunEnd` and stores `trace.status` and
`trace.failure` (`src/stepfork/recorder/session.py:494-530`). These are
historical facts and should remain unchanged by a later replay.

`extract_recorded_calls` pairs each recorded tool call with its historical
`ToolResult` and exposes that old output/status as a `RecordedCall`
(`src/stepfork/replay/plan.py:47-83`, `153-206`).

### Live replay

`ReplaySession._dispatch` creates an `ExecutedCall` before the dependency body
runs. For an executed call it stores `status=None` and identifiers/digests,
not the current returned value (`src/stepfork/replay/session.py:66-83`,
`465-505`). The `ExecutedCall` model has no field for a live output or live
error payload.

For static `@trace_tool` calls, `_ToolRun.record_success` and
`record_failure` only write data when a recording session and `ToolCall` are
present; during replay those are absent, so the actual tool result is not sent
back to `ReplaySession` (`src/stepfork/recorder/tooling.py:179-189`). Dynamic
tool calls have the same gap: `set_result` retains a local serialized value,
but `record_success` returns without forwarding it when there is no recording
session (`src/stepfork/recorder/dynamic.py:103-119`). The LLM boundary also
returns a live call's value directly without recording it in the replay
session (`src/stepfork/recorder/llm.py:35-45`).

### Evaluation observation and scoring

`_run_replayed` does capture the entrypoint's current final return value and
passes it to `observation_from_replay` (`src/stepfork/evaluation/api.py:95-145`).
That makes final-output expectations use the current return value
(`src/stepfork/evaluation/checks.py:190-215`).

The observation builder takes call identities from `replay.executed_calls`,
but joins each call back to the original recorded call by event ID. It sets
`ObservedCall.output`, `error_type`, and `error_message` from that historical
call and defaults the executed call's missing status to `OK`
(`src/stepfork/evaluation/observation.py:135-151`, `204-228`). Consequently,
trajectory output checks score historical tool outputs, not the values the
live tool just returned (`src/stepfork/evaluation/checks.py:411-450`).

For run status, `observation_from_replay` begins with `replay.trace.status`
(the source trace's historical status), changing it to `FAILED` only if a
current `execution_error` exists. `_failure` returns `trace.failure` before
considering the supplied status (`src/stepfork/evaluation/observation.py:148-151`,
`238-249`). A successful live replay of a historically failed trace is thus
still reported as failed with the old failure. Conversely, an actual live
tool exception is visible as a run-level `execution_error`, while the
individual `ObservedCall` can still show status `OK` and the old successful
output. `ErrorEvaluator` consumes the observation status/failure/error
(`src/stepfork/evaluation/checks.py:485-535`).

There is a further false-pass case: `ErrorEvaluator` is added only when the
spec contains an `errors` section (`src/stepfork/evaluation/checks.py:765-781`).
`EvaluationSuite` always checks replay divergence, but not
`observation.execution_error` (`src/stepfork/evaluation/checks.py:793-817`),
and report success is derived from failed/error check counts
(`src/stepfork/evaluation/checks.py:825-839`). A spec with only a
trajectory-output expectation can therefore pass on the historical tool
output even though the current live tool raised.

## Minimal reproduction

The following reproduces a historically failing tool that succeeds in live
replay. It was run from the repository root with `uv run python -`; the
evaluation portion uses the same `observation_from_replay` and
`evaluate_observation` path as `evaluate_replay`.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from stepfork import record, trace_tool
from stepfork.evaluation import (
    EvaluationSpec,
    evaluate_observation,
    observation_from_replay,
)
from stepfork.replay import ReplaySession
from stepfork.trace import Trace, to_json_value

attempts = {"count": 0}


@trace_tool(name="lookup")
def lookup():
    attempts["count"] += 1
    if attempts["count"] == 1:
        raise RuntimeError("historical outage")
    return {"value": "live"}


with TemporaryDirectory() as temp_dir:
    bundle = Path(temp_dir) / "run.sftrace"
    try:
        with record("repro", output=bundle) as recording:
            recording.set_output(lookup())
    except RuntimeError:
        pass

    replay = ReplaySession.from_trace(bundle, mode="live", allow_live_tools={"lookup"})
    with replay:
        current_output = lookup()
        replay.verify_complete()
        observation = observation_from_replay(
            replay, output=to_json_value(current_output)
        )

    spec = EvaluationSpec.model_validate(
        {
            "name": "live-output-check",
            "output": {"equals": {"value": "live"}},
            "trajectory": {"outputs": [{"name": "lookup", "value": {"value": "live"}}]},
            "errors": {"should_fail": False},
        }
    )
    report = evaluate_observation(observation, spec)
    print(observation.status.value, observation.failure)
    print(observation.calls[0].status.value, observation.calls[0].output)
    print([(check.name, check.status.value) for check in report.checks])
```

Observed result:

```text
failed FailureInfo(type='RuntimeError', message='historical outage', step=4)
ok {'error_type': 'RuntimeError', 'message': 'historical outage'}
[('output.equals', 'passed'), ('trajectory.output.lookup', 'failed'), ('errors.should_fail', 'failed')]
```

A second CPU-only run recorded a successful historical tool call, then raised
`RuntimeError("current outage")` from the live call. The observation reported
`execution_error=current outage` and overall status `failed`, but the
individual tool status remained `ok`, its output remained
`{'value': 'historical'}`, and the corresponding historical-output trajectory
check passed. Repeating this case through the public `evaluate_replay` API
with a spec containing only that trajectory-output expectation produced
`report.passed == True`; the report summary still contained
`execution_error="current outage"`.

The public-API outcome can be checked with:

```python
report = evaluate_replay(
    successful_history,
    "live_agent:run_old_success",
    trajectory_only_spec,  # expects lookup_old_success -> {"value": "historical"}
    mode="live",
    allow_live_tools={"lookup_old_success"},
    import_root=temp_module_root,
)
assert report.passed is True
assert report.observation.execution_error == "current outage"
assert report.checks[0].status.value == "passed"
```

Here `live_agent:run_old_success` returns `{"value": "historical"}` while
recording, then raises `RuntimeError("current outage")` on its live invocation.

These are observed local results, not a claim about John's separate run.

## Root cause

The replay session records that a call was executed before execution, but no
completion protocol carries the actual result or exception back into that
record. Tool wrappers' completion handlers are recording-only. Evaluation
then tries to fill the gap by joining the executed call to its historical
`RecordedCall`, unintentionally treating source-trace data as current
execution data. The same mixing occurs for run status/failure: a successful
live execution does not produce a current completed status to replace the
historical failed status.

The final return value is captured independently in `_run_replayed`, which is
why final-output checks can pass while trajectory and error checks evaluate
the old run.

## Affected paths and coverage gap

- `evaluate_replay` → `_run_replayed` → `observation_from_replay`.
- `ReplaySession._dispatch` and `ExecutedCall`.
- Static `@trace_tool`, dynamic `trace_tool_call`, and live LLM boundaries,
  where applicable.
- `TrajectoryEvaluator._output_check`, `ErrorEvaluator`, and report summary.
- Historical storage in `RecordingSession` is functioning as designed; it
  should not be rewritten to represent a later replay.
- `EvaluationSuite` does not automatically fail a report merely because the
  current replay has `execution_error`; this can make stale-output checks a
  false pass when the spec omits an `errors` section.

The evaluation tests cover recorded bundles and default frozen replay, but
there is no live-mode evaluation case in
`tests/unit/test_evaluation.py` or
`tests/integration/test_evaluation_replay.py`.

## Fix design

Keep the source `Trace` and its historical events immutable. Add a distinct
per-execution outcome path for executed dependencies:
after each live boundary returns or raises, capture its serialized/redacted
output or error and current status in replay-owned state. Have observations
prefer that current outcome for `action="executed"` and continue using
`RecordedCall` values only for `action="substituted"`. Do not default an
executed call with unknown status to `OK`.

For replay evaluation, derive current run status/failure from the actual
entrypoint outcome. Preserve historical status/failure as separate provenance
if reports need to show the source trace's outcome; do not mutate the source
trace or silently discard its history. Ensure a current `execution_error`
produces a failed/error report even when the spec has no `errors` section.
Serialization failures and thrown tool errors should remain explicit
evaluation errors/statuses, using the existing redaction and error-reporting
conventions.

The implemented completion path covers sync/async static tools, dynamic
tools, and LLM boundary wrappers. Frozen mode continues to expose historical
outcomes. Partial observations after live divergence retain the existing
behavior and were not separately changed by this correction.

## Implemented regression coverage

1. **Historical tool failure, live success:** record a failing `lookup`; make
   the same matched call succeed in live mode. Assert the live call's output
   and `OK` status are observed, the current final output is evaluated, and
   `errors.should_fail=false` passes. Assert the source trace still reports its
   original failure when loaded independently.
2. **Historical success, live tool failure:** record a successful output;
   raise during live execution. Assert the call is observed as failed with the
   current error, not `OK` with its recorded output; assert the report fails
   even when the spec has no `errors` section, and a trajectory output
   expectation for the old value cannot pass.
3. **Different live output:** record one JSON value and return a different
   value in live replay. Assert the per-call trajectory check consumes the
   live value, while frozen replay still consumes the recorded value.
4. **Final-return consistency:** in the preceding cases, assert current
   `output.equals` and per-call output checks reflect the same execution, while
   historical status/failure is available only as explicitly historical
   provenance.
5. **Dynamic tool parity:** exercise `trace_tool_call` with `set_result` in
   live mode and assert its actual output/status reaches the observation.
6. **Missing outcome:** ensure an executed call that has no completion record
   is an explicit execution error rather than defaulting to `OK`.
7. **LLM boundary parity:** verify sync and async live LLM results are captured
   in replay-owned execution outcomes.

## Confirmed findings versus remaining hypotheses

**Confirmed locally:** both directions of historical/current output mixing
reproduce; successful live replay of a historically failed trace retains the
old failure; live call outcomes are absent from `ExecutedCall`; existing
evaluation tests did not cover live mode.

**Not established:** whether the reproduced mismatch is identical to John's
second finding, because its detailed report was not available; the desired
finding's expected report schema. The correction below captures both current
and source-trace status/failure in the evaluation summary; this local design
choice does not confirm John's expectation.

## Implemented correction

The replay session now stores a sanitized current output or error on each
executed dependency call. Static synchronous/asynchronous tools, dynamic
`trace_tool_call` tools, and synchronous/asynchronous LLM boundaries complete
those outcomes. Substituted calls continue to use their historical
`RecordedCall` values, so frozen replay behavior is unchanged.

Observation construction now uses current outcomes for executed calls and
historical outcomes only for substituted calls. An executed call without a
completion outcome is marked `MissingExecutionOutcome`, never implicitly
successful. Live and hybrid run status/failure are derived from the current
execution; the source trace remains unchanged and its status/failure are
available separately in the report's `source_status` and `source_failure`
fields. A live or hybrid execution error adds a failing `replay.execution`
check even when an evaluation specification has no `errors` section. A
successful live execution adds no extra score-bearing check.

The CLI replay summary now includes sanitized current outcome fields for
executed calls. No trace format, package version, or public entrypoint
signature changed.

## Local implementation and validation record

Changed files:

- `src/stepfork/replay/session.py`
- `src/stepfork/recorder/tooling.py`
- `src/stepfork/recorder/dynamic.py`
- `src/stepfork/recorder/llm.py`
- `src/stepfork/evaluation/observation.py`
- `src/stepfork/evaluation/models.py`
- `src/stepfork/evaluation/checks.py`
- `src/stepfork/cli/replay.py`
- `tests/integration/test_live_evaluation.py`
- `research/bug-investigations/live-evaluation-mixed-observations.md`

Final local validation:

| Command | Result |
|---|---|
| `uv run pytest -q tests/integration/test_live_evaluation.py tests/integration/test_evaluation_replay.py tests/unit/test_evaluation.py tests/unit/test_hybrid_replay.py tests/unit/test_assertions.py tests/unit/test_cli_replay.py` | Passed, 53 tests |
| `uv run pytest -q` | Passed, 891 tests |
| `uv run ruff check . && uv run ruff format --check .` | Passed |
| `uv run mypy src/stepfork` | Passed, 84 source files |
| `uv run mkdocs build --strict` | Passed |
| `git diff --check` | Passed |

During test development, an initial test version attempted to read per-call
records from the summarized public evaluation report. The tests were corrected
to assert trajectory-check details and replay execution outcomes through the
replay API; the final focused and full suites above pass.

These are local results only. John's independent verification has not been
performed or claimed. No commit or push was made.
