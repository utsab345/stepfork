from __future__ import annotations

import json
from pathlib import Path

import pytest

from stepfork import record, trace_tool
from stepfork.dependency import (
    DependencyEdge,
    DependencyMetadataError,
    DependencyType,
    RetryInfo,
    ToolEffect,
    TraceDependencyMetadata,
    load_dependency_metadata,
    validate_dependency_metadata,
    write_dependency_metadata,
)
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import Trace
from stepfork.trace.integrity import (
    INTEGRITY_FILE,
    IntegrityStatus,
    verify_bundle_integrity,
    write_bundle_integrity,
)
from stepfork.trace.storage import DEPENDENCIES_FILE


@trace_tool(name="alpha")
def alpha() -> dict[str, str]:
    return {"name": "alpha"}


@trace_tool(name="beta")
def beta() -> dict[str, str]:
    return {"name": "beta"}


def _bundle(tmp_path: Path) -> Path:
    path = tmp_path / "trace.sftrace"
    with record("metadata-agent", output=path):
        alpha()
    return path


def test_sidecar_round_trips_valid_metadata(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    call = extract_recorded_calls(Trace.load(path))[0]
    metadata = TraceDependencyMetadata(
        effects={call.call_event_id: ToolEffect(reads=("account",), read_only=True)},
        retries={call.call_event_id: RetryInfo(attempt=2)},
        tool_effects={"alpha": ToolEffect(reads=("default",), read_only=True)},
    )

    sidecar = write_dependency_metadata(path, metadata)
    loaded = load_dependency_metadata(path)
    integrity = verify_bundle_integrity(path)

    assert sidecar.name == DEPENDENCIES_FILE
    assert loaded == metadata
    assert integrity.status is IntegrityStatus.VERIFIED
    assert DEPENDENCIES_FILE in integrity.verified_files


def test_missing_sidecar_returns_none(tmp_path: Path) -> None:
    path = _bundle(tmp_path)

    assert load_dependency_metadata(path) is None


def test_invalid_json_sidecar_is_rejected(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    (path / DEPENDENCIES_FILE).write_text("{", encoding="utf-8")
    write_bundle_integrity(path)

    with pytest.raises(DependencyMetadataError, match="not valid JSON"):
        load_dependency_metadata(path)


def test_non_object_sidecar_is_rejected(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    (path / DEPENDENCIES_FILE).write_text("[]", encoding="utf-8")
    write_bundle_integrity(path)

    with pytest.raises(DependencyMetadataError, match="JSON object"):
        load_dependency_metadata(path)


def test_schema_invalid_sidecar_is_rejected(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    (path / DEPENDENCIES_FILE).write_text(
        json.dumps({"effects": {"evt_1": {"reads": [""]}}, "extra": True}),
        encoding="utf-8",
    )
    write_bundle_integrity(path)

    with pytest.raises(DependencyMetadataError, match="not valid dependency"):
        load_dependency_metadata(path)


def test_validation_reports_unknown_call_references(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    trace = Trace.load(path)
    call = extract_recorded_calls(trace)[0]
    metadata = TraceDependencyMetadata(
        effects={"evt_missing": ToolEffect(reads=("x",), read_only=True)},
        retries={"evt_other": RetryInfo(retry_of="evt_nowhere", attempt=2)},
        dependencies=[
            DependencyEdge(
                source_call_id="evt_missing",
                target_call_id=call.call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            )
        ],
    )

    issues = validate_dependency_metadata(trace, metadata)

    assert any("effect" in issue for issue in issues)
    assert any("dependency source" in issue for issue in issues)
    assert any("retry metadata" in issue for issue in issues)
    assert any("retry for" in issue for issue in issues)


def test_validation_accepts_valid_metadata(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    trace = Trace.load(path)
    call = extract_recorded_calls(trace)[0]

    metadata = TraceDependencyMetadata(
        effects={call.call_event_id: ToolEffect(reads=("x",), read_only=True)},
        retries={call.call_event_id: RetryInfo(attempt=2)},
    )

    assert validate_dependency_metadata(trace, metadata) == []


def test_tampered_sidecar_is_rejected(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    call = extract_recorded_calls(Trace.load(path))[0]
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={
                call.call_event_id: ToolEffect(
                    reads=("account",), read_only=True
                )
            }
        ),
    )
    sidecar = path / DEPENDENCIES_FILE
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["effects"][call.call_event_id]["read_only"] = False
    sidecar.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(DependencyMetadataError, match="failed integrity"):
        load_dependency_metadata(path)


@pytest.mark.parametrize(
    "tamper",
    ["remove_edge", "add_edge", "change_type", "change_provenance", "change_effect"],
)
def test_any_dependency_sidecar_tampering_is_rejected(
    tmp_path: Path,
    tamper: str,
) -> None:
    path = tmp_path / "trace.sftrace"
    with record("metadata-agent", output=path):
        alpha()
        beta()
    calls = extract_recorded_calls(Trace.load(path))
    metadata = TraceDependencyMetadata(
        effects={
            calls[0].call_event_id: ToolEffect(
                reads=("account",), read_only=True
            )
        },
        dependencies=[
            DependencyEdge(
                source_call_id=calls[0].call_event_id,
                target_call_id=calls[1].call_event_id,
                dependency_type=DependencyType.DATA,
                resource="account",
            )
        ],
    )
    write_dependency_metadata(path, metadata)
    sidecar = path / DEPENDENCIES_FILE
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    if tamper == "remove_edge":
        payload["dependencies"] = []
    elif tamper == "add_edge":
        payload["dependencies"].append(
            {
                **payload["dependencies"][0],
                "resource": "other",
            }
        )
    elif tamper == "change_type":
        payload["dependencies"][0]["dependency_type"] = "shared_state"
    elif tamper == "change_provenance":
        payload["dependencies"][0]["provenance"] = "effect_derived"
    else:
        payload["effects"][calls[0].call_event_id]["reads"] = ["other"]
    sidecar.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(DependencyMetadataError, match="failed integrity"):
        load_dependency_metadata(path)


def test_sidecar_without_integrity_fails_closed(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    (path / INTEGRITY_FILE).unlink()
    (path / DEPENDENCIES_FILE).write_text(
        json.dumps(
            {
                "schema_version": "0.1",
                "effects": {"evt_1": {"reads": ["account"]}},
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(DependencyMetadataError, match="cannot be verified"):
        load_dependency_metadata(path)

    metadata = load_dependency_metadata(path, allow_unverified=True)

    assert metadata is not None
    assert metadata.effects["evt_1"].has_unknown_effects


def test_legacy_opt_in_never_ignores_integrity_mismatch(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    call = extract_recorded_calls(Trace.load(path))[0]
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={
                call.call_event_id: ToolEffect(
                    reads=("account",), read_only=True
                )
            }
        ),
    )
    sidecar = path / DEPENDENCIES_FILE
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["effects"][call.call_event_id]["reads"] = ["tampered"]
    sidecar.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(DependencyMetadataError, match="failed integrity"):
        load_dependency_metadata(path, allow_unverified=True)


def test_write_creates_integrity_for_legacy_bundle(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    (path / INTEGRITY_FILE).unlink()
    call = extract_recorded_calls(Trace.load(path))[0]

    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={
                call.call_event_id: ToolEffect(
                    reads=("account",), read_only=True
                )
            }
        ),
    )

    integrity = verify_bundle_integrity(path)
    assert integrity.status is IntegrityStatus.VERIFIED
    assert DEPENDENCIES_FILE in integrity.verified_files


def test_validation_reports_self_referential_retry(tmp_path: Path) -> None:
    path = _bundle(tmp_path)
    trace = Trace.load(path)
    call = extract_recorded_calls(trace)[0]
    metadata = TraceDependencyMetadata(
        retries={call.call_event_id: RetryInfo(retry_of=call.call_event_id)}
    )

    issues = validate_dependency_metadata(trace, metadata)

    assert any("cannot reference itself" in issue for issue in issues)


def test_validation_rejects_serialized_effect_derived_provenance(
    tmp_path: Path,
) -> None:
    path = tmp_path / "trace.sftrace"
    with record("metadata-agent", output=path):
        alpha()
        beta()
    trace = Trace.load(path)
    calls = extract_recorded_calls(trace)
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=calls[0].call_event_id,
                target_call_id=calls[1].call_event_id,
                dependency_type=DependencyType.SHARED_STATE,
                provenance="effect_derived",
            )
        ]
    )

    issues = validate_dependency_metadata(trace, metadata)

    assert any("invalid serialized provenance" in issue for issue in issues)


def test_validation_rejects_retry_cycles(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    with record("metadata-agent", output=path):
        alpha()
        beta()
    trace = Trace.load(path)
    calls = extract_recorded_calls(trace)
    metadata = TraceDependencyMetadata(
        retries={
            calls[0].call_event_id: RetryInfo(
                retry_of=calls[1].call_event_id, attempt=2
            ),
            calls[1].call_event_id: RetryInfo(
                retry_of=calls[0].call_event_id, attempt=2
            ),
        }
    )

    issues = validate_dependency_metadata(trace, metadata)

    assert any("retry metadata contains a cycle" in issue for issue in issues)
