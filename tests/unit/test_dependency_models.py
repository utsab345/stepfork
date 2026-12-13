from __future__ import annotations

import pytest
from pydantic import ValidationError

from stepfork.dependency import (
    DependencyEdge,
    DependencyType,
    RetryInfo,
    ToolEffect,
    TraceDependencyMetadata,
    reconcile_tool_effects,
)


def test_tool_effect_properties_are_conservative() -> None:
    read_only = ToolEffect(reads=("account",), read_only=True)
    writer = ToolEffect(writes=("account",), complete=True)
    external = ToolEffect(
        writes=("outbox",),
        external_side_effect=True,
        complete=True,
    )
    unknown = ToolEffect(unknown=True)
    partial = ToolEffect(reads=("account",))

    assert read_only.is_read_only
    assert read_only.declares_resources
    assert not writer.is_read_only
    assert external.is_read_only is False
    assert unknown.has_unknown_effects
    assert partial.has_unknown_effects
    assert not unknown.is_read_only


def test_tool_effect_requires_explicit_completeness() -> None:
    empty = ToolEffect()
    reads = ToolEffect(reads=("account",))
    explicit = ToolEffect(reads=("account",), read_only=True)
    complete = ToolEffect(writes=("account",), complete=True)

    assert empty.has_unknown_effects
    assert reads.has_unknown_effects
    assert explicit.is_complete
    assert explicit.is_read_only
    assert complete.is_complete
    assert not complete.is_read_only


def test_unspecified_effect_dimensions_remain_unknown() -> None:
    missing_reads = ToolEffect(writes=("account",))
    missing_writes = ToolEffect(reads=("account",))
    missing_external_declaration = ToolEffect(writes=("account",))
    missing_idempotency = ToolEffect(writes=("account",), complete=True)

    assert missing_reads.has_unknown_effects
    assert missing_writes.has_unknown_effects
    assert missing_external_declaration.has_unknown_effects
    assert missing_idempotency.is_complete
    assert missing_idempotency.has_unknown_idempotency
    assert missing_idempotency.idempotent is None


def test_tool_effect_rejects_contradictory_completeness() -> None:
    with pytest.raises(ValidationError):
        ToolEffect(unknown=True, complete=True)
    with pytest.raises(ValidationError):
        ToolEffect(writes=("account",), read_only=True)
    with pytest.raises(ValidationError):
        ToolEffect(external_side_effect=True, read_only=True)
    with pytest.raises(ValidationError):
        ToolEffect(requires_authorization=("order",), read_only=True)
    with pytest.raises(ValidationError):
        ToolEffect(read_only=True, idempotent=False)


def test_tool_effect_rejects_empty_resource_labels() -> None:
    with pytest.raises(ValidationError):
        ToolEffect(reads=("",))


def test_retry_info_is_retry_requires_attempt_or_retry_of() -> None:
    assert not RetryInfo().is_retry
    assert RetryInfo(attempt=2).is_retry
    assert RetryInfo(retry_of="evt_previous").is_retry


def test_dependency_edge_rejects_self_reference() -> None:
    with pytest.raises(ValidationError):
        DependencyEdge(
            source_call_id="evt_a",
            target_call_id="evt_a",
            dependency_type=DependencyType.EXPLICIT,
        )


def test_metadata_rejects_duplicate_edges() -> None:
    edge = DependencyEdge(
        source_call_id="evt_a",
        target_call_id="evt_b",
        dependency_type=DependencyType.DATA,
        resource="customer",
    )

    with pytest.raises(ValidationError):
        TraceDependencyMetadata(dependencies=[edge, edge])


def test_metadata_effect_resolution_prefers_call_specific_effect() -> None:
    metadata = TraceDependencyMetadata(
        effects={"evt_call": ToolEffect(reads=("specific",), read_only=True)},
        tool_effects={"send": ToolEffect(writes=("default",), complete=True)},
    )

    resolved = metadata.effect_for(call_event_id="evt_call", tool_name="send")

    assert resolved is not None
    assert resolved.reads == ("specific",)
    assert resolved.writes == ()


def test_metadata_effect_resolution_falls_back_to_tool_default() -> None:
    metadata = TraceDependencyMetadata(
        tool_effects={"send": ToolEffect(writes=("default",), complete=True)}
    )

    resolved = metadata.effect_for(call_event_id="evt_unknown", tool_name="send")

    assert resolved is not None
    assert resolved.writes == ("default",)


def test_reconcile_keeps_baseline_hazards() -> None:
    baseline = ToolEffect(
        writes=("account",),
        external_side_effect=True,
        idempotent=False,
        complete=True,
    )
    candidate = ToolEffect(reads=("account",), read_only=True)

    merged, notes = reconcile_tool_effects(
        baseline, candidate, label="update_account"
    )

    assert merged.writes == ("account",)
    assert merged.external_side_effect
    assert merged.idempotent is False
    assert merged.is_complete
    assert not merged.is_read_only
    assert any("omits baseline write" in note for note in notes)
    assert any("external side effect" in note for note in notes)


def test_reconcile_partial_declaration_adds_uncertainty() -> None:
    baseline = ToolEffect(writes=("account",), complete=True)
    candidate = ToolEffect(reads=("account",))

    merged, _ = reconcile_tool_effects(baseline, candidate)

    assert merged.writes == ("account",)
    assert merged.reads == ("account",)
    assert merged.has_unknown_effects
    assert not merged.is_complete


def test_reconcile_only_one_read_only_is_not_idempotent_proof() -> None:
    baseline = ToolEffect(reads=("account",), read_only=True)
    candidate = ToolEffect(writes=("account",), complete=True)

    merged, _ = reconcile_tool_effects(baseline, candidate)

    assert merged.writes == ("account",)
    assert merged.is_complete
    assert merged.idempotent is None


def test_reconcile_reports_conflicting_declarations() -> None:
    baseline = ToolEffect(
        reads=("account",),
        writes=("ledger",),
        idempotent=False,
        complete=True,
    )
    candidate = ToolEffect(
        reads=("other",),
        idempotent=True,
        complete=True,
    )

    merged, notes = reconcile_tool_effects(baseline, candidate, label="post")

    assert set(merged.reads) == {"account", "other"}
    assert merged.writes == ("ledger",)
    assert merged.idempotent is False
    assert any("omits baseline read" in note for note in notes)
    assert any("omits baseline write" in note for note in notes)
    assert any("conflicts with the baseline idempotency" in note for note in notes)
