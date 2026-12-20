from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from stepfork import record, trace_tool
from stepfork.dependency import (
    ComparisonStatus,
    DependencyComparisonResult,
    DependencyEdge,
    DependencyType,
    RetryInfo,
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
    write_dependency_metadata,
)
from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace import Trace


@trace_tool(name="alpha")
def alpha() -> dict[str, str]:
    return {"name": "alpha"}


@trace_tool(name="beta")
def beta() -> dict[str, str]:
    return {"name": "beta"}


@trace_tool(name="fetch_customer")
def fetch_customer() -> dict[str, str]:
    return {"customer": "c-1"}


@trace_tool(name="calculate_invoice")
def calculate_invoice() -> dict[str, int]:
    return {"total": 10}


@trace_tool(name="update_account")
def update_account() -> dict[str, bool]:
    return {"updated": True}


@trace_tool(name="read_account")
def read_account() -> dict[str, int]:
    return {"balance": 10}


@trace_tool(name="approve_order")
def approve_order() -> dict[str, bool]:
    return {"approved": True}


@trace_tool(name="charge_card")
def charge_card() -> dict[str, bool]:
    return {"charged": True}


@trace_tool(name="debit")
def debit() -> dict[str, bool]:
    return {"debited": True}


@trace_tool(name="credit")
def credit() -> dict[str, bool]:
    return {"credited": True}


@trace_tool(name="send_email")
def send_email() -> dict[str, bool]:
    return {"sent": True}


@trace_tool(name="read_status")
def read_status() -> dict[str, str]:
    return {"status": "ok"}


def _record(tmp_path: Path, name: str, action: Callable[[], object]) -> Trace:
    path = tmp_path / f"{name}.sftrace"
    with record("dependency-agent", output=path):
        action()
    return Trace.load(path)


def _calls(trace: Trace) -> list[RecordedCall]:
    return extract_recorded_calls(trace)


def _effects(trace: Trace, effects: dict[str, ToolEffect]) -> TraceDependencyMetadata:
    return TraceDependencyMetadata(
        effects={call.call_event_id: effects[call.label] for call in _calls(trace)}
    )


def _compare(
    baseline: Trace,
    candidate: Trace,
    *,
    effects: dict[str, ToolEffect] | None = None,
    candidate_metadata: TraceDependencyMetadata | None = None,
    baseline_metadata: TraceDependencyMetadata | None = None,
) -> DependencyComparisonResult:
    if baseline_metadata is None and effects is not None:
        baseline_metadata = _effects(baseline, effects)
    return compare_traces_dependency_aware(
        baseline,
        candidate,
        baseline_metadata=baseline_metadata,
        candidate_metadata=candidate_metadata,
    )


def test_reordering_independent_calls_passes(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))
    effects = {
        "alpha": ToolEffect(reads=("a",), read_only=True),
        "beta": ToolEffect(reads=("b",), read_only=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.PASSED
    assert result.equivalent
    assert result.reordered
    assert all(call.allowed for call in result.reordered)
    assert not result.violated_edges


def test_same_order_without_metadata_passes(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), beta()))

    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.PASSED
    assert result.equivalent
    assert result.unknown_effects


def test_data_dependency_reordering_fails(tmp_path: Path) -> None:
    baseline = _record(
        tmp_path, "baseline", lambda: (fetch_customer(), calculate_invoice())
    )
    candidate = _record(
        tmp_path, "candidate", lambda: (calculate_invoice(), fetch_customer())
    )
    calls = _calls(baseline)
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=calls[0].call_event_id,
                target_call_id=calls[1].call_event_id,
                dependency_type=DependencyType.DATA,
            )
        ]
    )

    result = _compare(baseline, candidate, baseline_metadata=metadata)

    assert result.status is ComparisonStatus.FAILED
    assert result.violated_edges
    assert "Data dependency violated" in result.format_diagnostics()


def test_shared_state_effect_reordering_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (update_account(), read_account()))
    candidate = _record(
        tmp_path, "candidate", lambda: (read_account(), update_account())
    )
    effects = {
        "update_account": ToolEffect(
            writes=("account",), idempotent=True, complete=True
        ),
        "read_account": ToolEffect(reads=("account",), read_only=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.FAILED
    assert result.violated_edges


def test_read_then_write_reordering_fails_without_derived_edge(
    tmp_path: Path,
) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (read_account(), update_account()))
    candidate = _record(
        tmp_path, "candidate", lambda: (update_account(), read_account())
    )
    effects = {
        "read_account": ToolEffect(reads=("account",), read_only=True),
        "update_account": ToolEffect(
            writes=("account",), idempotent=True, complete=True
        ),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.FAILED
    assert not result.violated_edges
    assert result.side_effect_conflicts
    assert result.side_effect_conflicts[0].conflict == "read_after_write"


def test_authorization_requirement_reordering_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (approve_order(), charge_card()))
    candidate = _record(tmp_path, "candidate", lambda: (charge_card(), approve_order()))
    effects = {
        "approve_order": ToolEffect(writes=("order-1",), complete=True),
        "charge_card": ToolEffect(
            writes=("payment-1",),
            external_side_effect=True,
            idempotent=False,
            requires_authorization=("order-1",),
            complete=True,
        ),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.FAILED
    assert result.violated_edges
    assert any(
        report.edge.dependency_type is DependencyType.AUTHORIZATION
        for report in result.violated_edges
    )


def test_disjoint_external_writes_can_reorder(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (debit(), credit()))
    candidate = _record(tmp_path, "candidate", lambda: (credit(), debit()))
    effects = {
        "debit": ToolEffect(
            writes=("account-a",),
            external_side_effect=True,
            idempotent=True,
            complete=True,
        ),
        "credit": ToolEffect(
            writes=("account-b",),
            external_side_effect=True,
            idempotent=True,
            complete=True,
        ),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.PASSED
    assert all(call.allowed for call in result.reordered)


def test_duplicate_non_idempotent_call_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.FAILED
    assert result.duplicate_calls
    assert "non-idempotent" in result.duplicate_calls[0].message


def test_duplicate_idempotent_call_passes(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=True,
            complete=True,
        )
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.PASSED
    assert any(finding.allowed for finding in result.retry_findings)


def test_duplicate_without_effects_is_uncertain(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))

    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.UNCERTAIN
    assert not result.equivalent


def test_reordering_unknown_effects_is_uncertain(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))

    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.UNCERTAIN
    assert not result.equivalent
    assert result.reordered
    assert not any(call.allowed for call in result.reordered)


def test_missing_call_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", alpha)

    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.FAILED
    assert len(result.missing_calls) == 1


def test_unexpected_call_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", alpha)
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), beta()))

    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.FAILED
    assert len(result.unexpected_calls) == 1


def test_changed_behavior_fails(tmp_path: Path) -> None:
    @trace_tool(name="echo")
    def echo(value: str) -> dict[str, str]:
        return {"value": value}

    baseline = _record(tmp_path, "baseline", lambda: echo("one"))
    candidate = _record(tmp_path, "candidate", lambda: echo("one"))

    assert _compare(baseline, candidate).status is ComparisonStatus.PASSED

    candidate = _record(tmp_path, "candidate-changed", lambda: echo("two"))
    result = _compare(baseline, candidate)

    assert result.status is ComparisonStatus.FAILED
    assert result.changed_calls


def test_safe_retry_of_idempotent_call_passes(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=True,
            complete=True,
        )
    }
    retry_call = _calls(candidate)[1]
    candidate_metadata = TraceDependencyMetadata(
        retries={retry_call.call_event_id: RetryInfo(attempt=2)}
    )

    result = _compare(
        baseline,
        candidate,
        effects=effects,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.PASSED
    assert any(
        finding.allowed and "retry" in finding.reason
        for finding in result.retry_findings
    )


def test_retry_of_non_idempotent_call_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    }
    retry_call = _calls(candidate)[1]
    candidate_metadata = TraceDependencyMetadata(
        retries={retry_call.call_event_id: RetryInfo(attempt=2)}
    )

    result = _compare(
        baseline,
        candidate,
        effects=effects,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.FAILED
    assert any(
        not finding.allowed and "non-idempotent" in finding.reason
        for finding in result.retry_findings
    )


def test_retry_without_idempotency_is_uncertain(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    retry_call = _calls(candidate)[1]
    candidate_metadata = TraceDependencyMetadata(
        retries={retry_call.call_event_id: RetryInfo(attempt=2)}
    )

    result = _compare(
        baseline,
        candidate,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.UNCERTAIN
    assert any(finding.uncertain for finding in result.retry_findings)


def test_retry_with_changed_arguments_fails(tmp_path: Path) -> None:
    @trace_tool(name="transfer")
    def transfer(amount: int) -> dict[str, int]:
        return {"amount": amount}

    baseline = _record(tmp_path, "baseline", lambda: transfer(10))
    candidate = _record(tmp_path, "candidate", lambda: (transfer(10), transfer(20)))
    candidate_calls = _calls(candidate)
    candidate_metadata = TraceDependencyMetadata(
        retries={
            candidate_calls[1].call_event_id: RetryInfo(
                retry_of=candidate_calls[0].call_event_id, attempt=2
            )
        }
    )

    result = _compare(
        baseline,
        candidate,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.FAILED
    assert any(
        "retry changed arguments" in finding.reason for finding in result.retry_findings
    )


def test_declared_retry_on_only_call_is_checked(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: send_email())
    effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    }
    candidate_metadata = TraceDependencyMetadata(
        retries={_calls(candidate)[0].call_event_id: RetryInfo(attempt=2)}
    )

    result = _compare(
        baseline,
        candidate,
        effects=effects,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.FAILED
    assert result.changed_calls


def test_baseline_order_contradiction_fails(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (beta(), alpha()))
    calls = _calls(baseline)
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=calls[1].call_event_id,
                target_call_id=calls[0].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            )
        ]
    )

    result = _compare(baseline, baseline, baseline_metadata=metadata)

    assert result.status is ComparisonStatus.FAILED
    assert any("contradicts" in error for error in result.graph_errors)


def test_dependency_cycle_fails_closed(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    calls = _calls(baseline)
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=calls[0].call_event_id,
                target_call_id=calls[1].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            ),
            DependencyEdge(
                source_call_id=calls[1].call_event_id,
                target_call_id=calls[0].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            ),
        ]
    )

    result = _compare(baseline, baseline, baseline_metadata=metadata)

    assert result.status is ComparisonStatus.FAILED
    assert any("cycle" in error for error in result.graph_errors)


def test_sidecar_metadata_is_loaded_from_bundle_paths(tmp_path: Path) -> None:
    baseline_path = tmp_path / "baseline.sftrace"
    candidate_path = tmp_path / "candidate.sftrace"
    with record("dependency-agent", output=baseline_path):
        alpha()
        beta()
    with record("dependency-agent", output=candidate_path):
        beta()
        alpha()

    for path in (baseline_path, candidate_path):
        trace = Trace.load(path)
        metadata = _effects(
            trace,
            {
                "alpha": ToolEffect(reads=("a",), read_only=True),
                "beta": ToolEffect(reads=("b",), read_only=True),
            },
        )
        write_dependency_metadata(path, metadata)

    result = compare_traces_dependency_aware(baseline_path, candidate_path)

    assert result.status is ComparisonStatus.PASSED
    assert all(call.allowed for call in result.reordered)


def test_candidate_call_specific_effects_are_used(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))
    candidate_calls = _calls(candidate)
    candidate_metadata = TraceDependencyMetadata(
        effects={
            candidate_calls[0].call_event_id: ToolEffect(reads=("b",), read_only=True),
            candidate_calls[1].call_event_id: ToolEffect(reads=("a",), read_only=True),
        }
    )

    result = _compare(
        baseline,
        candidate,
        baseline_metadata=_effects(
            baseline,
            {
                "alpha": ToolEffect(reads=("a",), read_only=True),
                "beta": ToolEffect(reads=("b",), read_only=True),
            },
        ),
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.PASSED
    assert all(call.allowed for call in result.reordered)


def test_unknown_metadata_call_reference_fails_closed(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: alpha())
    metadata = TraceDependencyMetadata(
        effects={"evt_missing": ToolEffect(reads=("x",), read_only=True)}
    )

    result = _compare(baseline, baseline, baseline_metadata=metadata)

    assert result.status is ComparisonStatus.FAILED
    assert result.graph_errors


def test_candidate_cannot_remove_baseline_write(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (update_account(), read_account()))
    candidate = _record(
        tmp_path, "candidate", lambda: (read_account(), update_account())
    )
    baseline_effects = {
        "update_account": ToolEffect(
            writes=("account",), idempotent=True, complete=True
        ),
        "read_account": ToolEffect(reads=("account",), read_only=True),
    }
    candidate_effects = {
        "update_account": ToolEffect(reads=("other",), read_only=True),
        "read_account": ToolEffect(reads=("account",), read_only=True),
    }

    result = _compare(
        baseline,
        candidate,
        effects=baseline_effects,
        candidate_metadata=_effects(candidate, candidate_effects),
    )

    assert result.status is ComparisonStatus.FAILED
    assert result.violated_edges
    assert any("omits baseline write" in note for note in result.diagnostics)


def test_candidate_effect_change_with_preserved_call_id_is_diagnosed(
    tmp_path: Path,
) -> None:
    trace = _record(tmp_path, "same-trace", lambda: send_email())
    call_id = _calls(trace)[0].call_event_id
    baseline_metadata = TraceDependencyMetadata(
        effects={
            call_id: ToolEffect(
                writes=("outbox",),
                external_side_effect=True,
                idempotent=False,
                complete=True,
            )
        }
    )
    candidate_metadata = TraceDependencyMetadata(
        effects={call_id: ToolEffect(reads=("outbox",), read_only=True)}
    )

    result = _compare(
        trace,
        trace,
        baseline_metadata=baseline_metadata,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.PASSED
    assert any("omits baseline write" in note for note in result.diagnostics)
    assert any("baseline external side effect" in note for note in result.diagnostics)


def test_candidate_only_effects_cannot_establish_baseline_independence(
    tmp_path: Path,
) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))

    result = _compare(
        baseline,
        candidate,
        candidate_metadata=_effects(
            candidate,
            {
                "alpha": ToolEffect(reads=("a",), read_only=True),
                "beta": ToolEffect(reads=("b",), read_only=True),
            },
        ),
    )

    assert result.status is ComparisonStatus.UNCERTAIN
    assert result.unknown_effects == ["alpha", "beta"]
    assert all(not call.allowed for call in result.reordered)


def test_candidate_cannot_remove_baseline_retry_hazard(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: send_email())
    candidate = _record(tmp_path, "candidate", lambda: (send_email(), send_email()))
    baseline_effects = {
        "send_email": ToolEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    }
    candidate_effects = {"send_email": ToolEffect(reads=("outbox",), read_only=True)}

    result = _compare(
        baseline,
        candidate,
        effects=baseline_effects,
        candidate_metadata=_effects(candidate, candidate_effects),
    )

    assert result.status is ComparisonStatus.FAILED
    assert result.duplicate_calls
    assert "non-idempotent" in result.duplicate_calls[0].message


def test_candidate_omitting_effects_cannot_remove_baseline_write_edge(
    tmp_path: Path,
) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (send_email(), alpha()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), send_email()))
    baseline_metadata = _effects(
        baseline,
        {
            "send_email": ToolEffect(
                writes=("outbox",),
                external_side_effect=True,
                idempotent=False,
                complete=True,
            ),
            "alpha": ToolEffect(reads=("outbox",), read_only=True),
        },
    )

    result = _compare(
        baseline,
        candidate,
        baseline_metadata=baseline_metadata,
        candidate_metadata=TraceDependencyMetadata(),
    )

    assert result.status is ComparisonStatus.FAILED
    assert result.violated_edges
    assert any(edge.edge.resource == "outbox" for edge in result.violated_edges)


def test_candidate_missing_metadata_cannot_remove_authorization_edge(
    tmp_path: Path,
) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (approve_order(), charge_card()))
    candidate = _record(tmp_path, "candidate", lambda: (charge_card(), approve_order()))
    baseline_effects = {
        "approve_order": ToolEffect(writes=("order-1",), complete=True),
        "charge_card": ToolEffect(
            writes=("payment-1",),
            external_side_effect=True,
            idempotent=False,
            requires_authorization=("order-1",),
            complete=True,
        ),
    }

    result = _compare(
        baseline,
        candidate,
        effects=baseline_effects,
        candidate_metadata=TraceDependencyMetadata(),
    )

    assert result.status is ComparisonStatus.FAILED
    assert any(
        report.edge.dependency_type is DependencyType.AUTHORIZATION
        for report in result.violated_edges
    )


def test_candidate_declared_dependency_is_enforced(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), beta()))
    candidate_calls = _calls(candidate)
    candidate_metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=candidate_calls[1].call_event_id,
                target_call_id=candidate_calls[0].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            )
        ]
    )

    result = _compare(
        baseline,
        candidate,
        candidate_metadata=candidate_metadata,
    )

    assert result.status is ComparisonStatus.FAILED
    assert result.graph_errors
    assert any("contradicts" in error for error in result.graph_errors)


def test_empty_effect_declarations_are_not_read_only(tmp_path: Path) -> None:
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))
    effects = {"alpha": ToolEffect(), "beta": ToolEffect()}

    result = _compare(
        baseline,
        candidate,
        baseline_metadata=_effects(baseline, effects),
        candidate_metadata=_effects(candidate, effects),
    )

    assert result.status is ComparisonStatus.UNCERTAIN
    assert result.unknown_effects == ["alpha", "beta"]


# ---- Class-7 unknown/incomplete effect propagation ----


def test_unknown_effects_alone_produce_uncertain(tmp_path: Path) -> None:
    """Identical baseline/candidate with unknown effects => UNCERTAIN (V2.1-29/30)."""
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), beta()))
    effects = {
        "alpha": ToolEffect(unknown=True),
        "beta": ToolEffect(unknown=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.UNCERTAIN
    assert not result.equivalent
    assert result.unknown_effects == ["alpha", "beta"]
    assert any(
        "unknown or incomplete tool effects" in note
        for note in (result.diagnostics + result.uncertainty_notes)
    )


def test_incomplete_effects_alone_produce_uncertain(tmp_path: Path) -> None:
    """Identical baseline/candidate with incomplete effects => UNCERTAIN."""
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), beta()))
    effects = {
        "alpha": ToolEffect(writes=("a",), complete=False),
        "beta": ToolEffect(reads=("b",), complete=False),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.UNCERTAIN
    assert not result.equivalent
    assert result.unknown_effects == ["alpha", "beta"]


def test_unknown_effects_with_fatal_violation_produce_uncertain(
    tmp_path: Path,
) -> None:
    """Unknown effects + concrete missing/unexpected call => UNCERTAIN (V2.1-31/32)."""
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (alpha(), gamma()))
    effects = {
        "alpha": ToolEffect(unknown=True),
        "beta": ToolEffect(reads=("b",), read_only=True),
        "gamma": ToolEffect(unknown=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.UNCERTAIN
    assert not result.equivalent
    assert result.unexpected_calls
    assert result.missing_calls
    assert result.unknown_effects == ["alpha"]
    assert any(
        "unknown or incomplete tool effects" in note
        for note in result.uncertainty_notes
    )


def test_known_effects_with_fatal_violation_still_fails(tmp_path: Path) -> None:
    """Known effects + concrete missing/unexpected call => FAILED (regression)."""
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: alpha())
    effects = {
        "alpha": ToolEffect(reads=("a",), read_only=True),
        "beta": ToolEffect(reads=("b",), read_only=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.FAILED
    assert not result.equivalent
    assert len(result.missing_calls) == 1
    assert result.unknown_effects == []


def test_known_valid_independent_operations_still_pass(tmp_path: Path) -> None:
    """Known effects + independent reorder => PASS (regression)."""
    baseline = _record(tmp_path, "baseline", lambda: (alpha(), beta()))
    candidate = _record(tmp_path, "candidate", lambda: (beta(), alpha()))
    effects = {
        "alpha": ToolEffect(reads=("a",), read_only=True),
        "beta": ToolEffect(reads=("b",), read_only=True),
    }

    result = _compare(baseline, candidate, effects=effects)

    assert result.status is ComparisonStatus.PASSED
    assert result.equivalent
    assert all(call.allowed for call in result.reordered)


@trace_tool(name="gamma")
def gamma() -> dict[str, str]:
    return {"name": "gamma"}
