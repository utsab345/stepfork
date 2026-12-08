from __future__ import annotations

import json
from pathlib import Path

from stepfork import record
from stepfork.trace.integrity import IntegrityStatus, verify_bundle_integrity
from stepfork.trace.redaction import (
    RedactionEntry,
    RedactionManifest,
    SanitizationMetadata,
)
from stepfork.trace.storage import load_trace, save_trace


def _record(path: Path) -> None:
    with record("metadata-test", output=path) as session:
        session.set_output({"status": "ok"})


def test_sanitization_metadata_is_backward_compatible_and_integrity_covered(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    legacy_path = tmp_path / "ordinary.sftrace"
    sanitized_path = tmp_path / "sanitized.sftrace"
    _record(source_path)

    save_trace(load_trace(source_path), legacy_path)
    legacy_redactions = json.loads((legacy_path / "redactions.json").read_text())
    assert "sanitization" not in legacy_redactions
    assert verify_bundle_integrity(legacy_path).status is IntegrityStatus.VERIFIED

    source_trace = load_trace(source_path)
    metadata = SanitizationMetadata(source_bundle_sha256="a" * 64)
    prior_redactions = RedactionManifest(
        entries=[
            RedactionEntry(
                event_id=source_trace.events[0].id,
                path="/input/token",
                reason="sensitive_key",
            )
        ]
    )
    save_trace(
        source_trace,
        sanitized_path,
        sanitization=metadata,
        prior_redactions=prior_redactions,
    )
    redactions_path = sanitized_path / "redactions.json"
    redactions = json.loads(redactions_path.read_text())
    assert redactions["sanitization"] == {
        "sanitized": True,
        "source_bundle_sha256": "a" * 64,
        "method": "configured_value_replacement",
        "placeholder_tokens": [],
    }
    assert redactions["entries"][0]["path"] == "/input/token"
    assert verify_bundle_integrity(sanitized_path).status is IntegrityStatus.VERIFIED

    redactions["sanitization"]["source_bundle_sha256"] = "b" * 64
    redactions_path.write_text(json.dumps(redactions), encoding="utf-8")
    assert verify_bundle_integrity(sanitized_path).status is IntegrityStatus.MISMATCH
