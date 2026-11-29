from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from stepfork.trace import (
    EvidenceCaptureMode,
    EvidenceForwardCompatibilityPolicy,
    EvidenceManifest,
    RetrievalEvidenceRecord,
    RetrievalQuery,
    sanitize_evidence_value,
    strip_volatile_evidence_keys,
    truncate_evidence_value,
    verify_record_digests,
)
from stepfork.trace.evidence import (
    EvidenceValidationError,
    query_digest,
    retrieval_item_identity_digest,
)

_SECRET = "sk-evidence-secret-1234567890"


def test_sanitize_redacts_nested_and_extra_sensitive_keys() -> None:
    value = {
        "messages": [
            {"content": "hello", "api_key": _SECRET},
            {"authorization": f"Bearer {_SECRET}"},
        ],
        "nested": {"session_token": _SECRET},
    }
    redacted = sanitize_evidence_value(value)
    assert _SECRET not in json.dumps(redacted)
    assert isinstance(redacted, dict)
    messages = redacted["messages"]
    assert isinstance(messages, list)
    assert isinstance(messages[0], dict)
    assert messages[0]["content"] == "hello"


def test_volatile_keys_are_stripped_before_evidence_capture() -> None:
    value = {
        "query": "docs",
        "created_at": "2026-01-01T00:00:00Z",
        "nested": {"duration_ms": 12, "pid": 42, "keep": "yes"},
    }
    stripped = strip_volatile_evidence_keys(value)
    assert stripped == {"query": "docs", "nested": {"keep": "yes"}}


def test_truncation_is_explicit_and_deterministic() -> None:
    value = {"items": list(range(200))}
    truncated, was_truncated = truncate_evidence_value(value, max_bytes=200)
    assert was_truncated is True
    assert isinstance(truncated, dict)
    assert truncated["truncated"] is True
    assert truncate_evidence_value(value, max_bytes=200) == (truncated, True)


def test_pre_redacted_digests_reject_unredacted_payloads() -> None:
    with pytest.raises(EvidenceValidationError, match="unredacted"):
        query_digest({"api_key": _SECRET}, pre_redacted=True)
    with pytest.raises(EvidenceValidationError, match="unredacted"):
        retrieval_item_identity_digest({"source_id": _SECRET}, pre_redacted=True)


def test_verify_record_digests_detects_tampering() -> None:
    query = {"text": "what is stepfork"}
    record = RetrievalEvidenceRecord(
        evidence_id="evd_verify",
        run_id="run_verify",
        event_id="evt_verify",
        query=RetrievalQuery(query=query, query_digest=query_digest(query)),
    )
    assert verify_record_digests(record) == []
    assert record.query is not None
    tampered = record.model_copy(
        update={
            "query": RetrievalQuery(
                query={"text": "changed"}, query_digest=record.query.query_digest
            )
        }
    )
    assert any(
        "query_digest mismatch" in issue for issue in verify_record_digests(tampered)
    )


def test_metadata_mode_rejects_raw_payloads() -> None:
    query = {"q": "raw"}
    with pytest.raises(ValueError, match="raw query"):
        RetrievalEvidenceRecord(
            evidence_id="evd_meta",
            run_id="run_meta",
            event_id="evt_meta",
            capture_mode=EvidenceCaptureMode.METADATA,
            query=RetrievalQuery(query=query, query_digest=query_digest(query)),
        )


def test_unknown_evidence_fields_are_rejected(tmp_path: Path) -> None:
    assert EvidenceForwardCompatibilityPolicy.REJECT.value == "reject"
    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps(
            {
                "evidence_schema_version": "0.1",
                "records": [
                    {
                        "evidence_id": "evd_unknown",
                        "run_id": "run_unknown",
                        "event_id": "evt_unknown",
                        "kind": "retrieval",
                        "future_field": "value",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="future_field"):
        EvidenceManifest.model_validate_json(path.read_text())
