"""Persistence for the optional ``dependencies.json`` trace sidecar."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from stepfork.dependency.models import (
    DependencyMetadataError,
    DependencyProvenance,
    TraceDependencyMetadata,
)
from stepfork.trace.models import EventType, Trace
from stepfork.trace.storage import (
    DEPENDENCIES_FILE,
    REQUIRED_FILES,
    TraceStorageError,
)


def write_dependency_metadata(
    bundle_path: str | Path,
    metadata: TraceDependencyMetadata,
) -> Path:
    """Write dependency metadata into a bundle and refresh its integrity record.

    The sidecar is optional. It is written only when a caller explicitly asks
    for it, so existing bundle bytes and workflows are unchanged.
    """
    path = Path(bundle_path).expanduser()
    if not path.is_dir():
        raise TraceStorageError(f"{path} is not a directory")
    missing = [name for name in REQUIRED_FILES if not (path / name).is_file()]
    if missing:
        raise TraceStorageError(
            f"{path} is not a valid .sftrace bundle; missing {missing!r}"
        )

    sidecar = path / DEPENDENCIES_FILE
    sidecar.write_text(
        json.dumps(
            metadata.model_dump(mode="json", exclude_none=True),
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="",
    )

    from stepfork.trace.integrity import write_bundle_integrity

    write_bundle_integrity(path)
    return sidecar


def load_dependency_metadata(
    bundle_path: str | Path,
    *,
    allow_unverified: bool = False,
) -> TraceDependencyMetadata | None:
    """Read a bundle's dependency sidecar, or ``None`` when absent.

    A present sidecar is verified against ``integrity.json`` before it is
    parsed. Bundles without an integrity record fail closed unless
    ``allow_unverified`` is set explicitly. The unverified mode is intended for
    legacy sidecars only; it does not make tampering detectable and must not be
    used for untrusted bundles.
    """
    bundle = Path(bundle_path)
    path = bundle / DEPENDENCIES_FILE
    if not path.is_file():
        return None

    _verify_sidecar_integrity(bundle, allow_unverified=allow_unverified)

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DependencyMetadataError(
            f"{DEPENDENCIES_FILE} is not valid JSON: {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise DependencyMetadataError(
            f"{DEPENDENCIES_FILE} must contain a JSON object"
        )
    try:
        return TraceDependencyMetadata.model_validate(payload)
    except ValidationError as exc:
        raise DependencyMetadataError(
            f"{DEPENDENCIES_FILE} is not valid dependency metadata: {exc}"
        ) from exc


def _verify_sidecar_integrity(
    bundle_path: Path,
    *,
    allow_unverified: bool,
) -> None:
    from stepfork.trace.integrity import IntegrityStatus, verify_bundle_integrity

    result = verify_bundle_integrity(bundle_path)
    if result.status is IntegrityStatus.VERIFIED:
        return

    details = "; ".join(issue.message for issue in result.issues)
    if result.status is IntegrityStatus.UNVERIFIED_LEGACY:
        if allow_unverified:
            return
        raise DependencyMetadataError(
            f"{DEPENDENCIES_FILE} is present but cannot be verified: "
            f"{details}. Re-run with --allow-unverified-dependency-metadata "
            "only for a trusted legacy bundle."
        )

    raise DependencyMetadataError(
        f"{DEPENDENCIES_FILE} failed integrity verification: {details}"
    )


def validate_dependency_metadata(
    trace: Trace,
    metadata: TraceDependencyMetadata | None,
) -> list[str]:
    """Return human-readable issues for metadata that does not fit ``trace``."""
    if metadata is None:
        return []

    issues: list[str] = []
    call_ids = {
        event.id
        for event in trace.events
        if event.type in {EventType.TOOL_CALL, EventType.LLM_REQUEST}
    }
    for edge in metadata.dependencies:
        if edge.provenance is not DependencyProvenance.EXPLICIT:
            issues.append(
                f"dependency edge {edge.source_call_id!r} -> "
                f"{edge.target_call_id!r} has invalid serialized provenance "
                f"{edge.provenance.value!r}; effect-derived edges are computed "
                "from effect declarations"
            )
        if edge.source_call_id not in call_ids:
            issues.append(
                f"dependency source {edge.source_call_id!r} is not a recorded "
                "tool_call or llm_request"
            )
        if edge.target_call_id not in call_ids:
            issues.append(
                f"dependency target {edge.target_call_id!r} is not a recorded "
                "tool_call or llm_request"
            )
    for call_id in metadata.effects:
        if call_id not in call_ids:
            issues.append(
                f"tool effect references unknown call {call_id!r}"
            )
    for call_id, retry in metadata.retries.items():
        if call_id not in call_ids:
            issues.append(
                f"retry metadata references unknown call {call_id!r}"
            )
        if retry.retry_of is not None and retry.retry_of not in call_ids:
            issues.append(
                f"retry for {call_id!r} references unknown call "
                f"{retry.retry_of!r}"
            )
        if retry.retry_of == call_id:
            issues.append(
                f"retry for {call_id!r} cannot reference itself"
            )
    retry_targets = {
        call_id: retry.retry_of
        for call_id, retry in metadata.retries.items()
        if retry.retry_of is not None and retry.retry_of in call_ids
    }
    for call_id in retry_targets:
        visited: set[str] = set()
        current: str | None = call_id
        while current is not None and current in retry_targets:
            if current in visited:
                issues.append(
                    f"retry metadata contains a cycle involving {current!r}"
                )
                break
            visited.add(current)
            current = retry_targets[current]
    return issues
