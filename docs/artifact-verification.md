# Independent artifact verification

Stepfork's replay and evaluation machinery verifies **instrumented dependency
calls** (tool/LLM boundaries) and the entrypoint's returned value. It does not,
by itself, verify files or other external state produced by an agent. The
`stepfork.verification` module adds an opt-in, independent post-execution
artifact check.

## Core idea

Artifact materialization is determined by **inspecting actual files on disk**,
never by replay mode or by `ExecutedCall.action`. Frozen replay substitutes
instrumented tool bodies, but uninstrumented filesystem writes can still execute
during replay and materialize (or modify) files. Therefore:

- A valid artifact may exist even when the intended instrumented operation was
  substituted.
- A missing artifact is not proof that the operation failed to run.
- Materialization is an **explicit caller-supplied context**, not something
  inferred from the trace.

## Public API

```python
from stepfork.verification import (
    ArtifactSpec,
    ExecutionContext,
    ArtifactResult,
    VerificationReport,
    ArtifactComparator,
    Verdict,
    verify_artifacts,
    make_artifact_check,
)
```

### `ArtifactSpec`

```python
ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True)
```

- `name`: logical artifact name (used as key in `expected_by_name`).
- `path`: path relative to the verification workspace.
- `kind`: `"apkg"` (built-in) or a custom kind handled by a custom comparator.
- `required`: whether a missing artifact is a failure (default `True`).

### `ExecutionContext`

```python
ExecutionContext(mode="normal", materialized=True, call_action=None)
```

- `mode`: `"normal"`, `"live"`, or `"replay"`.
- `materialized`: whether artifacts are expected to be materialized in this
  execution. `False` for replay-only execution where instrumented tools are
  substituted.
- `call_action`: advisory only (the replay action for the artifact-producing
  call). Never determinative of the verdict.

### `verify_artifacts`

```python
report = verify_artifacts(
    (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
    expected_by_name={"deck": EXPECTED_PAIRS},
    context=ExecutionContext(mode="normal", materialized=True),
    workspace=Path(tmpdir),
    clean_workspace=True,
)
```

Returns a `VerificationReport` with `overall` and `artifacts`.

### `make_artifact_check`

Bridges artifact verification into the existing evaluation custom-check
mechanism:

```python
check = make_artifact_check(
    (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
    expected_by_name={"deck": EXPECTED_PAIRS},
    context=ExecutionContext(mode="replay", materialized=False),
    workspace=Path(tmpdir),
)
report = evaluate_replay(trace, entrypoint, spec, custom={"artifact.deck": check})
```

## Outcomes

| Verdict | Meaning |
|---|---|
| `PASSED` | Artifact present and matches the independent expectation. |
| `FAILED` | Artifact missing or semantically different from the expectation. |
| `ERROR` | Artifact could not be parsed or inspected (e.g. corrupt file). |
| `NOT_EVALUATED` | Artifact verification could not be performed (e.g. replay-only execution). Not a pass. |

Aggregate (`EvaluationReport.aggregate_status`): `passed`, `failed`, `error`,
`inconclusive`. `passed` is `False` whenever `not_evaluated_count > 0`.
`NOT_EVALUATED` never yields `PASSED`.

## Required vs optional artifacts

- `required=True` (default): missing → `FAILED`; `NOT_EVALUATED` (replay-only)
  → inconclusive → exported pytest test fails.
- `required=False`: absent → `NOT_EVALUATED` (no failure); present but
  mismatched → `FAILED`.

## Semantic comparison (byte-independent)

The built-in `apkg` comparator parses the `.apkg` ZIP (`collection.anki2`
SQLite) and compares canonical `(question, answer)` pairs with
`collections.Counter` semantics. Multiplicity catches duplicate cards; order,
timestamps, and GUIDs are ignored. A per-note card-count check catches the
"both cards linked to one note" relinking fault.

## Workspace isolation and clean_workspace

- `workspace` constrains artifact paths. Absolute paths, `..` traversal, and
  symlinks resolving outside the workspace are rejected (`ValueError`).
- `clean_workspace=True` removes declared artifact paths before inspection so a
  stale or pre-existing artifact cannot silently satisfy a fresh expectation.

## Materialization context

`materialized` is **caller-supplied** and is **never inferred** from replay mode
or `ExecutedCall.action`. Replay mode alone cannot establish materialization.
Set `materialized=True` only for executions where artifacts are expected to be
produced; `materialized=False` for replay-only verification.

## Exported pytest support

Exported pytest tests can include optional artifact verification:

```python
run_regression_case(
    trace_path=TRACE_PATH,
    import_root=IMPORT_ROOT,
    entrypoint=ENTRYPOINT,
    mode=MODE,
    artifact_specs=ARTIFACT_SPECS,          # list of dicts or ArtifactSpec
    expected_artifacts=EXPECTED_ARTIFACTS,   # trusted fixture, not from trace
    artifact_workspace=ARTIFACT_WORKSPACE,   # constrain paths (None = cwd)
    materialized=MATERIALIZED,              # explicit; never inferred from mode
    clean_workspace=CLEAN_WORKSPACE,         # remove stale artifacts first
)
```

## Current limitations

1. No tool→artifact mapping in Stepfork; artifact paths must be declared
   explicitly via `ArtifactSpec`.
2. Only `apkg` comparator built-in; other kinds need a custom
   `ArtifactComparator`.
3. Idempotent overwrite duplicates are undetectable by content comparison alone.
4. `materialized` must be supplied explicitly.
5. CLI `--artifact-spec`/`--expected-fixture` options not yet wired.

## Example

See `examples/anki_artifact_verification/verify_anki.py` for a minimal
reproducible Anki export verification example covering valid archives, missing
archives, swapped answers, duplicate cards, and replay-only execution.