"""Optional evidence sidecar models and persistence for `.sftrace` bundles."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.models import JsonValue, Trace
from stepfork.trace.redaction import REDACTION_REPLACEMENT, redact_json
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

TRUNCATION_MARKER = "[TRUNCATED]"
UNAVAILABLE_MARKER = "[UNAVAILABLE]"

# In addition to the core redaction vocabulary, evidence capture treats these
# common names as sensitive. Redaction is best-effort and never a claim of
# anonymity; see docs/rag.md.
EVIDENCE_SENSITIVE_KEYS = frozenset(
    {
        "token",
        "tokenvalue",
        "accesstoken",
        "refreshtoken",
        "idtoken",
        "accesskey",
        "secretaccesskey",
        "secretkey",
        "credential",
        "credentials",
        "cookie",
        "sessionid",
        "passphrase",
        "authorizationheader",
        "xapikey",
    }
)

# Volatile observation fields are excluded before capture digests are computed.
VOLATILE_EVIDENCE_KEYS = frozenset(
    {
        "timestamp",
        "createdat",
        "durationms",
        "pid",
        "processid",
        "absolutepath",
        "objectid",
    }
)


class EvidenceForwardCompatibilityPolicy(StrEnum):
    """Explicit policy for evidence kinds and fields this reader does not know."""

    REJECT = "reject"


EVIDENCE_FORWARD_COMPATIBILITY = EvidenceForwardCompatibilityPolicy.REJECT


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


def _normalize_evidence_key(key: str) -> str:
    camel_split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key)
    return re.sub(r"[^a-z0-9]", "", camel_split.lower())


def _redact_extra_sensitive_keys(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {
            key: (
                REDACTION_REPLACEMENT
                if _normalize_evidence_key(key) in EVIDENCE_SENSITIVE_KEYS
                else _redact_extra_sensitive_keys(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_extra_sensitive_keys(item) for item in value]
    return value


def sanitize_evidence_value(value: JsonValue) -> JsonValue:
    """Redact sensitive evidence values before digesting or persisting.

    Redaction is key-aware and recursive, so credentials nested inside query,
    document, or context payloads never reach a digest preimage or the sidecar.
    """
    return redact_json(_redact_extra_sensitive_keys(value)).value


def _payload_bytes(value: JsonValue) -> int:
    return len(canonical_json_bytes(value))


def strip_volatile_evidence_keys(value: JsonValue) -> JsonValue:
    """Remove volatile observation fields that must not affect digests."""
    if isinstance(value, dict):
        return {
            key: strip_volatile_evidence_keys(item)
            for key, item in value.items()
            if _normalize_evidence_key(key) not in VOLATILE_EVIDENCE_KEYS
        }
    if isinstance(value, list):
        return [strip_volatile_evidence_keys(item) for item in value]
    return value


def truncate_evidence_value(
    value: JsonValue,
    *,
    max_bytes: int = MAX_EVIDENCE_BYTES,
) -> tuple[JsonValue, bool]:
    """Return a deterministic, explicitly truncated redacted value.

    Truncation is never silent: the returned value is wrapped with a marker and
    callers must copy the boolean into record ``truncated`` metadata.
    """
    if max_bytes <= 0:
        raise EvidenceValidationError("max_bytes must be positive")
    sanitized = sanitize_evidence_value(value)
    if _payload_bytes(sanitized) <= max_bytes:
        return sanitized, False
    if isinstance(sanitized, str):
        budget = max_bytes - len(TRUNCATION_MARKER) - 3
        if budget < 0:
            return TRUNCATION_MARKER[:max_bytes], True
        prefix = sanitized.encode("utf-8")[:budget].decode("utf-8", errors="ignore")
        return f"{prefix}...{TRUNCATION_MARKER}", True
    if isinstance(sanitized, list):
        kept: list[JsonValue] = []
        for item in sanitized:
            candidate_items = [*kept, item]
            if (
                _payload_bytes({"truncated": True, "value": candidate_items})
                > max_bytes
            ):
                break
            kept.append(item)
        return {"truncated": True, "value": kept}, True
    if isinstance(sanitized, dict):
        kept_dict: dict[str, JsonValue] = {}
        for key in sorted(sanitized):
            candidate_mapping = {**kept_dict, key: sanitized[key]}
            if (
                _payload_bytes({"truncated": True, "value": candidate_mapping})
                > max_bytes
            ):
                break
            kept_dict[key] = sanitized[key]
        return {"truncated": True, "value": kept_dict}, True
    return TRUNCATION_MARKER, True


def capture_evidence_value(
    value: JsonValue,
    *,
    keys: Sequence[str] | None = None,
    strip_volatile: bool = True,
    max_bytes: int = MAX_EVIDENCE_BYTES,
) -> tuple[JsonValue | None, bool]:
    """Select, sanitize, and deterministically truncate captured state."""
    selected: JsonValue = value
    if keys is not None and isinstance(value, dict):
        selected = {key: value[key] for key in sorted(keys) if key in value}
    if strip_volatile:
        selected = strip_volatile_evidence_keys(selected)
    return truncate_evidence_value(selected, max_bytes=max_bytes)


def _require_sanitized(value: JsonValue, label: str) -> None:
    """Reject values that claim to be pre-redacted but still contain secrets."""
    if sanitize_evidence_value(value) != value:
        raise EvidenceValidationError(f"{label} contains unredacted sensitive content")


def query_digest(query: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for a captured query value.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    if pre_redacted:
        _require_sanitized(query, "query")
    sanitized = query if pre_redacted else sanitize_evidence_value(query)
    return digest_json({"v": 1, "kind": "query", "query": sanitized})


def content_digest(content: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for captured retrieval content.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    if pre_redacted:
        _require_sanitized(content, "content")
    sanitized = content if pre_redacted else sanitize_evidence_value(content)
    return digest_json({"v": 1, "kind": "retrieval_content", "content": sanitized})


def retrieval_item_identity_digest(
    identity: Mapping[str, JsonValue], *, pre_redacted: bool = False
) -> str:
    """Deterministic digest for retrieval item identity (excludes rank/score)."""
    for forbidden in ("rank", "score", "content", "metadata"):
        if forbidden in identity:
            raise EvidenceValidationError(
                f"item identity must not contain {forbidden!r}; use ordering fields "
                "or content_digest/metadata_digest instead"
            )
    candidate = dict(identity)
    if pre_redacted:
        _require_sanitized(candidate, "item identity")
    sanitized = candidate if pre_redacted else sanitize_evidence_value(candidate)
    return digest_json({"v": 1, "kind": "retrieval_item", "item": sanitized})


def retrieval_results_digest(
    items: list[dict[str, JsonValue]], *, pre_redacted: bool = False
) -> str:
    """Deterministic digest for ordered observed retrieval results."""
    if pre_redacted:
        _require_sanitized(items, "results")
    sanitized = items if pre_redacted else sanitize_evidence_value(items)
    return digest_json({"v": 1, "kind": "retrieval_results", "items": sanitized})


def node_state_digest(
    value: JsonValue,
    *,
    stage: Literal["input", "output"],
    pre_redacted: bool = False,
) -> str:
    """Deterministic digest for node input or output state."""
    if pre_redacted:
        _require_sanitized(value, f"node {stage} state")
    sanitized = value if pre_redacted else sanitize_evidence_value(value)
    return digest_json({"v": 1, "kind": f"node_{stage}", "context": sanitized})


def assembled_context_digest(context: JsonValue, *, pre_redacted: bool = False) -> str:
    """Deterministic digest for captured assembled context.

    Redaction is applied before digesting unless ``pre_redacted`` is True.
    """
    if pre_redacted:
        _require_sanitized(context, "context")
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
    started_at: str | None = Field(default=None, min_length=1)
    status: Literal["ok", "error", "unavailable"] = "ok"
    error_type: str | None = Field(default=None, min_length=1)
    error_message: str | None = Field(default=None, min_length=1)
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
        _ensure_string_size("started_at", self.started_at)
        _ensure_string_size("error_type", self.error_type)
        _ensure_string_size("error_message", self.error_message)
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
    metadata_digest: str | None = Field(default=None, min_length=1)
    uri_digest: str | None = Field(default=None, min_length=1)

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
            ("metadata_digest", self.metadata_digest),
            ("uri_digest", self.uri_digest),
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
        if self.capture_mode is EvidenceCaptureMode.METADATA:
            if self.query is not None and self.query.query is not None:
                raise ValueError("metadata capture cannot persist raw query")
            if any(
                item.content is not None or item.metadata is not None
                for item in self.items
            ):
                raise ValueError(
                    "metadata capture cannot persist raw retrieval content"
                )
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
        if self.capture_mode is EvidenceCaptureMode.METADATA and any(
            state is not None
            for state in (
                self.input_state,
                self.assembled_context,
                self.output_state,
            )
        ):
            raise ValueError("metadata capture cannot persist raw context state")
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


def _sanitize_evidence_payload(payload: JsonValue) -> JsonValue:
    """Redact the whole evidence payload with key context intact."""
    return sanitize_evidence_value(payload)


def verify_record_digests(record: EvidenceRecord) -> list[str]:
    """Recompute persisted digests from their redacted captured representation."""
    issues: list[str] = []
    if isinstance(record, RetrievalEvidenceRecord):
        query = record.query
        if query is not None and query.query is not None and query.query_digest:
            expected = query_digest(query.query, pre_redacted=True)
            if expected != query.query_digest:
                issues.append(f"{record.evidence_id}: query_digest mismatch")
        for item in record.items:
            if item.content is not None and item.content_digest:
                expected = content_digest(item.content, pre_redacted=True)
                if expected != item.content_digest:
                    issues.append(f"{record.evidence_id}: content_digest mismatch")
            identity: dict[str, JsonValue] = {}
            for key in (
                "chunk_id",
                "document_id",
                "metadata_digest",
                "source_id",
                "uri",
                "uri_digest",
                "version",
                "content_digest",
            ):
                value = getattr(item, key)
                if value is not None:
                    identity[key] = value
            try:
                expected_item = retrieval_item_identity_digest(
                    identity, pre_redacted=True
                )
            except EvidenceValidationError as exc:
                issues.append(f"{record.evidence_id}: {exc}")
            else:
                if expected_item != item.item_digest:
                    issues.append(f"{record.evidence_id}: item_digest mismatch")
        results = record.results
        if results is not None and results.items and results.results_digest:
            observed: list[dict[str, JsonValue]] = [
                {
                    "item_digest": item.item_digest,
                    "rank": item.rank,
                    **({"score": item.score} if item.score is not None else {}),
                }
                for item in results.items
            ]
            without_scores: list[dict[str, JsonValue]] = [
                {"item_digest": item.item_digest, "rank": item.rank}
                for item in results.items
            ]
            candidates = {
                retrieval_results_digest(observed, pre_redacted=True),
                retrieval_results_digest(without_scores, pre_redacted=True),
            }
            if results.results_digest not in candidates:
                issues.append(f"{record.evidence_id}: results_digest mismatch")
    elif isinstance(record, ContextEvidenceRecord):
        for label, value, digest in (
            ("input_state_digest", record.input_state, record.input_state_digest),
            (
                "assembled_context_digest",
                record.assembled_context,
                record.assembled_context_digest,
            ),
            ("output_state_digest", record.output_state, record.output_state_digest),
        ):
            if value is None or digest is None:
                continue
            if label == "assembled_context_digest":
                expected = assembled_context_digest(value, pre_redacted=True)
            else:
                expected = node_state_digest(
                    value,
                    stage="input" if label == "input_state_digest" else "output",
                    pre_redacted=True,
                )
            if expected != digest:
                issues.append(f"{record.evidence_id}: {label} mismatch")
    return issues


def copy_evidence_for_fork(
    manifest: EvidenceManifest | None,
    *,
    forked_trace: Trace,
    retained_event_ids: set[str],
) -> EvidenceManifest | None:
    """Filter evidence to retained references and normalize the fork run ID."""
    if manifest is None:
        return None

    def retained_ids(records: list[EvidenceRecord]) -> set[str]:
        return {
            record.evidence_id
            for record in records
            if isinstance(record, RetrievalEvidenceRecord)
        }

    records: list[EvidenceRecord] = [
        record
        for record in manifest.records
        if not isinstance(record, RetrievalEvidenceRecord)
        or record.event_id is None
        or record.event_id in retained_event_ids
    ]
    while True:
        evidence_ids = retained_ids(records)
        kept: list[EvidenceRecord] = []
        for record in records:
            if isinstance(record, RetrievalEvidenceRecord):
                if record.event_id is None or record.event_id in retained_event_ids:
                    kept.append(record)
                continue
            if (
                record.event_id is not None
                and record.event_id not in retained_event_ids
            ):
                continue
            if any(
                event_id not in retained_event_ids
                for event_id in record.source_event_ids
            ):
                continue
            if any(
                evidence_id not in evidence_ids
                for evidence_id in record.retrieval_evidence_ids
            ):
                continue
            source = record.assembled_context_source
            if (
                source is not None
                and source.kind == "llm_request"
                and source.event_id not in retained_event_ids
            ):
                continue
            if (
                source is not None
                and source.kind == "snapshot"
                and source.evidence_id not in evidence_ids
            ):
                continue
            kept.append(record)
        if retained_ids(kept) == evidence_ids and len(kept) == len(records):
            records = kept
            break
        records = kept

    copied = [
        record.model_copy(update={"run_id": forked_trace.run_id}, deep=True)
        for record in records
    ]
    result = EvidenceManifest(records=copied)
    issues = validate_evidence_manifest(result, forked_trace)
    if issues:
        raise EvidenceValidationError("; ".join(issues))
    return result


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


def validate_evidence_manifest(
    manifest: EvidenceManifest,
    trace: Trace,
    *,
    verify_digests: bool = False,
) -> list[str]:
    """Return validation issues for evidence references against a trace."""
    issues: list[str] = []
    event_ids = {event.id for event in trace.events}
    evidence_ids = {record.evidence_id for record in manifest.records}
    for record in manifest.records:
        if verify_digests:
            issues.extend(verify_record_digests(record))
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
    bundle_path: str | Path,
    trace: Trace,
    *,
    verify_digests: bool = True,
) -> EvidenceManifest | None:
    """Read evidence manifest and validate references and digests."""
    manifest = read_evidence_manifest(bundle_path)
    if manifest is None:
        return None
    issues = validate_evidence_manifest(manifest, trace, verify_digests=verify_digests)
    if issues:
        raise TraceStorageError(
            f"{EVIDENCE_FILE} has invalid references: " + "; ".join(issues)
        )
    return manifest
