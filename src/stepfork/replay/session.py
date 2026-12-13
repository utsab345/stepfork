"""Deterministic frozen replay of recorded dependency boundaries.

Replay never iterates over events and prints them. It executes the agent's
local control flow and intercepts instrumented dependency boundaries
(``@trace_tool`` functions and ``llm_request`` calls), substituting captured
outputs while verifying that the live call sequence matches the recording.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, replace
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Literal, Self, cast

if TYPE_CHECKING:
    from stepfork.dependency.graph import DependencyGraph
    from stepfork.dependency.models import TraceDependencyMetadata
from stepfork.replay.exceptions import (
    RecordedDependencyError,
    ReplayDependencyError,
    ReplayError,
    ReplayExhaustedError,
    ReplayMismatchError,
    ReplayPolicyError,
)
from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.hashing import hash_json
from stepfork.trace.integrity import IntegrityStatus, verify_bundle_integrity
from stepfork.trace.models import EventStatus, EventType, JsonValue, Trace
from stepfork.trace.redaction import redact_json
from stepfork.trace.replay_policy import ReplayPolicy
from stepfork.trace.storage import TraceStorageError

PREVIEW_LIMIT = 200

_current_replay: ContextVar[ReplaySession | None] = ContextVar(
    "stepfork_replay",
    default=None,
)


def active_replay() -> ReplaySession | None:
    """Return the replay session active in the current context, if any."""
    return _current_replay.get()


@dataclass(frozen=True)
class MatchedCall:
    """One expected dependency call that was satisfied during replay."""

    index: int
    kind: Literal["tool", "llm"]
    label: str
    action: Literal["substituted", "executed"]
    evidence: Literal[
        "recorded", "potentially_stale", "freshly_executed", "unavailable"
    ]
    stale_reason: str | None = None
    call_event_id: str | None = None
    input_digest: str | None = None
    recorded_output_digest: str | None = None
    replacement_output_digest: str | None = None


@dataclass(frozen=True)
class ExecutedCall:
    """A recorded dependency call substituted or executed during replay."""

    index: int
    kind: Literal["tool", "llm"]
    label: str
    input: JsonValue
    status: EventStatus | None
    action: Literal["substituted", "executed"]
    evidence: Literal[
        "recorded", "potentially_stale", "freshly_executed", "unavailable"
    ]
    stale_reason: str | None = None
    call_event_id: str | None = None
    input_digest: str | None = None
    recorded_output_digest: str | None = None
    replacement_output_digest: str | None = None
    output: JsonValue | None = None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class ReplayDecision:
    """How the caller should handle the current dependency call."""

    execute: bool
    value: JsonValue | None
    matched: MatchedCall


@dataclass(frozen=True)
class EvidenceObservation:
    """Historical evidence read from the replayed bundle sidecar."""

    evidence_id: str
    kind: str
    status: Literal["historical", "historical_overridden"]
    capture_mode: str
    event_id: str | None = None
    node_execution_id: str | None = None
    parent_node_execution_id: str | None = None
    truncated: bool = False
    digests: dict[str, str] | None = None
    source_event_ids: tuple[str, ...] = ()
    retrieval_evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReplayProvenanceSummary:
    """Machine-readable fork provenance summary for replay reporting."""

    schema_version: int | None
    parent_run_id: str | None
    parent_bundle_digest: str | None
    fork_point_event_id: str | None
    fork_point_step: int | None
    overrides_applied: int
    override_records: list[dict[str, object]]
    parent_bundle_verification: dict[str, object] | None = None


@dataclass(frozen=True)
class ReplaySummary:
    """Structured replay outcome for reporting."""

    mode: str
    matched: tuple[MatchedCall, ...]
    remaining: tuple[str, ...]
    total: int = 0
    diverged_at: int | None = None
    hybrid: bool = False
    replayed_calls: tuple[MatchedCall, ...] = ()
    executed_calls: tuple[ExecutedCall, ...] = ()
    potentially_stale_calls: tuple[MatchedCall, ...] = ()
    freshly_executed_calls: tuple[MatchedCall, ...] = ()
    unavailable_evidence_calls: tuple[MatchedCall, ...] = ()
    provenance: ReplayProvenanceSummary | None = None
    evidence: tuple[EvidenceObservation, ...] = ()
    evidence_status: Literal[
        "recorded", "overridden", "unavailable", "not_applicable"
    ] = "unavailable"
    evidence_error: str | None = None


class ReplaySession:
    """Replay a recorded trace by intercepting dependency boundaries.

    Use as a context manager so the session is installed in the current
    context::

        with ReplaySession.from_trace("failure.sftrace", mode="frozen") as replay:
            result = run_agent()
    """

    def __init__(
        self,
        trace: Trace,
        *,
        mode: ReplayPolicy | str,
        live_llms: set[str] | frozenset[str] | None = None,
        allow_live_tools: set[str] | frozenset[str] | None = None,
        source_path: str | Path | None = None,
        comparison: str = "strict",
        dependency_metadata: TraceDependencyMetadata | None = None,
        allow_unverified_dependency_metadata: bool = False,
    ) -> None:
        if comparison not in {"strict", "dependency-aware"}:
            raise ValueError(
                "comparison must be 'strict' or 'dependency-aware'"
            )
        self.comparison = cast(
            Literal["strict", "dependency-aware"], comparison
        )
        self.trace = trace
        self.source_path = Path(source_path) if source_path is not None else None
        self.hybrid = mode == "hybrid"
        if self.hybrid:
            if not live_llms:
                raise ValueError("hybrid replay requires explicit live_llms")
            self.mode: ReplayPolicy | Literal["hybrid"] = "hybrid"
        else:
            if live_llms:
                raise ValueError("live_llms is only valid with mode='hybrid'")
            self.mode = ReplayPolicy(mode)
        self.live_llms = frozenset(live_llms or ())
        if any(not isinstance(label, str) or not label for label in self.live_llms):
            raise ValueError("live_llms must contain non-empty provider/model labels")
        if allow_live_tools is not None and self.mode is not ReplayPolicy.LIVE:
            raise ValueError("allow_live_tools is only valid with mode='live'")
        if self.comparison == "dependency-aware" and (
            self.hybrid or self.mode is not ReplayPolicy.FROZEN
        ):
            raise ValueError(
                "dependency-aware replay requires mode='frozen'"
            )
        self.allow_unverified_dependency_metadata = (
            allow_unverified_dependency_metadata
        )
        self.allow_live_tools = frozenset(allow_live_tools or ())
        if any(not isinstance(name, str) or not name for name in self.allow_live_tools):
            raise ValueError("allow_live_tools must contain non-empty tool names")
        self.calls: list[RecordedCall] = extract_recorded_calls(trace)
        self._provenance_error: str | None = None
        self._parent_bundle_verification: dict[str, object] | None = None
        self._override_event_ids: set[str] = set()
        (
            self._provenance_summary,
            self._stale_output_call_ids,
            self._override_by_call_id,
        ) = self._load_fork_replay_context()
        (
            self._evidence_observations,
            self._evidence_status,
            self._evidence_error,
        ) = self._load_evidence_context()
        unknown_tools = self.allow_live_tools - {
            call.label for call in self.calls if call.kind == "tool"
        }
        if unknown_tools:
            raise ValueError(
                f"allow_live_tools not found in trace: {sorted(unknown_tools)!r}"
            )
        if self.hybrid:
            available = {call.label for call in self.calls if call.kind == "llm"}
            unknown = self.live_llms - available
            if unknown:
                raise ValueError(f"live_llms not found in trace: {sorted(unknown)!r}")
        if self.mode is ReplayPolicy.FROZEN or self.hybrid:
            self.calls = _visible_frozen_calls(
                trace, self.calls, live_llms=self.live_llms
            )
        self._dependency_metadata: TraceDependencyMetadata | None = None
        self._dependency_graph: DependencyGraph | None = None
        if self.comparison == "dependency-aware":
            self._init_dependency_aware(dependency_metadata)
        self._consumed: set[int] = set()
        self._cursor = 0
        self._matched: list[MatchedCall] = []
        self._executed: list[ExecutedCall] = []
        self._divergence: ReplayError | None = None
        self._token: Token[ReplaySession | None] | None = None
        self._entered = False

    @classmethod
    def from_trace(
        cls,
        path: str | Path | Trace,
        *,
        mode: ReplayPolicy | str = ReplayPolicy.FROZEN,
        live_llms: set[str] | frozenset[str] | None = None,
        allow_live_tools: set[str] | frozenset[str] | None = None,
        comparison: str = "strict",
        dependency_metadata: TraceDependencyMetadata | None = None,
        allow_unverified_dependency_metadata: bool = False,
    ) -> ReplaySession:
        """Build a replay session from a `.sftrace` bundle or loaded trace."""
        source_path = None if isinstance(path, Trace) else Path(path)
        trace = path if isinstance(path, Trace) else Trace.load(Path(path))
        return cls(
            trace,
            mode=mode,
            live_llms=live_llms,
            allow_live_tools=allow_live_tools,
            source_path=source_path,
            comparison=comparison,
            dependency_metadata=dependency_metadata,
            allow_unverified_dependency_metadata=(
                allow_unverified_dependency_metadata
            ),
        )

    @property
    def matched(self) -> list[MatchedCall]:
        """Dependency calls matched so far, in call order."""
        return list(self._matched)

    @property
    def pending(self) -> int:
        """Number of recorded dependency calls not yet consumed."""
        if self.comparison == "dependency-aware":
            return len(self.calls) - len(self._consumed)
        return len(self.calls) - self._cursor

    @property
    def executed_calls(self) -> tuple[ExecutedCall, ...]:
        """Calls reached in this execution; never read from the source trace."""
        return tuple(self._executed)

    @property
    def divergence(self) -> ReplayError | None:
        """First replay error, including one caught by the agent."""
        return self._divergence

    @property
    def summary(self) -> ReplaySummary:
        """Structured summary of the replay session state."""
        matched = tuple(self._matched)
        return ReplaySummary(
            mode="hybrid" if self.hybrid else ReplayPolicy(self.mode).value,
            matched=matched,
            remaining=tuple(call.label for call in self._remaining_calls()),
            total=len(self.calls),
            diverged_at=getattr(self._divergence, "index", None),
            hybrid=self.hybrid,
            replayed_calls=tuple(
                call for call in matched if call.action == "substituted"
            ),
            executed_calls=tuple(self._executed),
            potentially_stale_calls=tuple(
                call for call in matched if call.evidence == "potentially_stale"
            ),
            freshly_executed_calls=tuple(
                call for call in matched if call.evidence == "freshly_executed"
            ),
            unavailable_evidence_calls=tuple(
                call for call in matched if call.evidence == "unavailable"
            ),
            provenance=self._provenance_summary,
            evidence=self._evidence_observations,
            evidence_status=self._evidence_status,
            evidence_error=self._evidence_error,
        )

    def __enter__(self) -> Self:
        if self._entered:
            raise ReplayError("ReplaySession cannot be re-entered")
        self._entered = True
        self._token = _current_replay.set(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> Literal[False]:
        if self._token is not None:
            _current_replay.reset(self._token)
            self._token = None
        self._entered = False
        return False

    async def __aenter__(self) -> Self:
        """Enter frozen replay in the current async task."""
        return self.__enter__()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> Literal[False]:
        """Leave frozen replay without suppressing application errors."""
        return self.__exit__(exc_type, exc, tb)

    def before_tool(
        self,
        *,
        name: str,
        input: JsonValue,
    ) -> ReplayDecision:
        """Match and plan a tool call against the recorded sequence."""
        try:
            return self._dispatch(
                "tool", name=name, model=None, provider=None, input=input
            )
        except RecordedDependencyError:
            raise
        except ReplayError as exc:
            self._divergence = self._divergence or exc
            raise

    def before_llm(
        self,
        *,
        provider: str | None,
        model: str,
        input: JsonValue,
    ) -> ReplayDecision:
        """Match and plan an LLM call against the recorded sequence."""
        try:
            return self._dispatch(
                "llm", name=None, model=model, provider=provider, input=input
            )
        except RecordedDependencyError:
            raise
        except ReplayError as exc:
            self._divergence = self._divergence or exc
            raise

    def record_execution_success(self, call_event_id: str, output: JsonValue) -> None:
        """Attach a sanitized live result to an executed dependency call."""
        self._complete_execution(
            call_event_id,
            status=EventStatus.OK,
            output=redact_json(output).value,
        )

    def record_execution_failure(self, call_event_id: str, exc: BaseException) -> None:
        """Attach a sanitized live exception to an executed dependency call."""
        self._complete_execution(
            call_event_id,
            status=EventStatus.ERROR,
            error_type=type(exc).__name__,
            error_message=str(redact_json(str(exc)).value),
        )

    def _complete_execution(
        self,
        call_event_id: str,
        *,
        status: EventStatus,
        output: JsonValue | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
    ) -> None:
        for index, call in enumerate(self._executed):
            if call.call_event_id != call_event_id:
                continue
            if call.action != "executed":
                raise ReplayError("cannot attach a live outcome to a substituted call")
            if call.status is not None:
                raise ReplayError("executed call already has an outcome")
            self._executed[index] = replace(
                call,
                status=status,
                output=output,
                error_type=error_type,
                error_message=error_message,
            )
            return
        raise ReplayError(f"executed call not found: {call_event_id}")

    def _remaining_calls(self) -> list[RecordedCall]:
        if self.comparison == "dependency-aware":
            return [
                call
                for index, call in enumerate(self.calls)
                if index not in self._consumed
            ]
        return self.calls[self._cursor :]

    def verify_complete(self) -> None:
        """Raise if recorded dependency calls remain unconsumed."""
        remaining = self._remaining_calls()
        if not remaining:
            return
        labels = ", ".join(
            f"#{call.index + 1} {call.kind} {call.label}" for call in remaining[:5]
        )
        suffix = "" if len(remaining) <= 5 else f" (+{len(remaining) - 5} more)"
        raise ReplayMismatchError(
            f"replay ended before consuming {len(remaining)} recorded "
            f"dependency call(s): {labels}{suffix}"
        )

    def _dispatch(
        self,
        kind: Literal["tool", "llm"],
        *,
        name: str | None,
        model: str | None,
        provider: str | None,
        input: JsonValue,
    ) -> ReplayDecision:
        label = name if kind == "tool" else (model or "unknown-model")

        if self.mode is ReplayPolicy.FORBIDDEN:
            raise ReplayPolicyError(
                f"replay mode 'forbidden' rejects the {kind} call {label!r}"
            )
        if self.mode is ReplayPolicy.MANUAL:
            raise ReplayPolicyError(
                f"replay mode 'manual' requires approval before handling the "
                f"{kind} call {label!r}"
            )
        if self.mode is ReplayPolicy.DERIVED:
            raise ReplayPolicyError("replay mode 'derived' is not supported in v0.1")
        if not self._entered:
            raise ReplayError(
                "ReplaySession is not active; enter it with "
                "'with ReplaySession.from_trace(...)' before running the agent"
            )

        if self._cursor >= len(self.calls):
            actual_descriptor = _call_descriptor(
                kind=kind,
                name=name,
                model=model,
                provider=provider,
            )
            actual_fingerprint = _fingerprint(redact_json(input).value)
            raise ReplayExhaustedError(
                f"unexpected {kind} call {label!r}: all "
                f"{len(self.calls)} recorded dependency call(s) were already "
                f"consumed\n"
                f"  actual: {actual_descriptor}\n"
                f"  actual input fingerprint: {actual_fingerprint}",
                index=self._cursor,
            )

        if self.comparison == "dependency-aware":
            position, expected = self._select_dependency_aware(
                kind=kind,
                name=name,
                model=model,
                provider=provider,
                input=input,
            )
            self._match_identity(
                expected,
                kind=kind,
                name=name,
                model=model,
                provider=provider,
                position=position,
            )
        else:
            position = self._cursor
            expected = self.calls[position]
            self._match_identity(
                expected,
                kind=kind,
                name=name,
                model=model,
                provider=provider,
                position=position,
            )
        live_llm = self.hybrid and kind == "llm" and expected.label in self.live_llms
        self._match_input(
            expected,
            input=expected.input if live_llm else input,
            position=position,
        )

        if expected.policy is ReplayPolicy.FORBIDDEN:
            raise ReplayPolicyError(
                f"recorded {kind} call {expected.label!r} forbids automatic replay"
            )
        if expected.policy is ReplayPolicy.MANUAL:
            raise ReplayPolicyError(
                f"recorded {kind} call {expected.label!r} requires manual "
                "approval before replay"
            )

        if expected.missing and not live_llm:
            raise ReplayMismatchError(
                f"no captured result for recorded {kind} call "
                f"{expected.label!r} at position {position + 1}"
            )
        if not live_llm:
            self._verify_recorded_output_fingerprint(expected, position=position)

        if (
            self.mode is ReplayPolicy.LIVE
            and kind == "tool"
            and expected.label not in self.allow_live_tools
        ):
            raise ReplayPolicyError(
                f"live tool {expected.label!r} requires explicit authorization; "
                f"pass allow_live_tools={{{expected.label!r}}}"
            )

        self._consume(position)
        evidence, stale_reason = self._evidence_for_call(expected, live_llm=live_llm)
        override = self._override_by_call_id.get(expected.call_event_id)
        matched = MatchedCall(
            index=position,
            kind=kind,
            label=expected.label,
            action="executed"
            if live_llm or self.mode is ReplayPolicy.LIVE
            else "substituted",
            evidence=evidence,
            stale_reason=stale_reason,
            call_event_id=expected.call_event_id,
            input_digest=expected.input_hash or _fingerprint(expected.input),
            recorded_output_digest=(
                override["original_output_digest"] if override else expected.output_hash
            ),
            replacement_output_digest=(
                override["replacement_output_digest"] if override else None
            ),
        )
        self._executed.append(
            ExecutedCall(
                index=position,
                kind=kind,
                label=expected.label,
                input=redact_json(input).value,
                status=expected.status if matched.action == "substituted" else None,
                action=matched.action,
                evidence=evidence,
                stale_reason=stale_reason,
                call_event_id=expected.call_event_id,
                input_digest=matched.input_digest,
                recorded_output_digest=matched.recorded_output_digest,
                replacement_output_digest=matched.replacement_output_digest,
            )
        )

        if live_llm or self.mode is ReplayPolicy.LIVE:
            self._matched.append(matched)
            return ReplayDecision(execute=True, value=None, matched=matched)

        if expected.status is EventStatus.ERROR:
            self._matched.append(matched)
            raise RecordedDependencyError(
                kind=kind,
                name=expected.label,
                error_type=expected.error_type or "DependencyError",
                message=expected.error_message or "recorded dependency failure",
            )

        self._matched.append(matched)
        return ReplayDecision(
            execute=False,
            value=expected.output,
            matched=matched,
        )

    def _consume(self, position: int) -> None:
        self._consumed.add(position)
        if self.comparison == "dependency-aware":
            while self._cursor in self._consumed:
                self._cursor += 1
            return
        self._cursor = position + 1

    def _init_dependency_aware(
        self,
        metadata: TraceDependencyMetadata | None,
    ) -> None:
        from stepfork.dependency.graph import build_dependency_graph
        from stepfork.dependency.metadata import (
            load_dependency_metadata,
            validate_dependency_metadata,
        )
        from stepfork.dependency.models import DependencyMetadataError

        if metadata is None and self.source_path is not None:
            metadata = load_dependency_metadata(
                self.source_path,
                allow_unverified=self.allow_unverified_dependency_metadata,
            )
        self._dependency_metadata = metadata

        if metadata is not None:
            issues = validate_dependency_metadata(self.trace, metadata)
            if issues:
                raise DependencyMetadataError(
                    "dependency metadata is invalid: " + "; ".join(issues)
                )
            visible_ids = {call.call_event_id for call in self.calls}
            hidden_edges = [
                edge
                for edge in metadata.dependencies
                if edge.source_call_id not in visible_ids
                or edge.target_call_id not in visible_ids
            ]
            if hidden_edges:
                raise DependencyMetadataError(
                    "dependency metadata contains an edge to a call hidden "
                    "inside a frozen nested call; dependency-aware replay "
                    "cannot validate that edge"
                )

        graph = build_dependency_graph(self.calls, metadata)
        if graph.baseline_order_violations:
            edge = graph.baseline_order_violations[0]
            source = self.calls[graph.position(edge.source_call_id)]
            target = self.calls[graph.position(edge.target_call_id)]
            raise ReplayDependencyError(
                "recorded baseline order contradicts a declared dependency: "
                f"{source.label!r} must precede {target.label!r}"
            )
        self._dependency_graph = graph

    def _select_dependency_aware(
        self,
        *,
        kind: Literal["tool", "llm"],
        name: str | None,
        model: str | None,
        provider: str | None,
        input: JsonValue,
    ) -> tuple[int, RecordedCall]:
        from stepfork.dependency.models import Independence

        graph = self._dependency_graph
        if graph is None:
            raise ReplayError("dependency graph is unavailable")

        candidates = [
            position
            for position, expected in enumerate(self.calls)
            if position not in self._consumed
            and self._candidate_matches(
                expected,
                kind=kind,
                name=name,
                model=model,
                provider=provider,
                input=input,
            )
        ]
        if not candidates:
            position = self._cursor
            expected = self.calls[position]
            self._match_identity(
                expected,
                kind=kind,
                name=name,
                model=model,
                provider=provider,
                position=position,
            )
            self._match_input(expected, input=input, position=position)
            raise ReplayMismatchError(
                f"call #{position + 1}: no recorded call matches the live "
                f"{kind} call",
                index=position,
            )

        ready = [
            position
            for position in candidates
            if graph.predecessors(position) <= self._consumed
        ]
        if not ready:
            position = candidates[0]
            missing = sorted(graph.predecessors(position) - self._consumed)
            labels = ", ".join(
                f"#{index + 1} {self.calls[index].label}" for index in missing
            )
            raise ReplayDependencyError(
                f"call #{position + 1} {self.calls[position].label!r} requires "
                f"unconsumed dependency call(s): {labels}",
                index=position,
            )

        position = ready[0]
        for skipped in range(position):
            if skipped in self._consumed:
                continue
            verdict = graph.independence(skipped, position)
            if verdict.status is Independence.INDEPENDENT:
                continue
            skipped_call = self.calls[skipped]
            expected = self.calls[position]
            qualifier = (
                "violates a declared dependency"
                if verdict.status is Independence.CONFLICT
                else "cannot be proven independent"
            )
            raise ReplayDependencyError(
                f"call #{position + 1} {expected.label!r} {qualifier} with "
                f"unconsumed call #{skipped + 1} {skipped_call.label!r}: "
                f"{verdict.reason}",
                index=position,
            )
        return position, self.calls[position]

    def _candidate_matches(
        self,
        expected: RecordedCall,
        *,
        kind: Literal["tool", "llm"],
        name: str | None,
        model: str | None,
        provider: str | None,
        input: JsonValue,
    ) -> bool:
        if expected.kind != kind:
            return False
        if kind == "tool":
            if name != expected.name:
                return False
        elif model != expected.model or provider != expected.provider:
            return False
        try:
            return canonical_json_bytes(
                redact_json(input).value
            ) == canonical_json_bytes(expected.input)
        except TypeError:
            return False

    def _match_identity(
        self,
        expected: RecordedCall,
        *,
        kind: Literal["tool", "llm"],
        name: str | None,
        model: str | None,
        provider: str | None,
        position: int,
    ) -> None:
        position_label = position + 1
        actual_descriptor = _call_descriptor(
            kind=kind,
            name=name,
            model=model,
            provider=provider,
        )
        recorded_descriptor = _recorded_descriptor(expected)
        if expected.kind != kind:
            raise ReplayMismatchError(
                f"call #{position_label}: expected {expected.kind} "
                f"{expected.label!r} but the agent made a {kind} call "
                f"{name if kind == 'tool' else model!r}\n"
                f"  recorded: {recorded_descriptor}\n"
                f"  actual:   {actual_descriptor}",
                index=position,
            )
        if kind == "tool" and name != expected.name:
            raise ReplayMismatchError(
                f"call #{position_label}: expected tool {expected.label!r} "
                f"but the agent called {name!r}\n"
                f"  recorded: {recorded_descriptor}\n"
                f"  actual:   {actual_descriptor}",
                index=position,
            )
        if kind == "llm":
            recorded_model_fingerprint = _model_fingerprint(
                expected.provider,
                expected.model,
            )
            actual_model_fingerprint = _model_fingerprint(provider, model)
            if model != expected.model:
                raise ReplayMismatchError(
                    f"call #{position_label}: expected LLM model "
                    f"{expected.model!r} but the agent used {model!r}\n"
                    f"  recorded: {recorded_descriptor}\n"
                    f"  actual:   {actual_descriptor}\n"
                    f"  recorded model fingerprint: {recorded_model_fingerprint}\n"
                    f"  actual model fingerprint:   {actual_model_fingerprint}",
                    index=position,
                )
            if provider != expected.provider:
                raise ReplayMismatchError(
                    f"call #{position_label}: expected provider "
                    f"{expected.provider!r} but the agent used {provider!r}\n"
                    f"  recorded: {recorded_descriptor}\n"
                    f"  actual:   {actual_descriptor}\n"
                    f"  recorded model fingerprint: {recorded_model_fingerprint}\n"
                    f"  actual model fingerprint:   {actual_model_fingerprint}",
                    index=position,
                )

    def _match_input(
        self,
        expected: RecordedCall,
        *,
        input: JsonValue,
        position: int,
    ) -> None:
        sanitized = redact_json(input).value
        recorded_fingerprint = _recorded_input_fingerprint(expected)
        actual_fingerprint = _fingerprint(sanitized)
        if expected.input_hash is not None and expected.input_hash != _fingerprint(
            expected.input
        ):
            raise ReplayMismatchError(
                f"call #{position + 1}: recorded {expected.kind} "
                f"{expected.label!r} has an invalid input fingerprint\n"
                f"  recorded input fingerprint: {expected.input_hash}\n"
                f"  computed input fingerprint: {_fingerprint(expected.input)}\n"
                "  run `stepfork validate --verify-integrity` on the trace; "
                "legacy or tampered recordings cannot be used for strict replay",
                index=position,
            )
        try:
            matches = canonical_json_bytes(sanitized) == canonical_json_bytes(
                expected.input
            )
        except TypeError:
            matches = False
        if matches:
            return
        raise ReplayMismatchError(
            f"call #{position + 1}: {expected.kind} {expected.label!r} "
            "input diverged from the recording\n"
            f"  recorded input fingerprint: {recorded_fingerprint}\n"
            f"  actual input fingerprint:   {actual_fingerprint}\n"
            f"  recorded: {_preview(expected.input)}\n"
            f"  actual:   {_preview(sanitized)}",
            index=position,
        )

    def _verify_recorded_output_fingerprint(
        self,
        expected: RecordedCall,
        *,
        position: int,
    ) -> None:
        if expected.output_hash is None:
            return
        if expected.output_hash == _fingerprint(expected.output):
            return
        raise ReplayMismatchError(
            f"call #{position + 1}: recorded {expected.kind} "
            f"{expected.label!r} has an invalid output fingerprint\n"
            f"  recorded output fingerprint: {expected.output_hash}\n"
            f"  computed output fingerprint: {_fingerprint(expected.output)}\n"
            "  run `stepfork validate --verify-integrity` on the trace; "
            "legacy or tampered recordings cannot be used for strict replay",
            index=position,
        )

    def _load_evidence_context(
        self,
    ) -> tuple[
        tuple[EvidenceObservation, ...],
        Literal["recorded", "overridden", "unavailable", "not_applicable"],
        str | None,
    ]:
        """Read historical evidence from the bundle without consulting sources."""
        if self.source_path is None:
            return (), "not_applicable", None
        from stepfork.trace.evidence import (
            ContextEvidenceRecord,
            read_and_validate_evidence_manifest,
        )

        integrity = verify_bundle_integrity(self.source_path)
        if integrity.status is not IntegrityStatus.VERIFIED:
            return (
                (),
                "unavailable",
                f"bundle integrity {integrity.status.value}; evidence not trusted",
            )
        try:
            manifest = read_and_validate_evidence_manifest(self.source_path, self.trace)
        except TraceStorageError as exc:
            return (), "unavailable", str(exc)
        if manifest is None:
            return (), "unavailable", None

        observations: list[EvidenceObservation] = []
        overridden = False
        for record in manifest.records:
            is_overridden = (
                record.event_id is not None
                and record.event_id in self._override_event_ids
            )
            overridden = overridden or is_overridden
            digests: dict[str, str] = {}
            for name in (
                "query_digest",
                "results_digest",
                "content_digest",
                "item_digest",
                "input_state_digest",
                "assembled_context_digest",
                "output_state_digest",
            ):
                value = getattr(record, name, None)
                if isinstance(value, str):
                    digests[name] = value
            source_event_ids: tuple[str, ...] = ()
            retrieval_evidence_ids: tuple[str, ...] = ()
            if isinstance(record, ContextEvidenceRecord):
                source_event_ids = tuple(record.source_event_ids)
                retrieval_evidence_ids = tuple(record.retrieval_evidence_ids)
            observations.append(
                EvidenceObservation(
                    evidence_id=record.evidence_id,
                    kind=record.kind.value,
                    status=("historical_overridden" if is_overridden else "historical"),
                    capture_mode=record.capture_mode.value,
                    event_id=record.event_id,
                    node_execution_id=record.node_execution_id,
                    parent_node_execution_id=record.parent_node_execution_id,
                    truncated=record.truncated,
                    digests=digests or None,
                    source_event_ids=source_event_ids,
                    retrieval_evidence_ids=retrieval_evidence_ids,
                )
            )
        return (
            tuple(observations),
            "overridden" if overridden else "recorded",
            None,
        )

    def _load_fork_replay_context(
        self,
    ) -> tuple[
        ReplayProvenanceSummary | None,
        set[str],
        dict[str, dict[str, str | None]],
    ]:
        """Load fork provenance and map it to replay call evidence."""
        if self.source_path is None:
            return None, set(), {}
        try:
            from stepfork.fork.provenance import read_fork_provenance

            provenance = read_fork_provenance(self.source_path)
        except TraceStorageError as exc:
            self._provenance_error = str(exc)
            self._parent_bundle_verification = {
                "status": "unavailable",
                "reason": "fork provenance could not be read",
            }
            return (
                ReplayProvenanceSummary(
                    schema_version=None,
                    parent_run_id=None,
                    parent_bundle_digest=None,
                    fork_point_event_id=None,
                    fork_point_step=None,
                    overrides_applied=0,
                    override_records=[],
                    parent_bundle_verification=self._parent_bundle_verification,
                ),
                set(),
                {},
            )

        if provenance is None:
            self._parent_bundle_verification = {
                "status": "not_applicable",
                "reason": "trace has no fork provenance",
            }
            return None, set(), {}

        self._override_event_ids = set(provenance.overridden_event_ids)
        override_by_call_id: dict[str, dict[str, str | None]] = {}
        for record in provenance.override_records:
            call_event_id = self._call_event_id_for_output(record.event_id)
            if call_event_id is None:
                continue
            override_by_call_id[call_event_id] = {
                "original_output_digest": record.original_output_digest,
                "replacement_output_digest": record.replacement_output_digest,
            }

        verification = provenance.verification
        self._parent_bundle_verification = (
            verification.model_dump(mode="json", exclude_none=True)
            if verification is not None
            else None
        )
        provenance_summary = ReplayProvenanceSummary(
            schema_version=provenance.schema_version,
            parent_run_id=provenance.fork_info.parent_run_id,
            parent_bundle_digest=provenance.fork_info.parent_bundle_digest,
            fork_point_event_id=provenance.fork_info.fork_point_event_id,
            fork_point_step=provenance.fork_info.fork_point_step,
            overrides_applied=provenance.fork_info.overrides_applied,
            override_records=[
                record.model_dump(mode="json", exclude_none=True)
                for record in provenance.override_records
            ],
            parent_bundle_verification=self._parent_bundle_verification,
        )

        overridden_event_ids = set(provenance.overridden_event_ids)
        event_steps = {event.id: event.step for event in self.trace.events}
        overridden_steps = [
            event_steps[event_id]
            for event_id in overridden_event_ids
            if event_id in event_steps
        ]
        if not overridden_steps:
            return provenance_summary, set(), override_by_call_id
        first_overridden_step = min(overridden_steps)

        stale_output_event_ids = {
            event.id
            for event in self.trace.events
            if event.type in {EventType.TOOL_RESULT, EventType.LLM_RESPONSE}
            and event.step > first_overridden_step
            and event.id not in overridden_event_ids
        }
        stale_call_ids = {
            call.call_event_id
            for call in self.calls
            if self._result_event_id(call.call_event_id) in stale_output_event_ids
        }
        return provenance_summary, stale_call_ids, override_by_call_id

    def _result_event_id(self, call_event_id: str) -> str | None:
        children = [
            event
            for event in self.trace.events
            if event.parent_id == call_event_id
            and event.type in {EventType.TOOL_RESULT, EventType.LLM_RESPONSE}
        ]
        if children:
            return children[0].id
        return None

    def _call_event_id_for_output(self, output_event_id: str) -> str | None:
        for event in self.trace.events:
            if event.id == output_event_id:
                return event.parent_id
        return None

    def _evidence_for_call(
        self, expected: RecordedCall, *, live_llm: bool
    ) -> tuple[
        Literal["recorded", "potentially_stale", "freshly_executed", "unavailable"],
        str | None,
    ]:
        if live_llm or self.mode is ReplayPolicy.LIVE:
            return "freshly_executed", None
        if getattr(self, "_provenance_error", None):
            return "unavailable", self._provenance_error
        verification = getattr(self, "_parent_bundle_verification", None)
        if isinstance(verification, dict) and verification.get("status") == "mismatch":
            expected_digest = verification.get("expected_digest")
            actual_digest = verification.get("actual_digest")
            reason = "parent_bundle_digest_mismatch"
            if expected_digest or actual_digest:
                reason += (
                    f" (expected {expected_digest or '<none>'}, "
                    f"actual {actual_digest or '<none>'})"
                )
            return "unavailable", reason
        if expected.call_event_id in self._stale_output_call_ids:
            return (
                "potentially_stale",
                "recorded output was captured before an upstream fork override; "
                "replay substitution does not verify the modified path",
            )
        return "recorded", None


def _preview(value: JsonValue) -> str:
    """Return a short, sanitized, single-line preview of a JSON value."""
    try:
        text = canonical_json_bytes(value).decode("utf-8", errors="replace")
    except Exception:
        return "<unserializable>"
    if len(text) > PREVIEW_LIMIT:
        return f"{text[: PREVIEW_LIMIT - 1]}…"
    return text


def _fingerprint(value: JsonValue | None) -> str:
    if value is None:
        return "<none>"
    try:
        return hash_json(value)
    except Exception:
        return "<unavailable>"


def _recorded_input_fingerprint(expected: RecordedCall) -> str:
    if expected.input_hash is not None:
        return expected.input_hash
    computed = _fingerprint(expected.input)
    if computed == "<unavailable>":
        return "<legacy unavailable>"
    return f"{computed} (computed; recording had no stored input_hash)"


def _model_fingerprint(provider: str | None, model: str | None) -> str:
    return _fingerprint({"provider": provider, "model": model})


def _recorded_descriptor(expected: RecordedCall) -> str:
    if expected.kind == "tool":
        return f"tool name={expected.name!r}"
    return (
        f"llm provider={expected.provider!r} model={expected.model!r} "
        f"model_fingerprint={_model_fingerprint(expected.provider, expected.model)}"
    )


def _call_descriptor(
    *,
    kind: Literal["tool", "llm"],
    name: str | None,
    model: str | None,
    provider: str | None,
) -> str:
    if kind == "tool":
        return f"tool name={name!r}"
    return (
        f"llm provider={provider!r} model={model!r} "
        f"model_fingerprint={_model_fingerprint(provider, model)}"
    )


def _visible_frozen_calls(
    trace: Trace,
    calls: list[RecordedCall],
    *,
    live_llms: frozenset[str] = frozenset(),
) -> list[RecordedCall]:
    """Omit calls inside a frozen dependency body that cannot execute."""
    parents = {event.id: event.parent_id for event in trace.events}
    frozen_ids = {
        call.call_event_id
        for call in calls
        if not (call.kind == "llm" and call.label in live_llms)
    }
    visible: list[RecordedCall] = []
    for call in calls:
        parent = parents.get(call.call_event_id)
        seen: set[str] = set()
        nested = False
        while parent is not None and parent not in seen:
            if parent in frozen_ids:
                nested = True
                break
            seen.add(parent)
            parent = parents.get(parent)
        if not nested:
            visible.append(call)
    return visible
