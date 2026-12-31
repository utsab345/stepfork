"""Runtime helper executed by Stepfork-generated pytest regression tests.

This module is deliberately small, fixed, and reviewed. Generated tests only
assemble literals and call :func:`run_regression_case`; no generated code is
ever derived from trace payloads.
"""

from __future__ import annotations

import asyncio
import inspect
from pathlib import Path
from typing import TYPE_CHECKING, Any

from stepfork.assertions import assert_trajectory
from stepfork.diff.compare import first_difference
from stepfork.export.entrypoint import EntrypointError, resolve_entrypoint
from stepfork.replay import (
    ReplayError,
    ReplayMismatchError,
    ReplayPolicyError,
    ReplaySession,
)
from stepfork.trace import (
    JsonValue,
    Trace,
    TraceSerializationError,
    TraceStorageError,
    canonical_json_bytes,
    to_json_value,
)

# Verification is imported lazily inside run_regression_case to avoid a circular
# import (stepfork.evaluation -> stepfork.export.runtime -> stepfork.verification).
if TYPE_CHECKING:
    from stepfork.verification import ArtifactSpec

PREVIEW_LIMIT = 300


def run_regression_case(
    *,
    trace_path: Path,
    import_root: Path | None,
    entrypoint: str,
    expectation: JsonValue | None = None,
    has_expectation: bool = True,
    trajectory_expectation: JsonValue | None = None,
    mode: str = "frozen",
    live_llms: set[str] | frozenset[str] | None = None,
    allow_live_tools: set[str] | frozenset[str] | None = None,
    artifact_specs: tuple[ArtifactSpec, ...]
    | list[ArtifactSpec]
    | list[dict[str, Any]]
    | None = None,
    expected_artifacts: dict[str, object] | None = None,
    artifact_workspace: str | Path | None = None,
    materialized: bool | None = None,
    clean_workspace: bool = False,
) -> JsonValue:
    """Replay a trusted entrypoint and assert the expected behavior.

    Fails with an actionable ``AssertionError`` when the trace is missing, the
    entrypoint cannot load, replay diverges from the recorded dependency
    sequence, or the returned value differs from ``expectation``.

    When ``artifact_specs`` is provided, the declared artifacts are verified
    independently after replay by inspecting the filesystem. Materialization is
    never inferred from replay mode or from a substituted tool call: the caller
    supplies it explicitly through ``materialized`` (defaults to ``True`` for a
    materializing/live execution, ``False`` for replay-only). A missing required
    artifact in a materializing execution raises ``AssertionError``; a
    replay-only run reports the artifact as not evaluated rather than failing.
    """
    bundle = Path(trace_path)
    if not bundle.exists():
        raise AssertionError(f"stepfork: trace bundle not found: {bundle}")
    try:
        recorded = Trace.load(bundle)
    except TraceStorageError as exc:
        raise AssertionError(f"stepfork: trace bundle unreadable: {exc}") from exc

    try:
        entry = resolve_entrypoint(entrypoint, import_root=import_root)
    except EntrypointError as exc:
        raise AssertionError(f"stepfork: entrypoint failed: {exc}") from exc

    with ReplaySession.from_trace(
        recorded,
        mode=mode,
        live_llms=live_llms,
        allow_live_tools=allow_live_tools,
    ) as replay:
        try:
            if inspect.iscoroutinefunction(entry):
                actual = asyncio.run(entry())
            else:
                actual = entry()
                if inspect.isawaitable(actual):
                    raise AssertionError(
                        "stepfork: entrypoint returned an awaitable from a "
                        "synchronous function; use an async entrypoint"
                    )
        except ReplayMismatchError as exc:
            raise AssertionError(f"stepfork replay divergence: {exc}") from exc
        except ReplayPolicyError as exc:
            raise AssertionError(f"stepfork replay policy violation: {exc}") from exc
        try:
            replay.verify_complete()
        except ReplayError as exc:
            raise AssertionError(f"stepfork replay divergence: {exc}") from exc
        if replay.divergence is not None:
            raise AssertionError(f"stepfork replay divergence: {replay.divergence}")
        if trajectory_expectation is not None:
            assert_trajectory(replay, trajectory_expectation)

    # Independent artifact verification: inspect actual files on disk. Never
    # inferred from replay mode or from ExecutedCall.action.
    normalized_specs = None
    if artifact_specs is not None:
        from stepfork.verification import (
            ArtifactSpec as _ArtifactSpec,
        )
        from stepfork.verification import (
            ExecutionContext as _ExecutionContext,
        )
        from stepfork.verification import (
            verify_artifacts as _verify_artifacts,
        )

        def _normalize(item: object) -> _ArtifactSpec:
            if isinstance(item, _ArtifactSpec):
                return item
            if isinstance(item, dict):
                return _ArtifactSpec(
                    name=item.get("name", ""),
                    path=item.get("path", ""),
                    kind=item.get("kind", "apkg"),
                    required=bool(item.get("required", True)),
                )
            raise TypeError(
                f"artifact spec must be ArtifactSpec or dict, got {type(item)}"
            )

        normalized_specs = tuple(_normalize(s) for s in artifact_specs)

    if normalized_specs is not None:
        if materialized is None:
            materialized = mode != "frozen"
        report = _verify_artifacts(
            normalized_specs,
            expected_by_name=expected_artifacts or {},
            context=_ExecutionContext(mode=mode, materialized=bool(materialized)),
            workspace=artifact_workspace,
            clean_workspace=clean_workspace,
        )
        if report.overall == "FAILED":
            detail = "; ".join(
                f"{r.name}: {r.detail}"
                for r in report.artifacts
                if r.verdict == "FAILED"
            )
            raise AssertionError(f"stepfork: artifact verification failed: {detail}")
        if report.overall == "ERROR":
            detail = "; ".join(
                f"{r.name}: {r.detail}"
                for r in report.artifacts
                if r.verdict == "ERROR"
            )
            raise AssertionError(f"stepfork: artifact verification error: {detail}")
        if report.overall == "NOT_EVALUATED":
            # Required artifact verification could not be performed (e.g.
            # replay-only). Treat as inconclusive -> fail the test rather than
            # silently passing. Optional-only NOT_EVALUATED does not fail.
            required_not_evaluated = [
                r.name
                for r in report.artifacts
                if r.verdict == "NOT_EVALUATED"
                and any(s.name == r.name and s.required for s in normalized_specs)
            ]
            if required_not_evaluated:
                detail = "; ".join(
                    f"{r.name}: {r.detail}"
                    for r in report.artifacts
                    if r.verdict == "NOT_EVALUATED"
                )
                raise AssertionError(
                    f"stepfork: artifact verification inconclusive: {detail}"
                )

    try:
        actual_json = to_json_value(actual)
    except TraceSerializationError as exc:
        raise AssertionError(
            f"stepfork: entrypoint returned a non-serializable value: {exc}"
        ) from exc

    if has_expectation:
        difference = first_difference(expectation, actual_json)
        if difference is not None:
            path, expected_value, actual_value = difference
            raise AssertionError(
                f"behavior mismatch at '{path}': "
                f"expected {_preview(expected_value)}, "
                f"got {_preview(actual_value)}"
            )

    return actual_json


def _preview(value: JsonValue | None) -> str:
    if value is None:
        return "None"
    try:
        text = canonical_json_bytes(value).decode("utf-8", errors="replace")
    except TypeError:
        return "<unserializable>"
    if len(text) > PREVIEW_LIMIT:
        return f"{text[: PREVIEW_LIMIT - 1]}…"
    return text
