# Getting Started

Stepfork turns a failed agent run into a reproducible pytest regression test.
This page has two parts: a five-minute offline path you can run in a clean
directory, and links to the extended workflow.

## Five-minute offline path

### 1. Create a clean environment

Requires Python 3.11, 3.12, or 3.13. Run these commands in a POSIX shell:

```bash
mkdir stepfork-quickstart
cd stepfork-quickstart
python -m venv .venv
source .venv/bin/activate
python -m pip install "stepfork==0.3.0" pytest
```

On Windows, activate with `.venv\Scripts\activate` instead.

### 2. Create the sample agent

Save this as `quickstart.py`:

```python
from __future__ import annotations

import sys

from stepfork import record, trace_tool


@trace_tool(name="order_status")
def order_status(order_id: str) -> dict:
    # Stand-in for a real dependency. Offline and deterministic.
    return {"order_id": order_id, "status": "shipped", "carrier": "FedEx"}


def run_agent(order_id: str = "ORD-1001") -> dict:
    status = order_status(order_id)
    should_notify = status["status"] == "delivered"  # bug: shipped orders skipped
    return {
        "order_id": order_id,
        "should_notify": should_notify,
        "carrier": status["carrier"],
    }


def run_agent_fixed(order_id: str = "ORD-1001") -> dict:
    status = order_status(order_id)
    should_notify = status["status"] == "shipped"  # fix: notify on shipment
    return {
        "order_id": order_id,
        "should_notify": should_notify,
        "carrier": status["carrier"],
    }


if __name__ == "__main__":
    fixed = "--fixed" in sys.argv
    output = "fixed.sftrace" if fixed else "failure.sftrace"
    entrypoint = "quickstart:run_agent_fixed" if fixed else "quickstart:run_agent"

    with record("notify-agent", output=output) as session:
        result = run_agent_fixed() if fixed else run_agent()
        session.set_output(result)

    print(f"recorded {output} with {entrypoint}: {result}")
```

### 3. Record, inspect, validate, replay, and diff

Run every command from this directory. The CLI imports `--entrypoint` from the
current working directory, so `quickstart.py` must be here. If the module lives
elsewhere, add its directory to `PYTHONPATH`.

```bash
python quickstart.py
python quickstart.py --fixed

stepfork inspect failure.sftrace --json
stepfork validate failure.sftrace --verify-integrity
stepfork replay failure.sftrace --entrypoint quickstart:run_agent --mode frozen
stepfork diff failure.sftrace fixed.sftrace
```

The buggy output has `should_notify: false`. Frozen replay calls the recorded
`order_status` response instead of executing the tool body. The diff shows the
`should_notify` change and exits `1` because behavior changed; that is expected
here, so run these lines separately instead of joining them with `&&`.

The diff command reports the unchanged tool call and the changed final output:

```text
Stepfork Behavioral Diff

Baseline:  failure.sftrace
Candidate: fixed.sftrace

tool: order_status
  unchanged
run: run
  why: Changed run 'run' fields: output.should_notify.
  output:
    expected: false
    actual:   true
    at:       output.should_notify
  run_status: unchanged
Steps: 2 total (1 changed, 0 added, 0 removed, 0 reordered, 1 unchanged)
Earliest divergence: step 2

Result: BEHAVIOR CHANGED
```

Only the agent's decision changed: the tool returned the same shipped-order
record, but the buggy run did not notify and the corrected run did. See
[Behavioral Diff](diff.md) for what the report compares.

### 4. Export and run red-green regression tests

```bash
printf '{"order_id": "ORD-1001", "should_notify": true, "carrier": "FedEx"}' > expected.json

stepfork export failure.sftrace --pytest \
  --entrypoint quickstart:run_agent \
  --expect-output expected.json \
  --output test_notify_buggy.py --overwrite

stepfork export failure.sftrace --pytest \
  --entrypoint quickstart:run_agent_fixed \
  --expect-output expected.json \
  --output test_notify_fixed.py --overwrite

python -m pytest -q test_notify_buggy.py; echo "buggy exit code: $?"
python -m pytest -q test_notify_fixed.py; echo "fixed exit code: $?"
```

Expect the buggy test to exit `1` with a behavior mismatch and the fixed test to
exit `0`. The first command is expected to fail, so keep the commands separate
instead of joining them with `&&`.

`expected.json` is a separately supplied expectation for the corrected
behavior; it is not inferred from the recorded trace. Review it before export.
The trace is execution evidence, not an independently authored correctness
specification. Exported tests replay instrumented boundaries. Calls outside
instrumented boundaries are ordinary Python and are not intercepted by frozen
replay.

## Extended workflow

Once the five-minute path works:

- Read [Concepts](concepts.md) for the vocabulary.
- Follow [Recording](recording.md), [Replay](replay.md), [Diff](diff.md), and
  [pytest export](pytest-export.md) for the full core loop.
- Try the [standalone baseline example](baseline-example.md), then gate a trace
  in CI with the [baseline workflow](https://github.com/utsab345/stepfork/blob/main/.github/workflows/baseline-regression.yml).
- Run the six offline demos in [Examples](examples.md).
- Capture retrieval and node context with the [RAG evidence walkthrough](rag.md).
- Check [Troubleshooting](troubleshooting.md) if a command behaves unexpectedly.

Stepfork is experimental. Redaction is best-effort, integrity hashes are not
signatures, and replay is not a sandbox.
