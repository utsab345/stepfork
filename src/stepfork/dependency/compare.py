"""Experimental dependency-aware comparison of two recorded agent traces."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from stepfork.dependency.graph import DependencyGraph, build_dependency_graph
from stepfork.dependency.metadata import (
    load_dependency_metadata,
    validate_dependency_metadata,
)
from stepfork.dependency.models import (
    CallIssue,
    ComparisonMode,
    ComparisonStatus,
    DependencyComparisonResult,
    DependencyEdge,
    DependencyEdgeReport,
    DependencyGraphError,
    DependencyProvenance,
    DependencyType,
    Independence,
    MatchedCallPair,
    ReorderedCall,
    RetryFinding,
    RetryInfo,
    SideEffectConflict,
    ToolEffect,
    TraceDependencyMetadata,
    reconcile_tool_effects,
)
from stepfork.diff.compare import first_difference, values_equal
from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.models import JsonValue, Trace

TraceInput = str | Path | Trace


def compare_traces_dependency_aware(
    baseline: TraceInput,
    candidate: TraceInput,
    *,
    baseline_metadata: TraceDependencyMetadata | None = None,
    candidate_metadata: TraceDependencyMetadata | None = None,
    allow_unverified_dependency_metadata: bool = False,
) -> DependencyComparisonResult:
    """Compare candidate behavior to a baseline using causal dependencies.

    This comparison accepts harmless reordering only when declared tool effects
    establish independence. It never infers dependencies from call IDs,
    labels, timestamps, or ordinal position.
    """
    baseline_trace = _load_trace(baseline)
    candidate_trace = _load_trace(candidate)
    if baseline_metadata is None and isinstance(baseline, str | Path):
        baseline_metadata = _load_metadata(
            baseline,
            allow_unverified=allow_unverified_dependency_metadata,
        )
    if candidate_metadata is None and isinstance(candidate, str | Path):
        candidate_metadata = _load_metadata(
            candidate,
            allow_unverified=allow_unverified_dependency_metadata,
        )

    baseline_calls = extract_recorded_calls(baseline_trace)
    candidate_calls = extract_recorded_calls(candidate_trace)

    graph_errors: list[str] = []
    graph_errors.extend(
        validate_dependency_metadata(baseline_trace, baseline_metadata)
    )
    graph_errors.extend(
        validate_dependency_metadata(candidate_trace, candidate_metadata)
    )
    if graph_errors:
        return _failed_graph_result(
            baseline_calls=baseline_calls,
            candidate_calls=candidate_calls,
            message="dependency metadata references unknown calls",
            graph_errors=graph_errors,
        )

    return _ComparisonBuilder(
        baseline_calls=baseline_calls,
        candidate_calls=candidate_calls,
        baseline_metadata=baseline_metadata,
        candidate_metadata=candidate_metadata,
    ).build()


class _ComparisonBuilder:
    """Mutable working state for one dependency-aware comparison."""

    def __init__(
        self,
        *,
        baseline_calls: list[RecordedCall],
        candidate_calls: list[RecordedCall],
        baseline_metadata: TraceDependencyMetadata | None,
        candidate_metadata: TraceDependencyMetadata | None,
    ) -> None:
        self.baseline_calls = baseline_calls
        self.candidate_calls = candidate_calls
        self.baseline_metadata = baseline_metadata
        self.candidate_metadata = candidate_metadata
        self.graph: DependencyGraph | None = None
        self.graph_errors: list[str] = []

        self.matched: list[MatchedCallPair] = []
        self.baseline_to_candidate: dict[int, int] = {}
        self.candidate_to_baseline: dict[int, int] = {}
        self.reordered: list[ReorderedCall] = []
        self.validated_edges: list[DependencyEdge] = []
        self.violated_edges: list[DependencyEdgeReport] = []
        self.unresolved_edges: list[DependencyEdgeReport] = []
        self.unknown_effects: list[str] = []
        self.side_effect_conflicts: list[SideEffectConflict] = []
        self.missing_calls: list[CallIssue] = []
        self.duplicate_calls: list[CallIssue] = []
        self.unexpected_calls: list[CallIssue] = []
        self.changed_calls: list[CallIssue] = []
        self.retry_findings: list[RetryFinding] = []
        self.diagnostics: list[str] = []
        self.uncertainty_notes: list[str] = []
        self._fatal = False
        self._uncertain = False
        self._side_effect_keys: set[tuple[str, int, int]] = set()
        self._classified_retries: set[int] = set()
        self._resolved_effects: dict[int, ToolEffect | None] = {}

    def build(self) -> DependencyComparisonResult:
        _exact_pairs, changed_pairs, extra_candidates = self._match_calls()
        self._reconcile_effects()
        self._record_changed(changed_pairs)
        self._record_extras(extra_candidates)
        self._record_matched_retries()
        self._record_missing()
        if self._build_graph():
            self._validate_dependencies()
            self._detect_reordering()
        self._note_unknown_effects()

        if self.graph_errors:
            self._fatal = True
            for message in self.graph_errors:
                self.diagnostics.append(f"FAIL: {message}")

        status = ComparisonStatus.PASSED
        if self._fatal:
            status = ComparisonStatus.FAILED
        elif self._uncertain:
            status = ComparisonStatus.UNCERTAIN

        return DependencyComparisonResult(
            mode=ComparisonMode.DEPENDENCY_AWARE,
            status=status,
            equivalent=status is ComparisonStatus.PASSED,
            baseline_calls=len(self.baseline_calls),
            candidate_calls=len(self.candidate_calls),
            matched=self.matched,
            reordered=self.reordered,
            validated_edges=self.validated_edges,
            violated_edges=self.violated_edges,
            unresolved_edges=self.unresolved_edges,
            unknown_effects=self.unknown_effects,
            side_effect_conflicts=self.side_effect_conflicts,
            missing_calls=self.missing_calls,
            duplicate_calls=self.duplicate_calls,
            unexpected_calls=self.unexpected_calls,
            changed_calls=self.changed_calls,
            retry_findings=self.retry_findings,
            graph_errors=self.graph_errors,
            diagnostics=self.diagnostics,
            uncertainty_notes=self.uncertainty_notes,
        )

    # ------------------------------------------------------------------
    # Matching

    def _match_calls(
        self,
    ) -> tuple[
        list[tuple[int, int]],
        list[tuple[int, int]],
        list[int],
    ]:
        unmatched_baseline = set(range(len(self.baseline_calls)))
        exact_pairs: list[tuple[int, int]] = []

        for candidate_index, candidate in enumerate(self.candidate_calls):
            signature = _behavior_signature(candidate)
            match = next(
                (
                    baseline_index
                    for baseline_index in sorted(unmatched_baseline)
                    if _behavior_signature(self.baseline_calls[baseline_index])
                    == signature
                ),
                None,
            )
            if match is None:
                continue
            unmatched_baseline.remove(match)
            exact_pairs.append((match, candidate_index))
            self._pair(match, candidate_index)

        remaining_candidate = [
            index
            for index in range(len(self.candidate_calls))
            if index not in self.candidate_to_baseline
        ]
        changed_pairs: list[tuple[int, int]] = []
        for candidate_index in remaining_candidate:
            candidate = self.candidate_calls[candidate_index]
            shape = _shape_signature(candidate)
            match = next(
                (
                    baseline_index
                    for baseline_index in sorted(unmatched_baseline)
                    if _shape_signature(self.baseline_calls[baseline_index])
                    == shape
                ),
                None,
            )
            if match is None:
                continue
            unmatched_baseline.remove(match)
            changed_pairs.append((match, candidate_index))
            self._pair(match, candidate_index)

        extras = [
            index
            for index in range(len(self.candidate_calls))
            if index not in self.candidate_to_baseline
        ]
        return exact_pairs, changed_pairs, extras

    def _pair(self, baseline_index: int, candidate_index: int) -> None:
        baseline = self.baseline_calls[baseline_index]
        candidate = self.candidate_calls[candidate_index]
        self.baseline_to_candidate[baseline_index] = candidate_index
        self.candidate_to_baseline[candidate_index] = baseline_index
        self.matched.append(
            MatchedCallPair(
                baseline_index=baseline_index,
                candidate_index=candidate_index,
                baseline_call_id=baseline.call_event_id,
                candidate_call_id=candidate.call_event_id,
                kind=baseline.kind,
                label=baseline.label,
            )
        )

    def _record_changed(self, changed_pairs: list[tuple[int, int]]) -> None:
        for baseline_index, candidate_index in changed_pairs:
            baseline = self.baseline_calls[baseline_index]
            candidate = self.candidate_calls[candidate_index]
            fields = _changed_fields(baseline, candidate)
            retry = self._retry_for_candidate(candidate)
            if retry is not None and retry.is_retry:
                self._classified_retries.add(candidate_index)
                reason = (
                    "retry changed arguments"
                    if not values_equal(baseline.input, candidate.input)
                    else "retry produced a different outcome"
                )
                self.retry_findings.append(
                    RetryFinding(
                        label=candidate.label,
                        baseline_index=baseline_index,
                        candidate_index=candidate_index,
                        retry_of=retry.retry_of,
                        idempotent=self._idempotency_for(baseline_index),
                        allowed=False,
                        reason=reason,
                    )
                )
                self._add_changed_issue(
                    baseline_index,
                    candidate_index,
                    fields,
                    f"Retry for {baseline.label!r} {reason}.",
                    category="retry_violation",
                )
            else:
                self._add_changed_issue(
                    baseline_index,
                    candidate_index,
                    fields,
                    f"Call {baseline.label!r} behavior changed "
                    f"(fields: {', '.join(fields) or 'unknown'}).",
                )

    def _add_changed_issue(
        self,
        baseline_index: int,
        candidate_index: int,
        fields: list[str],
        message: str,
        *,
        category: Literal[
            "missing", "duplicate", "unexpected", "changed", "retry_violation"
        ] = "changed",
    ) -> None:
        baseline = self.baseline_calls[baseline_index]
        issue = CallIssue(
            category=category,
            label=baseline.label,
            kind=baseline.kind,
            baseline_index=baseline_index,
            candidate_index=candidate_index,
            call_id=baseline.call_event_id,
            fields=fields,
            message=message,
        )
        self.changed_calls.append(issue)
        self.diagnostics.append(f"FAIL: {message}")
        self._fatal = True

    # ------------------------------------------------------------------
    # Retry and duplicate handling

    def _record_matched_retries(self) -> None:
        for baseline_index, candidate_index in sorted(
            self.baseline_to_candidate.items()
        ):
            if candidate_index in self._classified_retries:
                continue
            candidate = self.candidate_calls[candidate_index]
            retry = self._retry_for_candidate(candidate)
            if retry is None or not retry.is_retry:
                continue
            self._classified_retries.add(candidate_index)
            effect = self._resolve_effect(baseline_index)
            if effect is None or effect.has_unknown_effects:
                self.retry_findings.append(
                    RetryFinding(
                        label=candidate.label,
                        baseline_index=baseline_index,
                        candidate_index=candidate_index,
                        retry_of=retry.retry_of,
                        allowed=False,
                        uncertain=True,
                        reason=(
                            "retry metadata is present but idempotency is not "
                            "declared"
                        ),
                    )
                )
                self._uncertainty(
                    f"Retry for {candidate.label!r} is declared but cannot be "
                    "verified as safe: no idempotency declaration."
                )
                continue
            if effect.idempotent is True or effect.is_read_only:
                reason = (
                    "retry of a read-only operation"
                    if effect.is_read_only
                    else "retry of an idempotent operation"
                )
                self.retry_findings.append(
                    RetryFinding(
                        label=candidate.label,
                        baseline_index=baseline_index,
                        candidate_index=candidate_index,
                        retry_of=retry.retry_of,
                        idempotent=effect.idempotent,
                        allowed=True,
                        reason=reason,
                    )
                )
                self.diagnostics.append(
                    f"PASS: Retry of {candidate.label!r} permitted ({reason})."
                )
                continue
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=baseline_index,
                    candidate_index=candidate_index,
                    retry_of=retry.retry_of,
                    idempotent=effect.idempotent,
                    allowed=False,
                    reason="retry of a non-idempotent operation",
                )
            )
            self._fatal_retry(
                candidate_index,
                candidate,
                baseline_index,
                "retry of a non-idempotent operation",
            )

    def _record_extras(self, extras: list[int]) -> None:
        for candidate_index in extras:
            candidate = self.candidate_calls[candidate_index]
            retry = self._retry_for_candidate(candidate)
            if retry is not None and retry.is_retry:
                self._classify_retry(candidate_index, candidate, retry)
                continue

            duplicate_of = self._duplicate_target(candidate)
            if duplicate_of is not None:
                self._classify_duplicate(candidate_index, candidate, duplicate_of)
                continue

            self._unexpected(candidate_index, candidate)

    def _classify_retry(
        self,
        candidate_index: int,
        candidate: RecordedCall,
        retry: RetryInfo,
    ) -> None:
        self._classified_retries.add(candidate_index)
        target_index = self._retry_target(candidate, retry)
        if target_index is None:
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    candidate_index=candidate_index,
                    retry_of=retry.retry_of,
                    allowed=False,
                    uncertain=True,
                    reason="retry metadata does not identify a recorded baseline call",
                )
            )
            self.unexpected_calls.append(
                CallIssue(
                    category="unexpected",
                    label=candidate.label,
                    kind=candidate.kind,
                    candidate_index=candidate_index,
                    call_id=candidate.call_event_id,
                    message=(
                        f"Retry for {candidate.label!r} cannot be tied to a "
                        "baseline call; retry safety is unknown."
                    ),
                    uncertain=True,
                )
            )
            self._uncertainty(
                f"Retry for {candidate.label!r} cannot be tied to a baseline "
                "call; duplicate side effects cannot be ruled out."
            )
            return

        baseline = self.baseline_calls[target_index]
        if not values_equal(baseline.input, candidate.input):
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    retry_of=baseline.call_event_id,
                    idempotent=self._idempotency_for(target_index),
                    allowed=False,
                    reason="retry changed arguments",
                )
            )
            self._fatal_retry(
                candidate_index,
                candidate,
                target_index,
                "retry changed arguments",
            )
            return

        effect = self._resolve_effect(target_index)
        if effect is None or effect.has_unknown_effects:
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    retry_of=baseline.call_event_id,
                    idempotent=None,
                    allowed=False,
                    uncertain=True,
                    reason=(
                        "no idempotency declaration; duplicate external "
                        "execution cannot be ruled out"
                    ),
                )
            )
            self.duplicate_calls.append(
                CallIssue(
                    category="duplicate",
                    label=candidate.label,
                    kind=candidate.kind,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    call_id=candidate.call_event_id,
                    message=(
                        f"Retry for {candidate.label!r} cannot be verified as "
                        "safe: no idempotency declaration."
                    ),
                    uncertain=True,
                )
            )
            self._uncertainty(
                f"Retry for {candidate.label!r} cannot be verified as safe: "
                "no tool-effect or idempotency declaration."
            )
            return

        if effect.idempotent is True or effect.is_read_only:
            reason = (
                "retry of a read-only operation"
                if effect.is_read_only
                else "retry of an idempotent operation"
            )
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    retry_of=baseline.call_event_id,
                    idempotent=effect.idempotent,
                    allowed=True,
                    reason=reason,
                )
            )
            self.diagnostics.append(
                f"PASS: Retry of {candidate.label!r} permitted ({reason})."
            )
            return

        self.retry_findings.append(
            RetryFinding(
                label=candidate.label,
                baseline_index=target_index,
                candidate_index=candidate_index,
                retry_of=baseline.call_event_id,
                idempotent=effect.idempotent,
                allowed=False,
                reason="retry of a non-idempotent operation",
            )
        )
        self._fatal_retry(
            candidate_index,
            candidate,
            target_index,
            "retry of a non-idempotent operation",
        )

    def _classify_duplicate(
        self,
        candidate_index: int,
        candidate: RecordedCall,
        target_index: int,
    ) -> None:
        effect = self._resolve_effect(target_index)
        if effect is None or effect.has_unknown_effects:
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    idempotent=None,
                    allowed=False,
                    uncertain=True,
                    reason=(
                        "duplicate call without retry metadata or idempotency "
                        "declaration"
                    ),
                )
            )
            self.duplicate_calls.append(
                CallIssue(
                    category="duplicate",
                    label=candidate.label,
                    kind=candidate.kind,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    call_id=candidate.call_event_id,
                    message=(
                        f"Duplicate call {candidate.label!r} cannot be verified "
                        "as safe: effects are unknown."
                    ),
                    uncertain=True,
                )
            )
            self._uncertainty(
                f"Duplicate call {candidate.label!r} cannot be classified: "
                "effects are unknown."
            )
            return

        if effect.idempotent is True or effect.is_read_only:
            reason = (
                "duplicate read-only call"
                if effect.is_read_only
                else "duplicate idempotent call"
            )
            self.retry_findings.append(
                RetryFinding(
                    label=candidate.label,
                    baseline_index=target_index,
                    candidate_index=candidate_index,
                    idempotent=effect.idempotent,
                    allowed=True,
                    reason=reason,
                )
            )
            self.diagnostics.append(
                f"PASS: Duplicate call {candidate.label!r} permitted ({reason})."
            )
            return

        self.retry_findings.append(
            RetryFinding(
                label=candidate.label,
                baseline_index=target_index,
                candidate_index=candidate_index,
                idempotent=effect.idempotent,
                allowed=False,
                reason="duplicate non-idempotent operation",
            )
        )
        message = (
            f"Duplicate non-idempotent operation {candidate.label!r}: the "
            "effect declares idempotent=false"
        )
        if effect.external_side_effect:
            message += " or an external side effect"
        self.duplicate_calls.append(
            CallIssue(
                category="duplicate",
                label=candidate.label,
                kind=candidate.kind,
                baseline_index=target_index,
                candidate_index=candidate_index,
                call_id=candidate.call_event_id,
                message=message + ".",
            )
        )
        self.diagnostics.append(f"FAIL: {message}.")
        self._fatal = True

    def _fatal_retry(
        self,
        candidate_index: int,
        candidate: RecordedCall,
        baseline_index: int,
        reason: str,
    ) -> None:
        self.changed_calls.append(
            CallIssue(
                category="retry_violation",
                label=candidate.label,
                kind=candidate.kind,
                baseline_index=baseline_index,
                candidate_index=candidate_index,
                call_id=candidate.call_event_id,
                message=f"Retry for {candidate.label!r}: {reason}.",
            )
        )
        self.diagnostics.append(
            f"FAIL: Retry for {candidate.label!r} rejected: {reason}."
        )
        self._fatal = True

    def _unexpected(self, candidate_index: int, candidate: RecordedCall) -> None:
        message = (
            f"Unexpected call {candidate.label!r} at candidate position "
            f"{candidate_index + 1} has no baseline equivalent."
        )
        self.unexpected_calls.append(
            CallIssue(
                category="unexpected",
                label=candidate.label,
                kind=candidate.kind,
                candidate_index=candidate_index,
                call_id=candidate.call_event_id,
                message=message,
            )
        )
        self.diagnostics.append(f"FAIL: {message}")
        self._fatal = True

    def _duplicate_target(self, candidate: RecordedCall) -> int | None:
        signature = _behavior_signature(candidate)
        for baseline_index, baseline in enumerate(self.baseline_calls):
            if _behavior_signature(baseline) == signature:
                return baseline_index
        identity = _identity_signature(candidate)
        for baseline_index, baseline in enumerate(self.baseline_calls):
            if _identity_signature(baseline) == identity:
                return baseline_index
        return None

    def _retry_target(
        self, candidate: RecordedCall, retry: RetryInfo
    ) -> int | None:
        if retry.retry_of is not None:
            for index, prior in enumerate(self.candidate_calls):
                if prior.call_event_id == retry.retry_of:
                    mapped = self.candidate_to_baseline.get(index)
                    if mapped is not None:
                        return mapped
            for index, baseline in enumerate(self.baseline_calls):
                if baseline.call_event_id == retry.retry_of:
                    return index
        identity = _identity_signature(candidate)
        for index, baseline in enumerate(self.baseline_calls):
            if _identity_signature(baseline) == identity:
                return index
        return None

    def _record_missing(self) -> None:
        matched_baseline = set(self.baseline_to_candidate)
        for baseline_index, baseline in enumerate(self.baseline_calls):
            if baseline_index in matched_baseline:
                continue
            message = (
                f"Missing call {baseline.label!r}: baseline position "
                f"{baseline_index + 1} has no candidate equivalent."
            )
            self.missing_calls.append(
                CallIssue(
                    category="missing",
                    label=baseline.label,
                    kind=baseline.kind,
                    baseline_index=baseline_index,
                    call_id=baseline.call_event_id,
                    message=message,
                )
            )
            self.diagnostics.append(f"FAIL: {message}")
            self._fatal = True

    # ------------------------------------------------------------------
    # Dependency graph

    def _build_graph(self) -> bool:
        effects = {
            index: self._resolve_effect(index)
            for index in range(len(self.baseline_calls))
        }
        candidate_edges = self._candidate_dependency_edges()
        if self.graph_errors:
            return False
        metadata = self.baseline_metadata
        if candidate_edges:
            if metadata is None:
                metadata = TraceDependencyMetadata(dependencies=candidate_edges)
            else:
                metadata = metadata.model_copy(
                    update={
                        "dependencies": [
                            *metadata.dependencies,
                            *candidate_edges,
                        ]
                    }
                )
        try:
            graph = build_dependency_graph(
                self.baseline_calls,
                metadata,
                effect_overrides=effects,
            )
        except DependencyGraphError as exc:
            self.graph_errors.append(f"dependency graph is invalid: {exc}")
            return False

        self.graph = graph
        self.graph_errors.extend(_baseline_order_errors(graph))
        return True

    def _candidate_dependency_edges(self) -> list[DependencyEdge]:
        if self.candidate_metadata is None:
            return []

        candidate_indexes = {
            call.call_event_id: index
            for index, call in enumerate(self.candidate_calls)
        }
        edges: list[DependencyEdge] = []
        for edge in self.candidate_metadata.dependencies:
            source_candidate = candidate_indexes[edge.source_call_id]
            target_candidate = candidate_indexes[edge.target_call_id]
            source_baseline = self.candidate_to_baseline.get(source_candidate)
            target_baseline = self.candidate_to_baseline.get(target_candidate)
            if source_baseline is None or target_baseline is None:
                self.graph_errors.append(
                    "candidate dependency cannot be reconciled because an "
                    "endpoint has no matched baseline call"
                )
                continue
            edges.append(
                edge.model_copy(
                    update={
                        "source_call_id": self.baseline_calls[
                            source_baseline
                        ].call_event_id,
                        "target_call_id": self.baseline_calls[
                            target_baseline
                        ].call_event_id,
                    }
                )
            )
        return edges

    def _require_graph(self) -> DependencyGraph:
        if self.graph is None:
            raise RuntimeError("dependency graph has not been built")
        return self.graph

    # ------------------------------------------------------------------
    # Dependency edge validation

    def _validate_dependencies(self) -> None:
        graph = self._require_graph()
        for edge in graph.edges:
            source_index = graph.position(edge.source_call_id)
            target_index = graph.position(edge.target_call_id)
            if edge in graph.baseline_order_violations:
                self._edge_report(
                    self.unresolved_edges,
                    edge,
                    source_index,
                    target_index,
                    None,
                    None,
                    "the recorded baseline order already contradicts this "
                    "declared dependency",
                )
                self._fatal = True
                continue

            candidate_source = self.baseline_to_candidate.get(source_index)
            candidate_target = self.baseline_to_candidate.get(target_index)
            if candidate_source is None or candidate_target is None:
                self._edge_report(
                    self.unresolved_edges,
                    edge,
                    source_index,
                    target_index,
                    candidate_source,
                    candidate_target,
                    "one endpoint is missing or changed in the candidate",
                )
                self._fatal = True
                continue

            if candidate_source >= candidate_target:
                report = self._edge_report(
                    self.violated_edges,
                    edge,
                    source_index,
                    target_index,
                    candidate_source,
                    candidate_target,
                    "the candidate executed the target before its required source",
                )
                self.diagnostics.append(_dependency_violation_diagnostic(report))
                self._fatal = True
                continue

            self.validated_edges.append(edge)

    def _edge_report(
        self,
        bucket: list[DependencyEdgeReport],
        edge: DependencyEdge,
        source_index: int,
        target_index: int,
        candidate_source: int | None,
        candidate_target: int | None,
        message: str,
    ) -> DependencyEdgeReport:
        report = DependencyEdgeReport(
            edge=edge,
            status="unresolved"
            if bucket is self.unresolved_edges
            else "violated",
            source_index=source_index,
            target_index=target_index,
            candidate_source_index=candidate_source,
            candidate_target_index=candidate_target,
            message=message,
        )
        bucket.append(report)
        if bucket is self.unresolved_edges:
            self.diagnostics.append(
                "FAIL: Dependency edge could not be validated: "
                f"{self.baseline_calls[source_index].label!r} -> "
                f"{self.baseline_calls[target_index].label!r}: {message}."
            )
        return report

    # ------------------------------------------------------------------
    # Reordering

    def _detect_reordering(self) -> None:
        self._require_graph()
        matched = sorted(self.baseline_to_candidate.items())
        reported: set[int] = set()
        for offset, (first_baseline, first_candidate) in enumerate(matched):
            for second_baseline, second_candidate in matched[offset + 1 :]:
                if first_candidate <= second_candidate:
                    continue
                self._check_reordered_pair(
                    first_baseline,
                    second_baseline,
                    first_candidate,
                    second_candidate,
                    reported,
                )

    def _check_reordered_pair(
        self,
        first_baseline: int,
        second_baseline: int,
        first_candidate: int,
        second_candidate: int,
        reported: set[int],
    ) -> None:
        graph = self._require_graph()
        verdict = graph.independence(first_baseline, second_baseline)
        first = self.baseline_calls[first_baseline]
        second = self.baseline_calls[second_baseline]

        if graph.has_edge_between(first_baseline, second_baseline):
            reason = (
                "a declared or effect-derived dependency requires the recorded "
                "order; the edge violation is reported separately"
            )
            self._add_reordered(
                first_baseline,
                first_candidate,
                first,
                allowed=False,
                reason=reason,
                reported=reported,
            )
            self._add_reordered(
                second_baseline,
                second_candidate,
                second,
                allowed=False,
                reason=reason,
                reported=reported,
            )
            return

        if verdict.status is Independence.INDEPENDENT:
            reason = verdict.reason
            self._add_reordered(
                first_baseline,
                first_candidate,
                first,
                allowed=True,
                reason=reason,
                reported=reported,
            )
            self._add_reordered(
                second_baseline,
                second_candidate,
                second,
                allowed=True,
                reason=reason,
                reported=reported,
            )
            return

        if verdict.status is Independence.CONFLICT:
            resource = verdict.resource or "unknown"
            key = (resource, first_baseline, second_baseline)
            if key not in self._side_effect_keys:
                self._side_effect_keys.add(key)
                message = (
                    f"Cannot reorder {first.label!r} across {second.label!r}: "
                    f"{verdict.reason}."
                )
                self.side_effect_conflicts.append(
                    SideEffectConflict(
                        resource=resource,
                        first_label=first.label,
                        second_label=second.label,
                        baseline_first_index=first_baseline,
                        baseline_second_index=second_baseline,
                        conflict=_conflict_kind(verdict.reason),
                        message=message,
                    )
                )
                self.diagnostics.append(f"FAIL: {message}")
                self._fatal = True
        else:
            self._uncertainty(
                f"Cannot establish that {first.label!r} and {second.label!r} "
                f"are independent: {verdict.reason}. Reordering is not accepted."
            )

        self._add_reordered(
            first_baseline,
            first_candidate,
            first,
            allowed=False,
            reason=verdict.reason,
            reported=reported,
        )
        self._add_reordered(
            second_baseline,
            second_candidate,
            second,
            allowed=False,
            reason=verdict.reason,
            reported=reported,
        )

    def _add_reordered(
        self,
        baseline_index: int,
        candidate_index: int,
        call: RecordedCall,
        *,
        allowed: bool,
        reason: str,
        reported: set[int],
    ) -> None:
        if baseline_index in reported:
            return
        reported.add(baseline_index)
        self.reordered.append(
            ReorderedCall(
                baseline_index=baseline_index,
                candidate_index=candidate_index,
                label=call.label,
                kind=call.kind,
                allowed=allowed,
                reason=reason,
            )
        )

    # ------------------------------------------------------------------
    # Effects and diagnostics

    def _reconcile_effects(self) -> None:
        """Resolve one conservative effect per matched baseline call.

        The baseline declaration is authoritative for established constraints.
        Candidate declarations may add restrictions or uncertainty, but cannot
        replace baseline effects. Explicit contradictions are diagnostic; the
        merged union is still used by graph and retry checks.
        """
        self._resolved_effects.clear()
        for baseline_index in range(len(self.baseline_calls)):
            baseline_effect = self._effect_from_metadata(
                baseline_index,
                self.baseline_metadata,
            )
            candidate_effect = self._candidate_effect(baseline_index)
            if baseline_effect is None:
                if candidate_effect is None:
                    merged = None
                    notes = []
                else:
                    merged = candidate_effect.model_copy(
                        update={
                            "unknown": True,
                            "complete": False,
                            "read_only": False,
                        }
                    )
                    notes = [
                        "Baseline effect metadata is missing for "
                        f"{self.baseline_calls[baseline_index].label!r}; "
                        "candidate metadata cannot establish baseline "
                        "independence."
                    ]
            elif candidate_effect is None:
                merged = baseline_effect
                notes = []
            else:
                merged, notes = reconcile_tool_effects(
                    baseline_effect,
                    candidate_effect,
                    label=self.baseline_calls[baseline_index].label,
                )
            self._resolved_effects[baseline_index] = merged
            for note in notes:
                self.diagnostics.append(f"RECONCILED: {note}")

    def _effect_from_metadata(
        self,
        baseline_index: int,
        metadata: TraceDependencyMetadata | None,
    ) -> ToolEffect | None:
        if metadata is None:
            return None
        call = self.baseline_calls[baseline_index]
        return metadata.effect_for(
            call_event_id=call.call_event_id,
            tool_name=call.label,
        )

    def _candidate_effect(self, baseline_index: int) -> ToolEffect | None:
        if self.candidate_metadata is None:
            return None
        candidate_index = self.baseline_to_candidate.get(baseline_index)
        if candidate_index is None:
            return None
        candidate = self.candidate_calls[candidate_index]
        return self.candidate_metadata.effect_for(
            call_event_id=candidate.call_event_id,
            tool_name=candidate.label,
        )

    def _resolve_effect(self, baseline_index: int) -> ToolEffect | None:
        if baseline_index in self._resolved_effects:
            return self._resolved_effects[baseline_index]
        baseline_effect = self._effect_from_metadata(
            baseline_index,
            self.baseline_metadata,
        )
        if baseline_effect is not None:
            return baseline_effect
        return self._candidate_effect(baseline_index)

    def _retry_for_candidate(self, call: RecordedCall) -> RetryInfo | None:
        if self.candidate_metadata is None:
            return None
        return self.candidate_metadata.retry_for(call.call_event_id)

    def _idempotency_for(self, baseline_index: int) -> bool | None:
        effect = self._resolve_effect(baseline_index)
        return None if effect is None else effect.idempotent

    def _note_unknown_effects(self) -> None:
        labels: set[str] = set()
        for index, call in enumerate(self.baseline_calls):
            effect = self._resolve_effect(index)
            if effect is None or effect.has_unknown_effects:
                labels.add(call.label)
        self.unknown_effects = sorted(labels)
        if self.unknown_effects:
            self.uncertainty_notes.append(
                "UNCERTAIN: unknown or incomplete tool effects for "
                + ", ".join(repr(label) for label in self.unknown_effects)
                + ". These calls are never assumed independent; their recorded "
                "relative order must be preserved."
            )

    def _uncertainty(self, message: str) -> None:
        self.uncertainty_notes.append(f"UNCERTAIN: {message}")
        self._uncertain = True


def _load_trace(source: TraceInput) -> Trace:
    if isinstance(source, Trace):
        return source
    return Trace.load(Path(source))


def _load_metadata(
    source: str | Path,
    *,
    allow_unverified: bool = False,
) -> TraceDependencyMetadata | None:
    return load_dependency_metadata(
        source,
        allow_unverified=allow_unverified,
    )


def _failed_graph_result(
    *,
    baseline_calls: list[RecordedCall],
    candidate_calls: list[RecordedCall],
    message: str,
    graph_errors: list[str],
) -> DependencyComparisonResult:
    diagnostics = [f"FAIL: {issue}" for issue in graph_errors]
    diagnostics.append(f"FAIL: dependency graph is invalid: {message}")
    return DependencyComparisonResult(
        mode=ComparisonMode.DEPENDENCY_AWARE,
        status=ComparisonStatus.FAILED,
        equivalent=False,
        baseline_calls=len(baseline_calls),
        candidate_calls=len(candidate_calls),
        graph_errors=[*graph_errors, message],
        diagnostics=diagnostics,
    )


def _baseline_order_errors(graph: DependencyGraph) -> list[str]:
    errors: list[str] = []
    for edge in graph.baseline_order_violations:
        source = graph.calls[graph.position(edge.source_call_id)]
        target = graph.calls[graph.position(edge.target_call_id)]
        errors.append(
            "recorded baseline order contradicts declared dependency "
            f"{source.label!r} -> {target.label!r}"
            + (f" on resource {edge.resource!r}" if edge.resource else "")
        )
    return errors


def _behavior_signature(call: RecordedCall) -> tuple[object, ...]:
    return (
        call.kind,
        call.label,
        call.name,
        call.model,
        call.provider,
        _canonical(call.input),
        call.status.value,
        _canonical(call.output),
        call.error_type,
        call.error_message,
    )


def _shape_signature(call: RecordedCall) -> tuple[object, ...]:
    return (
        call.kind,
        call.label,
        call.name,
        call.model,
        call.provider,
    )


def _identity_signature(call: RecordedCall) -> tuple[object, ...]:
    return (
        *_shape_signature(call),
        _canonical(call.input),
    )


def _canonical(value: JsonValue | None) -> bytes | None:
    try:
        return canonical_json_bytes(value)
    except TypeError:
        return None


def _changed_fields(
    baseline: RecordedCall,
    candidate: RecordedCall,
) -> list[str]:
    fields: list[str] = []
    if baseline.status is not candidate.status:
        fields.append("status")
    if baseline.error_type != candidate.error_type:
        fields.append("error_type")
    if baseline.error_message != candidate.error_message:
        fields.append("error_message")
    input_difference = first_difference(baseline.input, candidate.input)
    if input_difference is not None:
        fields.append(_field_path("input", input_difference[0]))
    output_difference = first_difference(baseline.output, candidate.output)
    if output_difference is not None:
        fields.append(_field_path("output", output_difference[0]))
    return fields


def _field_path(prefix: str, path: str) -> str:
    if path in {"", "$"}:
        return prefix
    return f"{prefix}.{path}"


def _conflict_kind(
    reason: str,
) -> Literal["read_after_write", "write_after_write", "authorization"]:
    if "write/write" in reason:
        return "write_after_write"
    if "authorization" in reason:
        return "authorization"
    return "read_after_write"


def _dependency_type_description(dependency_type: DependencyType) -> str:
    return {
        DependencyType.DATA: "Data dependency",
        DependencyType.SHARED_STATE: "Shared-state dependency",
        DependencyType.AUTHORIZATION: "Authorization dependency",
        DependencyType.EXPLICIT: "Explicit dependency",
    }[dependency_type]


def _provenance_description(provenance: DependencyProvenance) -> str:
    if provenance is DependencyProvenance.EXPLICIT:
        return "explicitly declared by a user or instrumentation adapter."
    return "derived from declared tool-effect metadata."


def _dependency_violation_diagnostic(report: DependencyEdgeReport) -> str:
    edge = report.edge
    source_label = report.edge.source_call_id
    target_label = report.edge.target_call_id
    lines = [
        f"FAIL: {_dependency_type_description(edge.dependency_type)} violated.",
        "",
        "Required:",
        f"{source_label} -> {target_label}",
        "",
        "Observed:",
        (
            f"{target_label} occurred before {source_label} "
            f"(candidate positions "
            f"{report.candidate_target_index!r} and "
            f"{report.candidate_source_index!r})."
        ),
        "",
        "Dependency provenance:",
        _provenance_description(edge.provenance),
    ]
    if edge.resource is not None:
        lines.append(f"Resource: {edge.resource}")
    return "\n".join(lines)
