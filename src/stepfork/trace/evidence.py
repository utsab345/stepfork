"""Optional evidence sidecar models and persistence for `.sftrace` bundles."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.models import JsonValue, Trace
from stepfork.trace.redaction import redact_json
from stepfork.trace.storage import EVIDENCE_FILE, TraceStorageError

EVIDENCE_SCHEMA_VERSION = "0.1"
SUPPORTED_EVIDENCE_SCHEMA_VERSIONS = {EVIDENCE_SCHEMA_VERSION}

# Hard limits prevent accidental oversized persistence. These are intentionally
# strict for Phase 1; callers must reduce payload size rather than relying on
# silent truncation.
MAX_EVIDENCE_RECORDS = 10_000
MAX_EVIDENCE_ITEMS_PER_RECORD = 10_000
MAX_EVIDENCE_SOURCE_EVENT_IDS = 10_000
MAX_EVIDENCE_BYTES = 5_000_000
MAX_EVIDENCE_STRING_BYTES = 65_536
MAX_EVIDENCE_NODE_PATH_SEGMENTS = 128


class EvidenceCaptureMode(StrEnum):
    """How much evidence content was captured."""

    METADATA = "metadata"
    DIGESTS = "digests"
    REDACTED = "redacted"
    FULL = "full"


class EvidenceKind(StrEnum):
    """Supported evidence record kinds."""

    RETRIEVAL = "retrieval"
    CONTEXT = "context"


class EvidenceValidationError(TraceStorageError):
    """Raised when evidence metadata is invalid or unsafe to persist."""


def _sha256_hex(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_json(value: JsonValue) -> str:
    """SHA-256 digest of canonical JSON bytes for a JSON value."""
    return _sha256_hex(canonical_json_bytes(value))


def _ensure_size_limit(label: str, value: object) -> None:
    try:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    except (TypeError, ValueError) as exc:
        raise EvidenceValidationError(f"{label} is not JSON serializable") from exc
    if len(payload) > MAX_EVIDENCE_BYTES:
        raise EvidenceValidationError(
            f"{label} exceeds maximum size "
            f"({len(payload)} > {MAX_EVIDENCE_BYTES} bytes)"
        )


def _ensure_string_size(label: str, value: str | None) -> None:
    if value is None:
        return
    size = len(value.encode("utf-8"))
    if size > MAX_EVIDENCE_STRING_BYTES:
        raise EvidenceValidationError(
            f"{label} exceeds maximum string size "
            f"({size} > {MAX_EVIDENCE_STRING_BYTES} bytes)"
        )


def sanitize_evidence_value(value: JsonValue) -> JsonValue:
    """Redact sensitive evidence values before digesting or persisting."""
    return redact_json(value).value


def query_digest(query: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for a captured query value.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    sanitized = query if pre_redacted else sanitize_evidence_value(query)
    return digest_json({"v": 1, "kind": "query", "query": sanitized})


def content_digest(content: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for captured retrieval content.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    sanitized = content if pre_redacted else sanitize_evidence_value(content)
    return digest_json({"v": 1, "kind": "retrieval_content", "content": sanitized})


def retrieval_item_identity_digest(
    identity: dict[str, JsonValue], *, pre_redacted: bool = False
) -> str:
    """Deterministic digest for retrieval item identity (excludes rank/score)."""
    sanitized = identity if pre_redacted else sanitize_evidence_value(identity)
    return digest_json({"v": 1, "kind": "retrieval_item", "item": sanitized})


def retrieval_results_digest(
    items: list[dict[str, JsonValue]], *, pre_redacted: bool = False
) -> str:
    """Deterministic digest for ordered observed retrieval results."""
    sanitized = items if pre_redacted else sanitize_evidence_value(items)
    return digest_json({"v": 1, "kind": "retrieval_results", "items": sanitized})


def assembled_context_digest(context: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for captured assembled context.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    sanitized = context if pre_redacted else sanitize_evidence_value(context)
    return digest_json({"v": 1, "kind": "assembled_context", "context": sanitized})


class EvidenceBase(BaseModel):
    """Common fields for evidence records."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    event_id: str | None = Field(default=None, min_length=1)
    node_execution_id: str | None = Field(default=None, min_length=1)
    parent_node_execution_id: str | None = Field(default=None, min_length=1)
    node_path: list[str] | None = None
    step: int | None = Field(default=None, ge=0)
    capture_mode: EvidenceCaptureMode = EvidenceCaptureMode.DIGESTS
    redactions: list[str] = Field(default_factory=list)
    truncated: bool = False

    @model_validator(mode="after")
    def _validate_common(self) -> EvidenceBase:
        if self.event_id is None and self.node_execution_id is None:
            raise ValueError("evidence record requires event_id or node_execution_id")
        if self.node_path is not None:
            if len(self.node_path) > MAX_EVIDENCE_NODE_PATH_SEGMENTS:
                raise ValueError("node_path exceeds maximum segments")
            for segment in self.node_path:
                if not isinstance(segment, str) or not segment:
                    raise ValueError("node_path segments must be non-empty strings")
                _ensure_string_size("node_path segment", segment)
        _ensure_string_size("evidence_id", self.evidence_id)
        _ensure_string_size("run_id", self.run_id)
        _ensure_string_size("event_id", self.event_id)
        _ensure_string_size("node_execution_id", self.node_execution_id)
        _ensure_string_size("parent_node_execution_id", self.parent_node_execution_id)
        return self


class RetrievalQuery(BaseModel):
    """Captured query evidence."""

    model_config = ConfigDict(extra="forbid")

    query: JsonValue | None = None
    query_digest: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_query(self) -> RetrievalQuery:
        if self.query is None and self.query_digest is None:
            raise ValueError("query evidence requires query or query_digest")
        _ensure_string_size("query_digest", self.query_digest)
        if self.query is not None:
            _ensure_size_limit("query", self.query)
        return self


class RetrievalObservedItem(BaseModel):
    """Ordered observation of a retrieval item."""

    model_config = ConfigDict(extra="forbid")

    item_digest: str = Field(min_length=1)
    rank: int = Field(ge=1)
    score: float | None = None

    @model_validator(mode="after")
    def _validate_observed(self) -> RetrievalObservedItem:
        _ensure_string_size("item_digest", self.item_digest)
        return self


class RetrievalResults(BaseModel):
    """Ordered retrieval results."""

    model_config = ConfigDict(extra="forbid")

    results_digest: str | None = Field(default=None, min_length=1)
    items: list[RetrievalObservedItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_results(self) -> RetrievalResults:
        _ensure_string_size("results_digest", self.results_digest)
        if len(self.items) > MAX_EVIDENCE_ITEMS_PER_RECORD:
            raise ValueError("results exceed maximum item count")
        return self


class RetrievalItem(BaseModel):
    """Retrieval item identity/metadata evidence."""

    model_config = ConfigDict(extra="forbid")

    item_digest: str = Field(min_length=1)
    source_id: str | None = Field(default=None, min_length=1)
    document_id: str | None = Field(default=None, min_length=1)
    chunk_id: str | None = Field(default=None, min_length=1)
    version: str | None = Field(default=None, min_length=1)
    uri: str | None = Field(default=None, min_length=1)
    content: JsonValue | None = None
    content_digest: str | None = Field(default=None, min_length=1)
    metadata: JsonValue | None = None

    @model_validator(mode="after")
    def _validate_item(self) -> RetrievalItem:
        for label, value in (
            ("item_digest", self.item_digest),
            ("source_id", self.source_id),
            ("document_id", self.document_id),
            ("chunk_id", self.chunk_id),
            ("version", self.version),
            ("uri", self.uri),
            ("content_digest", self.content_digest),
        ):
            _ensure_string_size(label, value)
        if self.content is not None:
            _ensure_size_limit("retrieval item content", self.content)
        if self.metadata is not None:
            _ensure_size_limit("retrieval item metadata", self.metadata)
        return self


class RetrievalEvidenceRecord(EvidenceBase):
    """Evidence for a retrieval boundary observation."""

    kind: Literal[EvidenceKind.RETRIEVAL] = EvidenceKind.RETRIEVAL
    retriever: str | None = Field(default=None, min_length=1)
    index_id: str | None = Field(default=None, min_length=1)
    collection: str | None = Field(default=None, min_length=1)
    namespace: str | None = Field(default=None, min_length=1)
    embedding_model: str | None = Field(default=None, min_length=1)
    top_k: int | None = Field(default=None, ge=0)
    result_count: int | None = Field(default=None, ge=0)
    query: RetrievalQuery | None = None
    results: RetrievalResults | None = None
    items: list[RetrievalItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_retrieval(self) -> RetrievalEvidenceRecord:
        for label, value in (
            ("retriever", self.retriever),
            ("index_id", self.index_id),
            ("collection", self.collection),
            ("namespace", self.namespace),
            ("embedding_model", self.embedding_model),
        ):
            _ensure_string_size(label, value if isinstance(value, str) else None)
        if len(self.items) > MAX_EVIDENCE_ITEMS_PER_RECORD:
            raise ValueError("retrieval items exceed maximum item count")
        return self


class ContextSource(BaseModel):
    """Reference to assembled context source."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["llm_request", "snapshot", "unavailable"]
    event_id: str | None = Field(default=None, min_length=1)
    evidence_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_source(self) -> ContextSource:
        if self.kind == "llm_request" and not self.event_id:
            raise ValueError("llm_request source requires event_id")
        if self.kind == "snapshot" and not self.evidence_id:
            raise ValueError("snapshot source requires evidence_id")
        _ensure_string_size("source event_id", self.event_id)
        _ensure_string_size("source evidence_id", self.evidence_id)
        return self


class ContextEvidenceRecord(EvidenceBase):
    """Evidence for node input/assembled/output context observation."""

    kind: Literal[EvidenceKind.CONTEXT] = EvidenceKind.CONTEXT
    status: Literal["ok", "error"] = "ok"
    input_state_digest: str | None = Field(default=None, min_length=1)
    assembled_context_digest: str | None = Field(default=None, min_length=1)
    output_state_digest: str | None = Field(default=None, min_length=1)
    input_state: JsonValue | None = None
    assembled_context: JsonValue | None = None
    output_state: JsonValue | None = None
    assembled_context_source: ContextSource | None = None
    selected_keys: list[str] = Field(default_factory=list)
    changed_keys: list[str] = Field(default_factory=list)
    source_event_ids: list[str] = Field(default_factory=list)
    retrieval_evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_context(self) -> ContextEvidenceRecord:
        digest_fields: list[tuple[str, str | None]] = [
            ("input_state_digest", self.input_state_digest),
            ("assembled_context_digest", self.assembled_context_digest),
            ("output_state_digest", self.output_state_digest),
        ]
        for label, value in digest_fields:
            _ensure_string_size(label, value)
        state_fields: list[tuple[str, JsonValue | None]] = [
            ("input_state", self.input_state),
            ("assembled_context", self.assembled_context),
            ("output_state", self.output_state),
        ]
        for label, state_value in state_fields:
            if state_value is not None:
                _ensure_size_limit(label, state_value)
        for label, values, limit in (
            ("source_event_ids", self.source_event_ids, MAX_EVIDENCE_SOURCE_EVENT_IDS),
            (
                "retrieval_evidence_ids",
                self.retrieval_evidence_ids,
                MAX_EVIDENCE_SOURCE_EVENT_IDS,
            ),
            ("selected_keys", self.selected_keys, MAX_EVIDENCE_SOURCE_EVENT_IDS),
            ("changed_keys", self.changed_keys, MAX_EVIDENCE_SOURCE_EVENT_IDS),
        ):
            if len(values) > limit:
                raise ValueError(f"{label} exceeds maximum count")
            for item in values:
                if not isinstance(item, str) or not item:
                    raise ValueError(f"{label} must contain non-empty strings")
                _ensure_string_size(label, item)
        return self


EvidenceRecord = Annotated[
    RetrievalEvidenceRecord | ContextEvidenceRecord,
    Field(discriminator="kind"),
]


class EvidenceManifest(BaseModel):
    """Optional evidence sidecar manifest."""

    model_config = ConfigDict(extra="forbid")

    evidence_schema_version: str = EVIDENCE_SCHEMA_VERSION
    records: list[EvidenceRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_manifest(self) -> EvidenceManifest:
        if self.evidence_schema_version not in SUPPORTED_EVIDENCE_SCHEMA_VERSIONS:
            raise ValueError(
                f"unsupported evidence schema version {self.evidence_schema_version!r}"
            )
        if len(self.records) > MAX_EVIDENCE_RECORDS:
            raise ValueError("evidence records exceed maximum count")
        seen: set[str] = set()
        for record in self.records:
            if record.evidence_id in seen:
                raise ValueError(f"duplicate evidence_id {record.evidence_id!r}")
            seen.add(record.evidence_id)
        return self


def _sanitize_evidence_payload(payload: object) -> object:
    """Redact sensitive values in evidence payload before persistence."""
    if isinstance(payload, dict):
        return {k: _sanitize_evidence_payload(v) for k, v in payload.items()}
    if isinstance(payload, list):
        return [_sanitize_evidence_payload(v) for v in payload]
    if isinstance(payload, str):
        return sanitize_evidence_value(payload)
    return payload


def write_evidence_manifest(
    bundle_path: str | Path, manifest: EvidenceManifest
) -> Path:
    """Write validated evidence manifest into a bundle.

    Redaction is applied before persistence. Digests included in the manifest
    must be computed over redacted/captured representations.
    """
    path = Path(bundle_path) / EVIDENCE_FILE
    raw_payload = manifest.model_dump(mode="json", exclude_none=True)
    sanitized_payload = _sanitize_evidence_payload(raw_payload)
    _ensure_size_limit(EVIDENCE_FILE, sanitized_payload)
    sanitized = EvidenceManifest.model_validate(sanitized_payload)
    payload = sanitized.model_dump(mode="json", exclude_none=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="",
    )
    return path


def read_evidence_manifest(bundle_path: str | Path) -> EvidenceManifest | None:
    """Read and validate evidence manifest, or None if absent."""
    path = Path(bundle_path) / EVIDENCE_FILE
    if not path.exists():
        return None
    if not path.is_file():
        raise TraceStorageError(f"{EVIDENCE_FILE} is not a file")
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise TraceStorageError(f"{EVIDENCE_FILE} cannot be read: {exc}") from exc
    if len(raw.encode("utf-8")) > MAX_EVIDENCE_BYTES:
        raise TraceStorageError(f"{EVIDENCE_FILE} exceeds maximum size")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TraceStorageError(f"{EVIDENCE_FILE} is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise TraceStorageError(f"{EVIDENCE_FILE} is not valid evidence metadata")
    try:
        return EvidenceManifest.model_validate(payload)
    except (ValidationError, ValueError, TypeError) as exc:
        raise TraceStorageError(
            f"{EVIDENCE_FILE} is not valid evidence metadata"
        ) from exc


def validate_evidence_manifest(manifest: EvidenceManifest, trace: Trace) -> list[str]:
    """Return validation issues for evidence references against a trace."""
    issues: list[str] = []
    event_ids = {event.id for event in trace.events}
    evidence_ids = {record.evidence_id for record in manifest.records}
    for record in manifest.records:
        if record.run_id != trace.run_id:
            issues.append(
                f"{record.evidence_id}: run_id {record.run_id!r} does not match "
                f"trace run_id {trace.run_id!r}"
            )
        if record.event_id is not None and record.event_id not in event_ids:
            issues.append(f"{record.evidence_id}: unknown event_id {record.event_id!r}")
        if isinstance(record, ContextEvidenceRecord):
            for event_id in record.source_event_ids:
                if event_id not in event_ids:
                    issues.append(
                        f"{record.evidence_id}: unknown source_event_id {event_id!r}"
                    )
            for evidence_id in record.retrieval_evidence_ids:
                if evidence_id not in evidence_ids:
                    issues.append(
                        f"{record.evidence_id}: unknown "
                        f"retrieval_evidence_id {evidence_id!r}"
                    )
            source = record.assembled_context_source
            if (
                source is not None
                and source.kind == "llm_request"
                and source.event_id not in event_ids
            ):
                issues.append(
                    f"{record.evidence_id}: unknown "
                    "assembled_context_source.event_id "
                    f"{source.event_id!r}"
                )
            if (
                source is not None
                and source.kind == "snapshot"
                and source.evidence_id not in evidence_ids
            ):
                issues.append(
                    f"{record.evidence_id}: unknown "
                    "assembled_context_source.evidence_id "
                    f"{source.evidence_id!r}"
                )
    return issues


def read_and_validate_evidence_manifest(
    bundle_path: str | Path, trace: Trace
) -> EvidenceManifest | None:
    """Read evidence manifest and validate references against trace."""
    manifest = read_evidence_manifest(bundle_path)
    if manifest is None:
        return None
    issues = validate_evidence_manifest(manifest, trace)
    if issues:
        raise TraceStorageError(
            f"{EVIDENCE_FILE} has invalid references: " + "; ".join(issues)
        )
    return manifest
