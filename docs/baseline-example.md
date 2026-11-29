# Baseline comparison example

This standalone example saves a reviewed trace as a baseline, compares a matching
candidate, then records a buggy candidate and detects the regression. It uses
the offline `examples/quickstart` agent and adds no dependencies.

Run it from a checkout of this repository. The shell commands use a
POSIX-compatible shell. On Windows, use WSL, Git Bash, or PowerShell equivalents
for `rm -rf` and heredoc redirection:

```bash
git clone https://github.com/utsab345/stepfork.git
cd stepfork
uv sync
```

## 1. Save a reviewed baseline

`stepfork baseline save` never replaces an existing name. Remove the example
store first so this walkthrough is repeatable:

```bash
rm -rf .stepfork/example-baselines

uv run stepfork baseline save quickstart-order \
  examples/quickstart/baseline.sftrace \
  --directory .stepfork/example-baselines

uv run stepfork baseline list --directory .stepfork/example-baselines
```

The reviewed trace is copied under `.stepfork/example-baselines/`. It stays a
normal `.sftrace` bundle.

## 2. Compare a matching candidate

`record_candidate.py` records the corrected deterministic agent:

```bash
uv run python -m examples.quickstart.record_candidate --output baseline-candidate.sftrace

uv run stepfork baseline compare quickstart-order baseline-candidate.sftrace \
  --directory .stepfork/example-baselines

echo "match exit code: $?"
```

Expected result: `Result: BASELINE MATCH` and exit code `0`.

## 3. Compare a regressed candidate

Create a small recording script for the buggy entrypoint. This is a local file
created by the example; it is not a new project dependency:

```bash
cat > record_regression_candidate.py <<'PY'
from examples.quickstart import run_agent
from stepfork import record

with record("order-agent", output="regression-candidate.sftrace") as session:
    result = run_agent()
    session.set_output(result)

print(result)
PY

uv run python record_regression_candidate.py

uv run stepfork baseline compare quickstart-order regression-candidate.sftrace \
  --directory .stepfork/example-baselines

echo "regression exit code: $?"
```

Expected result: `Result: REGRESSION`, `Behavior steps changed: 1 (allowed: 0)`,
and exit code `1`.

## Exit status

`stepfork baseline compare` uses these exit codes:

- `0`: changes are within `--max-changes` (default `0`).
- `1`: the behavioral threshold was exceeded.
- `2`: a baseline or candidate is missing, corrupt, incompatible, or unreadable.

Use the default threshold for a CI gate. `--max-changes N` allows up to N
changed, added, removed, or reordered behavior steps; it is a step count, not a
quality score. Comparison reads traces only and does not execute agent or tool
code. Recording a candidate does execute your agent.

## CI

The repository includes two offline workflow examples:

- [Baseline regression workflow](https://github.com/utsab345/stepfork/blob/main/.github/workflows/baseline-regression.yml)
  saves a reviewed baseline and gates a recorded candidate.
- [Agent regression workflow](https://github.com/utsab345/stepfork/blob/main/.github/workflows/agent-regression.yml)
  runs exported frozen pytest replay tests.

See [Behavioral baselines](baselines.md) for naming rules, compatibility, and
security limits.
