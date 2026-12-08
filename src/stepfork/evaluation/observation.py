"""Deterministic observations built from traces or replay sessions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace.evidence import (
    EvidenceManifest,
    RetrievalEvidenceRecord,
    read_and_validate_evidence_manifest,
)
from stepfork.trace.hashing import hash_json
from stepfork.trace.manifest import FailureInfo, RunStatus
from stepfork.trace.models import (
    ErrorEvent,
    EventStatus,
    JsonValue,
    RunEnd,
    Trace,
)
from stepfork.trace.storage import TraceStorageError

if TYPE_CHECKING:
    from stepfork.replay.session import ReplaySession


@dataclass(frozen=True)
class ObservedCall:
    """One dependency call observed in a run."""

    index: int
    kind: Literal["tool", "llm"]
    label: str
    input: JsonValue
    output: JsonValue | None
    status: EventStatus
    call_event_id: str
    input_digest: str | None = None
    output_digest: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    missing: bool = False


@dataclass(frozen=True)
class ObservedRetrieval:
    """Flattened retrieval evidence for deterministic checks."""

    evidence_id: str
    event_id: str | None
    retriever: str | None
    query_digest: str | None
    results_digest: str | None
    item_digests: tuple[str, ...]
    document_ids: tuple[str, ...]
    top_k: int | None
    result_count: int | None
    item_count: int


@dataclass(frozen=True)
class Observation:
    """Immutable view of one recorded or replayed run."""

    trace: Trace
    output: JsonValue | None
    status: RunStatus
    failure: FailureInfo | None
    calls: tuple[ObservedCall, ...]
    retrieval: tuple[ObservedRetrieval, ...] = ()
    evidence_error: str | None = None
    execution_error: str | None = None
    execution_error_type: str | None = None
    divergence: str | None = None
    replay_mode: str | None = None


def observation_from_trace(
    trace: Trace,
    *,
    bundle_path: str | Path | None = None,
    evidence: EvidenceManifest | None = None,
) -> Observation:
    """Build an observation from a recorded trace without executing code.

    Evidence is read from ``bundle_path`` when supplied, unless an already
    loaded ``evidence`` manifest is provided. Missing or malformed evidence is
    recorded in ``evidence_error`` rather than raising, so callers can decide
    whether evidence is required.
    """
    recorded = extract_recorded_calls(trace)
    calls = tuple(_observed_call(call) for call in recorded)
    run_end = _last_run_end(trace)
    status = trace.status
    if status is RunStatus.RUNNING and run_end is not None:
        status = run_end.run_status
    output = run_end.output if run_end is not None else None
    failure = _failure(trace, status)

    retrieval: tuple[ObservedRetrieval, ...] = ()
    evidence_error: str | None = None
    manifest = evidence
    if manifest is None and bundle_path is not None:
        try:
            manifest = read_and_validate_evidence_manifest(bundle_path, trace)
        except TraceStorageError as exc:
            evidence_error = str(exc)
    if manifest is not None:
        retrieval = _retrieval_records(manifest)

    return Observation(
        trace=trace,
        output=output,
        status=status,
        failure=failure,
        calls=calls,
        retrieval=retrieval,
        evidence_error=evidence_error,
    )


def observation_from_replay(
    replay: ReplaySession,
    *,
    output: JsonValue | None = None,
    execution_error: str | None = None,
    execution_error_type: str | None = None,
    divergence: str | None = None,
    bundle_path: str | Path | None = None,
    evidence: EvidenceManifest | None = None,
) -> Observation:
    """Build an observation from dependency calls actually reached in replay."""
    recorded = extract_recorded_calls(replay.trace)
    by_event = {call.call_event_id: call for call in recorded}
    calls = tuple(
        _observed_replay_call(
            call,
            (
                by_event.get(call.call_event_id)
                if call.call_event_id is not None
                else None
            ),
        )
        for call in replay.executed_calls
    )
    replay_mode = "hybrid" if replay.hybrid else str(replay.mode)
    if replay_mode == "frozen":
        status = replay.trace.status
        failure = _failure(replay.trace, status)
    else:
        failed_call = next(
            (call for call in calls if call.status is EventStatus.ERROR),
            None,
        )
        if execution_error is not None:
            status = RunStatus.FAILED
            failure = FailureInfo(
                type=execution_error_type or "ExecutionError",
                message=execution_error,
                step=failed_call.index if failed_call is not None else 0,
            )
        elif failed_call is not None:
            status = RunStatus.FAILED
            failure = FailureInfo(
                type=failed_call.error_type or "ExecutionError",
                message=failed_call.error_message or "dependency execution failed",
                step=failed_call.index,
            )
        else:
            status = RunStatus.COMPLETED
            failure = None

    retrieval: tuple[ObservedRetrieval, ...] = ()
    evidence_error: str | None = None
    manifest = evidence
    source = bundle_path if bundle_path is not None else replay.source_path
    if manifest is None and source is not None:
        try:
            manifest = read_and_validate_evidence_manifest(source, replay.trace)
        except TraceStorageError as exc:
            evidence_error = str(exc)
    if manifest is not None:
        retrieval = _retrieval_records(manifest)

    return Observation(
        trace=replay.trace,
        output=output,
        status=status,
        failure=failure,
        calls=calls,
        retrieval=retrieval,
        evidence_error=evidence_error,
        execution_error=execution_error,
        execution_error_type=execution_error_type,
        replay_mode=replay_mode,
        divergence=(
            divergence
            if divergence is not None
            else (str(replay.divergence) if replay.divergence is not None else None)
        ),
    )


def _observed_call(call: RecordedCall) -> ObservedCall:
    return ObservedCall(
        index=call.index,
        kind=call.kind,
        label=call.label,
        input=call.input,
        output=call.output,
        status=call.status,
        call_event_id=call.call_event_id,
        input_digest=call.input_hash or hash_json(call.input),
        output_digest=(
            call.output_hash
            if call.output_hash is not None
            else (hash_json(call.output) if call.output is not None else None)
        ),
        error_type=call.error_type,
        error_message=call.error_message,
        missing=call.missing,
    )


def _observed_replay_call(call: object, recorded: RecordedCall | None) -> ObservedCall:
    from stepfork.replay.session import ExecutedCall

    if not isinstance(call, ExecutedCall):
        raise TypeError("replay.executed_calls returned an unexpected type")
    if call.action == "executed":
        output = call.output
        error_type = call.error_type
        error_message = call.error_message
        status = call.status
        if status is None:
            status = EventStatus.ERROR
            error_type = "MissingExecutionOutcome"
            error_message = "executed dependency call did not report an outcome"
    else:
        output = recorded.output if recorded is not None else None
        error_type = recorded.error_type if recorded is not None else None
        error_message = recorded.error_message if recorded is not None else None
        status = call.status or (
            recorded.status if recorded is not None else EventStatus.ERROR
        )
    return ObservedCall(
        index=call.index,
        kind=call.kind,
        label=call.label,
        input=call.input,
        output=output,
        status=status,
        call_event_id=call.call_event_id or "",
        input_digest=call.input_digest or hash_json(call.input),
        output_digest=(
            hash_json(output)
            if call.action == "executed" and output is not None
            else (
                call.recorded_output_digest
                if call.recorded_output_digest is not None
                else (hash_json(output) if output is not None else None)
            )
        ),
        error_type=error_type,
        error_message=error_message,
    )


def _last_run_end(trace: Trace) -> RunEnd | None:
    return next(
        (event for event in reversed(trace.events) if isinstance(event, RunEnd)),
        None,
    )


def _failure(trace: Trace, status: RunStatus) -> FailureInfo | None:
    if trace.failure is not None:
        return trace.failure
    if status is not RunStatus.FAILED:
        return None
    error = next(
        (event for event in reversed(trace.events) if isinstance(event, ErrorEvent)),
        None,
    )
    if error is None:
        return None
    return FailureInfo(type=error.error_type, message=error.message, step=error.step)


def _retrieval_records(manifest: EvidenceManifest) -> tuple[ObservedRetrieval, ...]:
    return tuple(
        _retrieval_record(record)
        for record in manifest.records
        if isinstance(record, RetrievalEvidenceRecord)
    )


def _retrieval_record(record: RetrievalEvidenceRecord) -> ObservedRetrieval:
    digest_items = (
        [item.item_digest for item in record.results.items]
        if record.results is not None
        else []
    )
    capture_items = [item.item_digest for item in record.items]
    seen: set[str] = set()
    item_digests: list[str] = []
    for digest in [*digest_items, *capture_items]:
        if digest not in seen:
            seen.add(digest)
            item_digests.append(digest)
    document_ids = tuple(
        dict.fromkeys(
            item.document_id for item in record.items if item.document_id is not None
        )
    )
    item_count = (
        len(record.items)
        if record.items
        else len(record.results.items)
        if (record.results is not None)
        else 0
    )
    return ObservedRetrieval(
        evidence_id=record.evidence_id,
        event_id=record.event_id,
        retriever=record.retriever,
        query_digest=(record.query.query_digest if record.query is not None else None),
        results_digest=(
            record.results.results_digest if record.results is not None else None
        ),
        item_digests=tuple(item_digests),
        document_ids=document_ids,
        top_k=record.top_k,
        result_count=record.result_count,
        item_count=item_count,
    )
