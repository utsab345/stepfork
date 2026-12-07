"""High-level evaluation API."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from stepfork.evaluation.checks import (
    CustomCheck,
    EvaluationSuite,
    build_evaluators,
)
from stepfork.evaluation.models import EvaluationError, EvaluationReport, EvaluationSpec
from stepfork.evaluation.observation import (
    Observation,
    observation_from_replay,
    observation_from_trace,
)
from stepfork.export.entrypoint import EntrypointError, resolve_entrypoint
from stepfork.replay import RecordedDependencyError, ReplayError, ReplaySession
from stepfork.trace import Trace, TraceStorageError
from stepfork.trace.jsonable import TraceSerializationError, to_json_value
from stepfork.trace.models import JsonValue


def evaluate_observation(
    observation: Observation,
    spec: EvaluationSpec,
    *,
    custom: Mapping[str, CustomCheck] | None = None,
) -> EvaluationReport:
    """Evaluate an in-memory observation against a specification."""
    suite = EvaluationSuite(
        spec.name,
        build_evaluators(spec, custom),
        require_evidence_integrity=spec.retrieval is not None,
    )
    return suite.evaluate(observation)


def evaluate_bundle(
    path: str | Path,
    spec: EvaluationSpec,
    *,
    custom: Mapping[str, CustomCheck] | None = None,
) -> EvaluationReport:
    """Evaluate a recorded ``.sftrace`` bundle without executing agent code."""
    try:
        trace = Trace.load(path)
    except TraceStorageError as exc:
        raise EvaluationError(f"unable to read trace bundle: {exc}") from exc
    observation = observation_from_trace(trace, bundle_path=path)
    return evaluate_observation(observation, spec, custom=custom)


def evaluate_replay(
    path: str | Path,
    entrypoint: str,
    spec: EvaluationSpec,
    *,
    mode: str = "frozen",
    allow_live_tools: set[str] | None = None,
    custom: Mapping[str, CustomCheck] | None = None,
    import_root: Path | None = None,
) -> EvaluationReport:
    """Execute a trusted entrypoint under replay, then evaluate the result."""
    try:
        trace = Trace.load(path)
    except TraceStorageError as exc:
        raise EvaluationError(f"unable to read trace bundle: {exc}") from exc
    try:
        entry = resolve_entrypoint(
            entrypoint,
            import_root=import_root if import_root is not None else Path.cwd(),
        )
    except EntrypointError as exc:
        raise EvaluationError(str(exc)) from exc

    try:
        session = ReplaySession.from_trace(
            path,
            mode=mode,
            allow_live_tools=allow_live_tools,
        )
    except (ReplayError, ValueError) as exc:
        raise EvaluationError(f"unable to start replay: {exc}") from exc

    observation = _run_replayed(trace, session, entry)
    return evaluate_observation(observation, spec, custom=custom)


def _run_replayed(
    trace: Trace,
    session: ReplaySession,
    entry: Any,
) -> Observation:
    """Run an entrypoint inside ``session`` and normalize its outcome."""
    output: Any = None
    execution_error: str | None = None
    execution_error_type: str | None = None
    divergence: str | None = None

    with session as replay:
        try:
            if inspect.iscoroutinefunction(entry):
                output = asyncio.run(entry())
            else:
                output = entry()
                if inspect.isawaitable(output):
                    raise TypeError(
                        "entrypoint returned an awaitable from a synchronous "
                        "function; use an async entrypoint"
                    )
        except RecordedDependencyError as exc:
            execution_error = str(exc)
            execution_error_type = exc.error_type
        except ReplayError as exc:
            divergence = str(exc)
        except Exception as exc:
            execution_error = str(exc)
            execution_error_type = type(exc).__name__
        if divergence is None:
            try:
                replay.verify_complete()
            except ReplayError as exc:
                divergence = str(exc)

        converted: JsonValue | None = None
        if execution_error is None:
            try:
                converted = to_json_value(output)
            except TraceSerializationError as exc:
                execution_error = str(exc)
                execution_error_type = type(exc).__name__

        return observation_from_replay(
            replay,
            output=converted,
            execution_error=execution_error,
            execution_error_type=execution_error_type,
            divergence=divergence,
        )
