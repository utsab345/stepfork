"""Fork engine for creating forked traces at specific steps."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from stepfork.export.receipt import bundle_digest
from stepfork.fork.models import (
    ForkError,
    ForkInfo,
    ForkOverrideRecord,
    ForkPoint,
    ForkResult,
    OverrideSpec,
)
from stepfork.fork.overrides import OverrideRegistry
from stepfork.fork.provenance import ForkProvenance, write_fork_provenance
from stepfork.fork.staleness import classify_stale_outputs
from stepfork.trace.evidence import copy_evidence_for_fork, read_evidence_manifest
from stepfork.trace.hashing import hash_json
from stepfork.trace.integrity import write_bundle_integrity
from stepfork.trace.models import Event, EventType, Trace


class ForkEngine:
    """Orchestrates forking a trace at a specific step."""

    def __init__(
        self,
        trace: Trace,
        fork_point: ForkPoint,
        *,
        overrides: list[OverrideSpec] | None = None,
        parent_trace_path: str | None = None,
    ):
        """Initialize the fork engine.

        Args:
            trace: The original trace to fork
            fork_point: Where to fork (event ID or step number)
            overrides: Optional list of overrides to apply
            parent_trace_path: Optional path to parent trace for provenance
        """
        self.trace = trace
        self.fork_point = fork_point
        self.overrides = overrides or []
        self.parent_trace_path = parent_trace_path

    def fork(self) -> tuple[Trace, ForkInfo]:
        """Create a forked trace at the specified fork point.

        Returns:
            Tuple of (forked_trace, fork_info)

        Raises:
            ForkError: If fork operation fails
        """
        # Resolve fork point to event ID and step
        fork_event_id, fork_step = self._resolve_fork_point()

        # Extract events before fork point
        events_before_fork = self._extract_events_before_fork(fork_step)

        # Validate structural integrity
        self._validate_fork_point(events_before_fork, fork_step)

        # Validate and prepare overrides
        override_registry = OverrideRegistry(self.overrides)
        override_registry.validate_overrides(events_before_fork, strict=True)

        # Create new trace with preserved events and applied overrides
        forked_trace = self._create_forked_trace(events_before_fork, override_registry)

        # Count actually applied overrides
        applied_count = sum(
            1 for event in events_before_fork if override_registry.get_override(event)
        )

        # Create fork info for provenance
        fork_info = ForkInfo(
            parent_trace_path=self.parent_trace_path,
            parent_run_id=self.trace.run_id,
            parent_bundle_digest=_parent_bundle_digest(self.parent_trace_path),
            fork_point_event_id=fork_event_id,
            fork_point_step=fork_step,
            fork_timestamp=datetime.now(UTC),
            overrides_applied=applied_count,
        )

        return forked_trace, fork_info

    def _resolve_fork_point(self) -> tuple[str, int]:
        """Resolve fork point to both event ID and step number.

        Returns:
            Tuple of (event_id, step)

        Raises:
            ForkError: If fork point cannot be resolved
        """
        if self.fork_point.event_id is not None:
            # Find event by ID
            for event in self.trace.events:
                if event.id == self.fork_point.event_id:
                    return event.id, event.step
            raise ForkError(f"event ID {self.fork_point.event_id!r} not found in trace")

        if self.fork_point.step is not None:
            # Find event by step
            for event in self.trace.events:
                if event.step == self.fork_point.step:
                    return event.id, event.step
            raise ForkError(f"step {self.fork_point.step} not found in trace")

        raise ForkError("fork point must specify either event_id or step")

    def _extract_events_before_fork(self, fork_step: int) -> list[Event]:
        """Extract all events before the fork point.

        Args:
            fork_step: The step number at which to fork

        Returns:
            List of events occurring before fork_step (inclusive)
        """
        # Include all events up to and including the fork step
        return [event for event in self.trace.events if event.step <= fork_step]

    def _validate_fork_point(self, events_before: list[Event], fork_step: int) -> None:
        """Validate that fork point preserves structural integrity.

        Args:
            events_before: Events that will be in the forked trace
            fork_step: The fork point step

        Raises:
            ForkError: If fork would break structural integrity
        """
        # Check that we have at least one event
        if not events_before:
            raise ForkError("cannot fork at step before any events")

        # Check that all parent references are satisfied
        event_ids_before = {event.id for event in events_before}

        for event in events_before:
            if event.parent_id is not None and event.parent_id not in event_ids_before:
                raise ForkError(
                    f"fork at step {fork_step} would break parent dependency: "
                    f"event {event.id} references parent {event.parent_id} "
                    "which occurs after fork point"
                )

    def _create_forked_trace(
        self, events_before: list[Event], override_registry: OverrideRegistry
    ) -> Trace:
        """Create a new trace with events before fork point.

        Args:
            events_before: Events to include in forked trace
            override_registry: Registry of overrides to apply

        Returns:
            New Trace instance with preserved events and applied overrides
        """
        # Create new trace with same agent name but new run_id
        forked_trace = Trace(
            agent_name=self.trace.agent_name,
            created_at=self.trace.created_at,
            status=self.trace.status,
            failure=self.trace.failure,
            environment=self.trace.environment,
        )

        # Add events with original IDs and metadata preserved, applying overrides
        for event in events_before:
            # Check for override
            override = override_registry.get_override(event)
            if override:
                # Apply override to event
                event = override_registry.apply_override(event, override)

            # Preserve original event, update run_id to new trace's run_id
            forked_event = event.model_copy(
                update={"run_id": forked_trace.run_id}, deep=True
            )
            # Manually append to maintain original step numbers and IDs
            forked_trace.events.append(forked_event)

        # Update totals
        forked_trace.totals = forked_trace._computed_totals()

        return forked_trace


def fork_trace(
    trace: Trace | Path,
    fork_point: ForkPoint,
    *,
    overrides: list[OverrideSpec] | None = None,
    output_path: Path | None = None,
    overwrite: bool = False,
    parent_bundle: str | Path | None = None,
) -> ForkResult:
    """Fork a trace at a specific step.

    Args:
        trace: Trace or path to trace to fork
        fork_point: Where to fork the trace
        overrides: Optional overrides to apply
        output_path: Optional path to save forked trace
        overwrite: Whether to overwrite existing output
        parent_bundle: Optional parent bundle for evidence copy (needed for
            in-memory traces)

    Returns:
        ForkResult with operation details

    Raises:
        ForkError: If fork operation fails
    """
    # Load trace if path provided
    if isinstance(trace, Path):
        parent_trace_path = str(trace)
        trace = Trace.load(trace)
    else:
        parent_trace_path = None

    original_event_count = len(trace.events)

    # Create fork engine
    engine = ForkEngine(
        trace,
        fork_point,
        overrides=overrides,
        parent_trace_path=parent_trace_path,
    )

    try:
        # Execute fork
        forked_trace, fork_info = engine.fork()

        # A recorded output after an overridden step was captured under the
        # upstream state the override changed, so substituting it during replay
        # is not evidence for the modified execution path. Name it here rather
        # than let it pass as an ordinary substitution.
        stale = classify_stale_outputs(forked_trace, OverrideRegistry(overrides))

        # Save if output path provided
        saved_path: str | None = None
        if output_path is not None:
            evidence_source = parent_bundle or parent_trace_path
            parent_evidence = (
                read_evidence_manifest(Path(evidence_source))
                if evidence_source is not None
                else None
            )
            copied_evidence = copy_evidence_for_fork(
                parent_evidence,
                forked_trace=forked_trace,
                retained_event_ids={event.id for event in forked_trace.events},
            )
            saved_path = str(
                forked_trace.save(
                    output_path,
                    overwrite=overwrite,
                    evidence=copied_evidence,
                )
            )
            registry = OverrideRegistry(overrides)
            write_fork_provenance(
                saved_path,
                ForkProvenance(
                    fork_info=fork_info,
                    override_records=_build_override_records(
                        trace,
                        forked_trace,
                        registry,
                        overridden_steps=stale.overridden_steps,
                    ),
                ),
            )
            # The bundle was saved before its provenance existed, so the record
            # is rewritten to cover the file that was just added.
            write_bundle_integrity(Path(saved_path))

        return ForkResult(
            success=True,
            forked_trace_path=saved_path,
            original_event_count=original_event_count,
            forked_event_count=len(forked_trace.events),
            fork_point_step=fork_info.fork_point_step,
            fork_point_event_id=fork_info.fork_point_event_id,
            overrides_applied=fork_info.overrides_applied,
            overridden_steps=stale.overridden_steps,
            stale_event_ids=stale.stale_event_ids,
        )

    except Exception as exc:
        return ForkResult(
            success=False,
            forked_trace_path=None,
            original_event_count=original_event_count,
            forked_event_count=0,
            fork_point_step=fork_point.step or -1,
            fork_point_event_id=fork_point.event_id or "",
            overrides_applied=0,
            error_message=str(exc),
        )


def _parent_bundle_digest(parent_trace_path: str | None) -> str | None:
    if parent_trace_path is None:
        return None
    path = Path(parent_trace_path)
    if not path.exists():
        return None
    return bundle_digest(path)


def _build_override_records(
    parent_trace: Trace,
    forked_trace: Trace,
    registry: OverrideRegistry,
    *,
    overridden_steps: tuple[int, ...],
) -> list[ForkOverrideRecord]:
    parent_by_id = {event.id: event for event in parent_trace.events}
    request_by_id = _request_events(parent_trace)
    records: list[ForkOverrideRecord] = []
    overridden = set(overridden_steps)

    for event in forked_trace.events:
        override = registry.get_override(event)
        if override is None:
            continue
        parent_event = parent_by_id.get(event.id)
        if parent_event is None:
            raise ForkError(f"overridden event {event.id!r} missing from parent trace")

        from typing import Literal

        from stepfork.trace.models import LLMRequest as _LLMRequest
        from stepfork.trace.models import LLMResponse as _LLMResponse
        from stepfork.trace.models import ToolCall as _ToolCall
        from stepfork.trace.models import ToolResult as _ToolResult

        original_input = None
        if isinstance(event, _ToolResult):
            kind: Literal["tool_result", "llm_response"] = "tool_result"
            label = event.name
            request = request_by_id.get(event.parent_id or "")
            if isinstance(request, _ToolCall):
                original_input = request.input
        elif isinstance(event, _LLMResponse):
            kind = "llm_response"
            request = request_by_id.get(event.parent_id or "")
            if isinstance(request, _LLMRequest):
                label = request.model
                original_input = request.input
            else:
                label = event.model or "llm"
        else:
            raise ForkError(
                f"cannot record override for unsupported event type {event.type}"
            )

        if not isinstance(parent_event, (_ToolResult, _LLMResponse)):
            raise ForkError(
                f"overridden parent event {event.id!r} has unsupported type"
            )
        if not isinstance(event, (_ToolResult, _LLMResponse)):
            raise ForkError(f"overridden event {event.id!r} has unsupported type")

        records.append(
            ForkOverrideRecord(
                event_id=event.id,
                step=event.step,
                kind=kind,
                label=label,
                original_input_digest=(
                    hash_json(original_input) if original_input is not None else None
                ),
                original_output_digest=hash_json(parent_event.output),
                replacement_output_digest=hash_json(event.output),
            )
        )

    if len(records) != len(overridden):
        missing = overridden - {
            record.step for record in records if record.step is not None
        }
        if missing:
            raise ForkError(
                "fork provenance missing override records for steps "
                + ", ".join(str(step) for step in sorted(missing))
            )
    return records


def _request_events(trace: Trace) -> dict[str, Event]:
    return {
        event.id: event
        for event in trace.events
        if event.type in {EventType.TOOL_CALL, EventType.LLM_REQUEST}
    }
