"""Experimental dependency and tool-effect models for dependency-aware replay.

These models are deliberately additive: they do not change the trace event
contract, so existing ``.sftrace`` bundles keep loading unchanged. Dependency
metadata is stored in an optional ``dependencies.json`` sidecar and can also be
passed directly to the in-memory comparison APIs.

The model is conservative by design. A tool effect only proves independence for
the resource labels it explicitly names; it never proves that two real-world
side effects are interchangeable.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DependencyType(StrEnum):
    """Categories of happens-before relation between two recorded calls."""

    DATA = "data"
    SHARED_STATE = "shared_state"
    AUTHORIZATION = "authorization"
    EXPLICIT = "explicit"


class DependencyProvenance(StrEnum):
    """Where a dependency edge came from."""

    EXPLICIT = "explicit"
    EFFECT_DERIVED = "effect_derived"


class ComparisonMode(StrEnum):
    """Comparison strategy used by the experimental dependency comparator."""

    STRICT = "strict"
    DEPENDENCY_AWARE = "dependency-aware"


class ComparisonStatus(StrEnum):
    """Final outcome of a dependency-aware comparison."""

    PASSED = "passed"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


class Independence(StrEnum):
    """Whether two calls may be reordered without losing ordering evidence."""

    INDEPENDENT = "independent"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


class DependencyGraphError(ValueError):
    """Raised when a dependency graph is invalid (bad reference or cycle)."""


class DependencyMetadataError(ValueError):
    """Raised when dependency sidecar metadata cannot be read or validated."""


class DependencyEdge(BaseModel):
    """A declared happens-before relation between two recorded calls.

    ``source_call_id`` and ``target_call_id`` are event IDs from the baseline
    trace. They are never inferred from labels, ordinals, or timestamps.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_call_id: str = Field(min_length=1)
    target_call_id: str = Field(min_length=1)
    dependency_type: DependencyType
    resource: str | None = Field(default=None, min_length=1)
    provenance: DependencyProvenance = DependencyProvenance.EXPLICIT

    @model_validator(mode="after")
    def _source_and_target_must_differ(self) -> DependencyEdge:
        if self.source_call_id == self.target_call_id:
            raise ValueError("a dependency edge cannot point at the same call")
        return self


class ToolEffect(BaseModel):
    """Conservative declaration of a tool call's observable effects.

    A declaration is usable as evidence only when it is explicitly complete:
    either ``complete=True`` for a full effect declaration or ``read_only=True``
    for a call with no writes, external effects, or authorization requirements.
    Missing fields in a partial declaration are treated as unknown, not as
    empty sets. This prevents ``ToolEffect()`` and ``{"reads": ["x"]}`` from
    silently becoming read-only declarations.

    ``idempotent`` remains tri-state. A complete declaration with
    ``idempotent=None`` has known effects but unknown retry safety.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    reads: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    external_side_effect: bool = False
    idempotent: bool | None = None
    requires_authorization: tuple[str, ...] = ()
    unknown: bool = False
    complete: bool = False
    read_only: bool = False

    @field_validator("reads", "writes", "requires_authorization")
    @classmethod
    def _resources_must_be_non_empty(
        cls, value: tuple[str, ...]
    ) -> tuple[str, ...]:
        for resource in value:
            if not isinstance(resource, str) or not resource:
                raise ValueError("effect resources must be non-empty strings")
        return value

    @model_validator(mode="after")
    def _completeness_flags_must_be_consistent(self) -> ToolEffect:
        if self.unknown and (self.complete or self.read_only):
            raise ValueError(
                "a ToolEffect cannot be both unknown and complete/read-only"
            )
        if self.read_only:
            if self.writes or self.external_side_effect:
                raise ValueError(
                    "a read-only ToolEffect cannot declare writes or an "
                    "external side effect"
                )
            if self.requires_authorization:
                raise ValueError(
                    "a read-only ToolEffect cannot require authorization"
                )
            if self.idempotent is False:
                raise ValueError(
                    "a read-only ToolEffect cannot declare idempotent=false"
                )
        return self

    @property
    def is_complete(self) -> bool:
        """True when every effect dimension is explicitly declared."""
        return self.complete or self.read_only

    @property
    def is_read_only(self) -> bool:
        """True when a complete declaration establishes no side effects."""
        return (
            not self.unknown
            and self.is_complete
            and not self.writes
            and not self.external_side_effect
            and not self.requires_authorization
        )

    @property
    def has_unknown_effects(self) -> bool:
        """True when the declaration cannot be used to prove independence."""
        return self.unknown or not self.is_complete

    @property
    def has_unknown_idempotency(self) -> bool:
        """True when retry safety is not established by this declaration."""
        return not self.is_read_only and self.idempotent is None

    @property
    def declares_resources(self) -> bool:
        """True when at least one read or write resource was named."""
        return bool(self.reads or self.writes)


def reconcile_tool_effects(
    baseline: ToolEffect,
    candidate: ToolEffect,
    *,
    label: str | None = None,
) -> tuple[ToolEffect, list[str]]:
    """Reconcile one baseline/candidate effect pair conservatively.

    Reads, writes, external effects, and authorization requirements are
    monotonic constraints and are unioned. Unknown effects remain unknown.
    Idempotency is not monotonic: both sides must explicitly establish retry
    safety by declaring ``idempotent=True`` or ``read_only=True``, while either
    explicit ``False`` makes the result non-idempotent. Completeness is
    preserved only when both declarations are complete.

    The notes describe explicit contradictions where a complete candidate
    declaration omits a complete baseline hazard. The union remains in force;
    the note is diagnostic, not a downgrade.
    """
    notes: list[str] = []
    prefix = (
        f"Candidate effect declaration for {label!r} "
        if label
        else "Candidate effect declaration "
    )

    if baseline.is_complete and candidate.is_complete:
        missing_reads = set(baseline.reads) - set(candidate.reads)
        if missing_reads:
            notes.append(
                prefix
                + "omits baseline read(s): "
                + ", ".join(sorted(missing_reads))
            )
        missing_writes = set(baseline.writes) - set(candidate.writes)
        if missing_writes:
            notes.append(
                prefix
                + "omits baseline write(s): "
                + ", ".join(sorted(missing_writes))
            )
        missing_auth = set(baseline.requires_authorization) - set(
            candidate.requires_authorization
        )
        if missing_auth:
            notes.append(
                prefix
                + "omits baseline authorization requirement(s): "
                + ", ".join(sorted(missing_auth))
            )
        if baseline.external_side_effect and not candidate.external_side_effect:
            notes.append(
                prefix + "omits a baseline external side effect declaration"
            )
        if (
            baseline.idempotent is not None
            and candidate.idempotent is not None
            and baseline.idempotent is not candidate.idempotent
        ):
            notes.append(
                prefix
                + "conflicts with the baseline idempotency declaration; "
                "non-idempotency is retained"
            )
        elif baseline.idempotent is False and candidate.idempotent is not False:
            notes.append(prefix + "does not preserve baseline idempotent=false")
        if candidate.read_only and (
            baseline.writes
            or baseline.external_side_effect
            or baseline.requires_authorization
        ):
            notes.append(
                prefix
                + "claims read-only while the baseline declares side effects; "
                "baseline constraints are retained"
            )

    reads = tuple(sorted(set(baseline.reads) | set(candidate.reads)))
    writes = tuple(sorted(set(baseline.writes) | set(candidate.writes)))
    authorization = tuple(
        sorted(
            set(baseline.requires_authorization)
            | set(candidate.requires_authorization)
        )
    )
    external = baseline.external_side_effect or candidate.external_side_effect
    unknown = (
        baseline.unknown
        or candidate.unknown
        or not (baseline.is_complete and candidate.is_complete)
    )
    complete = baseline.is_complete and candidate.is_complete and not unknown

    if baseline.idempotent is False or candidate.idempotent is False:
        idempotent: bool | None = False
    elif (
        (baseline.idempotent is True or baseline.is_read_only)
        and (candidate.idempotent is True or candidate.is_read_only)
    ):
        idempotent = True
    else:
        idempotent = None

    merged = ToolEffect(
        reads=reads,
        writes=writes,
        external_side_effect=external,
        idempotent=idempotent,
        requires_authorization=authorization,
        unknown=unknown,
        complete=complete,
    )
    return merged, notes


class RetryInfo(BaseModel):
    """Optional metadata describing a retry attempt for one call event."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    retry_of: str | None = Field(default=None, min_length=1)
    attempt: int = Field(default=1, ge=1)
    reason: str | None = Field(default=None, min_length=1)
    timed_out: bool = False

    @property
    def is_retry(self) -> bool:
        """True when the metadata identifies the call as a retry attempt."""
        return self.attempt > 1 or self.retry_of is not None


class TraceDependencyMetadata(BaseModel):
    """Sidecar metadata attached to a trace for dependency-aware comparison.

    ``effects`` and ``retries`` are keyed by recorded call event ID.
    ``tool_effects`` are tool-name defaults used when a call has no specific
    declaration. Call-specific declarations always win.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["0.1", "0.2"] = "0.2"
    effects: dict[str, ToolEffect] = Field(default_factory=dict)
    tool_effects: dict[str, ToolEffect] = Field(default_factory=dict)
    retries: dict[str, RetryInfo] = Field(default_factory=dict)
    dependencies: list[DependencyEdge] = Field(default_factory=list)

    @field_validator("effects", "tool_effects", "retries")
    @classmethod
    def _keys_must_be_non_empty(cls, value: dict[str, object]) -> dict[str, object]:
        for key in value:
            if not isinstance(key, str) or not key:
                raise ValueError("metadata keys must be non-empty strings")
        return value

    @model_validator(mode="after")
    def _dependencies_must_be_unique(self) -> TraceDependencyMetadata:
        seen: set[tuple[str, str, str, str | None]] = set()
        for edge in self.dependencies:
            key = (
                edge.source_call_id,
                edge.target_call_id,
                edge.dependency_type.value,
                edge.resource,
            )
            if key in seen:
                raise ValueError(
                    "duplicate dependency edge for "
                    f"{edge.source_call_id!r} -> {edge.target_call_id!r}"
                )
            seen.add(key)
        return self

    def effect_for(
        self, *, call_event_id: str, tool_name: str
    ) -> ToolEffect | None:
        """Resolve a call-specific effect, then a tool-name default."""
        specific = self.effects.get(call_event_id)
        if specific is not None:
            return specific
        return self.tool_effects.get(tool_name)

    def retry_for(self, call_event_id: str) -> RetryInfo | None:
        """Return retry metadata for a call event, if any."""
        return self.retries.get(call_event_id)


class MatchedCallPair(BaseModel):
    """One baseline call paired with its candidate equivalent."""

    model_config = ConfigDict(extra="forbid")

    baseline_index: int = Field(ge=0)
    candidate_index: int = Field(ge=0)
    baseline_call_id: str
    candidate_call_id: str
    kind: Literal["tool", "llm"]
    label: str


class ReorderedCall(BaseModel):
    """A matched call whose relative position changed."""

    model_config = ConfigDict(extra="forbid")

    baseline_index: int = Field(ge=0)
    candidate_index: int = Field(ge=0)
    label: str
    kind: Literal["tool", "llm"]
    allowed: bool
    reason: str


class DependencyEdgeReport(BaseModel):
    """Validation result for one dependency edge."""

    model_config = ConfigDict(extra="forbid")

    edge: DependencyEdge
    status: Literal["validated", "violated", "unresolved"]
    source_index: int | None = Field(default=None, ge=0)
    target_index: int | None = Field(default=None, ge=0)
    candidate_source_index: int | None = Field(default=None, ge=0)
    candidate_target_index: int | None = Field(default=None, ge=0)
    message: str


class CallIssue(BaseModel):
    """A missing, duplicated, unexpected, or changed call."""

    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "missing", "duplicate", "unexpected", "changed", "retry_violation"
    ]
    label: str
    kind: Literal["tool", "llm"] = "tool"
    baseline_index: int | None = Field(default=None, ge=0)
    candidate_index: int | None = Field(default=None, ge=0)
    call_id: str | None = None
    fields: list[str] = Field(default_factory=list)
    message: str
    uncertain: bool = False


class SideEffectConflict(BaseModel):
    """Two calls whose declared effects conflict if reordered."""

    model_config = ConfigDict(extra="forbid")

    resource: str
    first_label: str
    second_label: str
    baseline_first_index: int = Field(ge=0)
    baseline_second_index: int = Field(ge=0)
    conflict: Literal["read_after_write", "write_after_write", "authorization"]
    message: str


class RetryFinding(BaseModel):
    """How a repeated or retried call was classified."""

    model_config = ConfigDict(extra="forbid")

    label: str
    baseline_index: int | None = Field(default=None, ge=0)
    candidate_index: int | None = Field(default=None, ge=0)
    retry_of: str | None = None
    idempotent: bool | None = None
    allowed: bool
    uncertain: bool = False
    reason: str


class DependencyComparisonResult(BaseModel):
    """Machine-readable result of a dependency-aware trace comparison."""

    model_config = ConfigDict(extra="forbid")

    mode: ComparisonMode
    status: ComparisonStatus
    equivalent: bool
    baseline_calls: int = Field(ge=0)
    candidate_calls: int = Field(ge=0)
    matched: list[MatchedCallPair] = Field(default_factory=list)
    reordered: list[ReorderedCall] = Field(default_factory=list)
    validated_edges: list[DependencyEdge] = Field(default_factory=list)
    violated_edges: list[DependencyEdgeReport] = Field(default_factory=list)
    unresolved_edges: list[DependencyEdgeReport] = Field(default_factory=list)
    unknown_effects: list[str] = Field(default_factory=list)
    side_effect_conflicts: list[SideEffectConflict] = Field(default_factory=list)
    missing_calls: list[CallIssue] = Field(default_factory=list)
    duplicate_calls: list[CallIssue] = Field(default_factory=list)
    unexpected_calls: list[CallIssue] = Field(default_factory=list)
    changed_calls: list[CallIssue] = Field(default_factory=list)
    retry_findings: list[RetryFinding] = Field(default_factory=list)
    graph_errors: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(default_factory=list)

    def format_diagnostics(self) -> str:
        """Return a single human-readable diagnostic block."""
        lines = [*self.diagnostics, *self.uncertainty_notes]
        return "\n\n".join(lines)
