"""Persisted provenance for forked `.sftrace` bundles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    model_validator,
)

from stepfork.export.receipt import bundle_digest
from stepfork.fork.models import ForkInfo, ForkOverrideRecord
from stepfork.trace.storage import FORK_FILE, TraceStorageError

FORK_PROVENANCE_SCHEMA_VERSION = 2
SUPPORTED_FORK_PROVENANCE_SCHEMA_VERSIONS = {FORK_PROVENANCE_SCHEMA_VERSION}


class ForkProvenanceVerification(BaseModel):
    """Outcome of verifying fork provenance against a parent bundle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: str
    reason: str | None = None
    expected_digest: str | None = None
    actual_digest: str | None = None


class ForkProvenance(BaseModel):
    """Versioned provenance for a forked `.sftrace` bundle.

    Schema v2 records the fork point, optional parent bundle digest, and detailed
    override records. Legacy v0.1-era sidecars with ``{fork_info,
    overridden_event_ids}`` remain readable and are normalized in memory.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: int = FORK_PROVENANCE_SCHEMA_VERSION
    fork_info: ForkInfo
    override_records: list[ForkOverrideRecord] = Field(default_factory=list)
    legacy: bool = Field(default=False, exclude=True)
    _verification: ForkProvenanceVerification | None = PrivateAttr(default=None)

    @property
    def verification(self) -> ForkProvenanceVerification | None:
        return self._verification

    def with_verification(
        self, verification: ForkProvenanceVerification
    ) -> ForkProvenance:
        self._verification = verification
        return self

    @model_validator(mode="after")
    def _validate_unique_override_event_ids(self) -> ForkProvenance:
        seen: set[str] = set()
        for record in self.override_records:
            if record.event_id in seen:
                raise ValueError(
                    f"duplicate override record event_id {record.event_id!r}"
                )
            seen.add(record.event_id)
        return self

    @property
    def overridden_event_ids(self) -> list[str]:
        """Event ids replaced by this fork."""
        return [record.event_id for record in self.override_records]


def write_fork_provenance(bundle_path: str | Path, provenance: ForkProvenance) -> Path:
    """Write a bundle's provenance file and return its path."""
    path = Path(bundle_path) / FORK_FILE
    payload = provenance.model_dump(mode="json", exclude_none=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="",
    )
    return path


def read_fork_provenance(bundle_path: str | Path) -> ForkProvenance | None:
    """Read a bundle's provenance, or ``None`` when the bundle was not forked.

    Raises:
        TraceStorageError: If a provenance file exists but is malformed,
            unsupported, or cannot be read.
    """
    path = Path(bundle_path) / FORK_FILE
    if not path.is_file():
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TraceStorageError(f"{FORK_FILE} is not valid JSON") from exc

    if not isinstance(payload, dict):
        raise TraceStorageError(f"{FORK_FILE} is not valid provenance metadata")

    try:
        normalized, legacy = _normalize_provenance_payload(payload)
        provenance = ForkProvenance.model_validate(normalized)
        provenance.legacy = legacy
        return provenance.with_verification(
            verify_fork_provenance(bundle_path, provenance)
        )
    except (ValidationError, ValueError, TypeError) as exc:
        raise TraceStorageError(
            f"{FORK_FILE} is not valid provenance metadata"
        ) from exc


def _normalize_provenance_payload(
    payload: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Normalize legacy or v2 provenance payloads to the v2 model shape."""
    if "schema_version" not in payload:
        return _normalize_legacy_payload(payload), True

    schema_version = payload["schema_version"]
    if not isinstance(schema_version, int) or isinstance(schema_version, bool):
        raise ValueError("schema_version must be an integer")
    if schema_version not in SUPPORTED_FORK_PROVENANCE_SCHEMA_VERSIONS:
        raise ValueError(
            f"unsupported fork provenance schema version {schema_version!r}"
        )
    return payload, False


def _normalize_legacy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    allowed = {"fork_info", "overridden_event_ids"}
    unknown = set(payload) - allowed
    if unknown:
        raise ValueError(f"unknown legacy provenance fields: {sorted(unknown)!r}")

    fork_info = payload.get("fork_info")
    overridden_event_ids = payload.get("overridden_event_ids", [])
    if not isinstance(overridden_event_ids, list) or not all(
        isinstance(event_id, str) and event_id for event_id in overridden_event_ids
    ):
        raise ValueError("overridden_event_ids must be a list of non-empty strings")

    override_records = [
        {
            "event_id": event_id,
            "step": None,
            "kind": None,
            "label": None,
            "original_input_digest": None,
            "original_output_digest": None,
            "replacement_output_digest": None,
        }
        for event_id in overridden_event_ids
    ]
    return {
        "schema_version": FORK_PROVENANCE_SCHEMA_VERSION,
        "fork_info": fork_info,
        "override_records": override_records,
    }


def verify_fork_provenance(
    bundle_path: str | Path, provenance: ForkProvenance
) -> ForkProvenanceVerification:
    """Verify fork provenance against a locally available parent bundle.

    Only the recorded parent bundle digest is verified. The parent trace path is
    treated as a non-portable hint and is never required.
    """
    if provenance.legacy:
        return ForkProvenanceVerification(
            status="legacy",
            reason="legacy fork provenance has no parent bundle digest",
        )

    expected = provenance.fork_info.parent_bundle_digest
    if not expected:
        return ForkProvenanceVerification(
            status="unavailable",
            reason="parent_bundle_digest is unavailable",
        )

    parent_bundle = _resolve_parent_bundle(bundle_path, provenance)
    if parent_bundle is None:
        return ForkProvenanceVerification(
            status="unavailable",
            reason="parent bundle unavailable for digest verification",
            expected_digest=expected,
        )

    try:
        actual = bundle_digest(parent_bundle)
    except Exception as exc:
        return ForkProvenanceVerification(
            status="unavailable",
            reason=f"parent bundle digest could not be computed: {exc}",
            expected_digest=expected,
        )

    if actual != expected:
        return ForkProvenanceVerification(
            status="mismatch",
            reason="parent_bundle_digest_mismatch",
            expected_digest=expected,
            actual_digest=actual,
        )

    return ForkProvenanceVerification(
        status="verified",
        reason=None,
        expected_digest=expected,
        actual_digest=actual,
    )


def _resolve_parent_bundle(
    bundle_path: str | Path, provenance: ForkProvenance
) -> Path | None:
    """Resolve a parent bundle for local digest verification.

    The parent trace path is an optional, non-portable hint. We only use it when
    it clearly points to a local `.sftrace` bundle that exists on this machine.
    """
    raw_path = provenance.fork_info.parent_trace_path
    if not isinstance(raw_path, str) or not raw_path:
        return None

    candidate = Path(raw_path)
    candidates = [candidate]
    if not candidate.is_absolute():
        candidates.append(Path(bundle_path).parent / candidate)

    for resolved in candidates:
        try:
            if resolved.is_dir() and (resolved / "manifest.json").is_file():
                return resolved
        except OSError:
            continue
    return None
