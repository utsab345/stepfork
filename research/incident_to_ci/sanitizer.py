"""Deterministic, configured-value sanitization for `.sftrace` bundles."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from stepfork.export.receipt import bundle_digest
from stepfork.trace.integrity import (
    INTEGRITY_FILE,
    IntegrityStatus,
    verify_bundle_integrity,
)
from stepfork.trace.models import JsonValue, Trace
from stepfork.trace.redaction import (
    REDACTION_REPLACEMENT,
    SENSITIVE_KEY_NORMALIZED,
    RedactionManifest,
    SanitizationMetadata,
)
from stepfork.trace.storage import (
    EVENTS_FILE,
    EVIDENCE_FILE,
    FORK_FILE,
    MANIFEST_FILE,
    REDACTIONS_FILE,
    TraceStorageError,
    load_trace,
    save_trace,
)
from stepfork.trace.validation import validate_bundle

TRACE_PROTECTED_FIELDS = frozenset({"run_id", "created_at", "status", "totals"})
EVENT_PROTECTED_FIELDS = frozenset(
    {
        "id",
        "run_id",
        "parent_id",
        "step",
        "type",
        "timestamp",
        "duration_ms",
        "status",
        "replay_policy",
        "input_hash",
        "output_hash",
        "redactions",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "cost_usd",
        "run_status",
    }
)
_PLACEHOLDER_RE = re.compile(r"<[A-Za-z][A-Za-z0-9_]*_[0-9]+>")


class SanitizationError(ValueError):
    """Raised when a trace cannot be sanitized without ambiguity."""


@dataclass(frozen=True)
class SanitizationRules:
    """Explicit value and field-name rules for trace sanitization."""

    sensitive_fields: frozenset[str]
    value_replacements: Mapping[str, str]


@dataclass(frozen=True)
class SanitizationResult:
    """Result of writing a separate sanitized trace bundle."""

    output_path: Path
    source_bundle_sha256: str
    replacement_count: int


def sanitize_trace_bundle(
    source_path: Path,
    output_path: Path,
    rules: SanitizationRules,
) -> SanitizationResult:
    """Write a sanitized copy while leaving the source bundle untouched."""
    source_path = source_path.expanduser().resolve()
    output_path = output_path.expanduser().resolve()
    if source_path == output_path:
        raise SanitizationError("source and sanitized trace paths must be different")
    if output_path.is_relative_to(source_path):
        raise SanitizationError("sanitized output must not be inside the source bundle")
    if source_path.suffix != ".sftrace" or output_path.suffix != ".sftrace":
        raise SanitizationError("source and output paths must end with .sftrace")
    if not source_path.is_dir():
        raise SanitizationError("source trace must be an existing .sftrace directory")
    if output_path.exists():
        raise SanitizationError(f"output bundle already exists: {output_path}")
    _require_supported_bundle_files(source_path)

    validation = validate_bundle(source_path, strict=True)
    if not validation.valid:
        codes = sorted({issue.code for issue in validation.issues})
        raise SanitizationError(
            f"source trace failed strict validation: {', '.join(codes)}"
        )
    integrity = verify_bundle_integrity(source_path)
    if integrity.status is not IntegrityStatus.VERIFIED:
        raise SanitizationError(
            "source trace must have verified integrity before sanitization"
        )

    source_digest = bundle_digest(source_path)
    try:
        trace = load_trace(source_path)
    except TraceStorageError as exc:
        raise SanitizationError("source trace could not be loaded") from exc

    prior_redactions = RedactionManifest.model_validate_json(
        (source_path / REDACTIONS_FILE).read_bytes()
    )
    trusted_placeholders = _trusted_placeholders(prior_redactions)
    sanitizer = _ValueSanitizer(
        rules,
        trusted_placeholders=trusted_placeholders,
    )
    sanitized_payload = sanitizer.sanitize(trace.model_dump(mode="json"))
    sanitized_trace = Trace.model_validate(sanitized_payload)
    _assert_no_source_values(sanitized_payload, sanitizer.sensitive_values)
    sanitized_prior_entries = [
        entry.model_copy(
            update={
                "path": sanitizer.sanitize_metadata_text(entry.path),
                "reason": sanitizer.sanitize_metadata_text(entry.reason),
            }
        )
        for entry in prior_redactions.entries
    ]
    _assert_no_source_values(
        [entry.model_dump(mode="json") for entry in sanitized_prior_entries],
        sanitizer.sensitive_values,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=f".{output_path.name}.sanitize-", dir=output_path.parent
    ) as temporary_dir:
        staged_path = Path(temporary_dir) / "sanitized.sftrace"
        metadata = SanitizationMetadata(
            source_bundle_sha256=source_digest,
            placeholder_tokens=sanitizer.placeholder_tokens,
        )
        try:
            save_trace(
                sanitized_trace,
                staged_path,
                sanitization=metadata,
                prior_redactions=RedactionManifest(entries=sanitized_prior_entries),
            )
        except (OSError, TraceStorageError, ValueError) as exc:
            raise SanitizationError("sanitized trace could not be saved") from exc

        _assert_no_source_values_in_bundle(staged_path, sanitizer.sensitive_values)
        output_integrity = verify_bundle_integrity(staged_path)
        if output_integrity.status is not IntegrityStatus.VERIFIED:
            raise SanitizationError("sanitized trace failed integrity verification")
        output_validation = validate_bundle(staged_path, strict=True)
        if not output_validation.valid:
            raise SanitizationError("sanitized trace failed strict validation")
        if bundle_digest(source_path) != source_digest:
            raise SanitizationError("source trace changed during sanitization")
        staged_path.rename(output_path)

    return SanitizationResult(
        output_path=output_path,
        source_bundle_sha256=source_digest,
        replacement_count=sanitizer.replacement_count,
    )


class _ValueSanitizer:
    def __init__(
        self,
        rules: SanitizationRules,
        *,
        trusted_placeholders: frozenset[str] = frozenset(),
    ) -> None:
        if not isinstance(rules.value_replacements, Mapping):
            raise SanitizationError("value replacements must be a mapping")
        self.field_names = {_normalize_key(name) for name in rules.sensitive_fields}
        if any(not name for name in self.field_names):
            raise SanitizationError("sensitive field names must not be empty")
        if any(
            not isinstance(value, str) or not value for value in rules.sensitive_fields
        ):
            raise SanitizationError("sensitive field names must be non-empty strings")
        self.replacements: dict[str, str] = {}
        configured_targets: set[str] = set()
        for secret, placeholder in rules.value_replacements.items():
            if not isinstance(secret, str) or not secret:
                raise SanitizationError(
                    "configured source values must be non-empty strings"
                )
            if not isinstance(placeholder, str) or not placeholder:
                raise SanitizationError(
                    "configured placeholders must be non-empty strings"
                )
            if secret == placeholder:
                raise SanitizationError("a replacement cannot equal its source value")
            if placeholder in configured_targets:
                raise SanitizationError(
                    "distinct configured source values share a placeholder"
                )
            if secret in trusted_placeholders:
                raise SanitizationError(
                    "a configured source value is already a trusted placeholder"
                )
            configured_targets.add(placeholder)
            self.replacements[secret] = placeholder

        self._trusted_placeholders = set(trusted_placeholders)
        self._reserved_placeholders = set(trusted_placeholders)
        self._reserved_placeholders.update(configured_targets)
        self._active_configured_sources: set[str] = set()
        self._field_counters: dict[str, int] = {}
        self._automatic_values: set[str] = set()
        self.replacement_count = 0

    @property
    def placeholder_tokens(self) -> list[str]:
        return sorted(self._reserved_placeholders | set(self.replacements.values()))

    @property
    def sensitive_values(self) -> tuple[str, ...]:
        return tuple(sorted(self.replacements, key=lambda value: (-len(value), value)))

    def sanitize(self, value: Any) -> Any:
        if not isinstance(value, dict) or not {
            "run_id",
            "agent_name",
            "events",
        }.issubset(value):
            raise SanitizationError("expected a serialized Trace object")
        self._collect_sensitive_values(value, trace_root=True)
        self._apply_automatic_redactions()
        self._validate_placeholders()
        sanitized = self._sanitize_value(value, trace_root=True)
        _assert_no_source_values(sanitized, self.sensitive_values)
        return sanitized

    def sanitize_payload(self, value: Any) -> Any:
        """Sanitize a general JSON payload, without Trace structural fields."""
        self._collect_sensitive_values(value)
        self._apply_automatic_redactions()
        self._validate_placeholders()
        sanitized = self._sanitize_value(value)
        _assert_no_source_values(sanitized, self.sensitive_values)
        return sanitized

    def _apply_automatic_redactions(self) -> None:
        for secret in sorted(self._automatic_values):
            self.replacements[secret] = REDACTION_REPLACEMENT

    def sanitize_metadata_text(self, value: str) -> str:
        return self._replace_text(value)

    def _validate_placeholders(self) -> None:
        owners: dict[str, str] = {}
        for secret, placeholder in self.replacements.items():
            if secret in placeholder:
                raise SanitizationError(
                    "a placeholder contains a configured source value"
                )
            owner = owners.get(placeholder)
            if owner is not None and owner != secret:
                raise SanitizationError(
                    "distinct sensitive source values share a placeholder"
                )
            if (
                secret in self._active_configured_sources
                and placeholder in self._trusted_placeholders
            ):
                raise SanitizationError(
                    "configured placeholder collides with trusted redaction metadata"
                )
            owners[placeholder] = secret
        for secret in self.replacements:
            if any(secret in placeholder for placeholder in owners):
                raise SanitizationError(
                    "a placeholder contains a configured source value"
                )

    def _collect_sensitive_values(
        self,
        value: Any,
        category: str | None = None,
        *,
        trace_root: bool = False,
        event: bool = False,
    ) -> None:
        if isinstance(value, dict):
            for key in sorted(value):
                if not isinstance(key, str):
                    raise SanitizationError("trace object contains a non-string key")
                if key not in self._trusted_placeholders:
                    self._mark_configured_sources(key)
                normalized_key = _normalize_key(key)
                protected = (trace_root and key in TRACE_PROTECTED_FIELDS) or (
                    event and key in EVENT_PROTECTED_FIELDS
                )
                if protected:
                    if normalized_key in self.field_names:
                        raise SanitizationError(
                            f"sensitive field {key!r} is protected trace structure"
                        )
                    continue
                if normalized_key in SENSITIVE_KEY_NORMALIZED:
                    if isinstance(value[key], str):
                        if value[key] and value[key] != REDACTION_REPLACEMENT:
                            self._automatic_values.add(value[key])
                        continue
                    if value[key] is not None:
                        raise SanitizationError(
                            f"automatically redacted field {key!r} must be a string"
                        )
                item_category = (
                    _placeholder_category(key)
                    if normalized_key in self.field_names
                    else category
                )
                if trace_root and key == "events":
                    for event_value in value[key]:
                        self._collect_sensitive_values(
                            event_value,
                            item_category,
                            event=True,
                        )
                else:
                    self._collect_sensitive_values(value[key], item_category)
            return
        if isinstance(value, list):
            for item in value:
                self._collect_sensitive_values(item, category, event=event)
            return
        if isinstance(value, str):
            if value in self._trusted_placeholders:
                return
            self._mark_configured_sources(value)
        if category is None or value is None:
            return
        if not isinstance(value, str):
            raise SanitizationError(
                f"sensitive field {category!r} contains a non-string value"
            )
        if value and value not in self.replacements:
            token = self._allocate_placeholder(category)
            self.replacements[value] = token

    def _mark_configured_sources(self, text: str) -> None:
        for secret in self.replacements:
            if secret in text:
                self._active_configured_sources.add(secret)

    def _allocate_placeholder(self, category: str) -> str:
        while True:
            counter = self._field_counters.get(category, 0) + 1
            self._field_counters[category] = counter
            token = f"<{category.upper()}_{counter}>"
            if token not in self._reserved_placeholders:
                self._reserved_placeholders.add(token)
                return token

    def _sanitize_value(
        self,
        value: Any,
        *,
        trace_root: bool = False,
        event: bool = False,
    ) -> Any:
        if isinstance(value, dict):
            sanitized: dict[str, Any] = {}
            for key, item in value.items():
                protected = (trace_root and key in TRACE_PROTECTED_FIELDS) or (
                    event and key in EVENT_PROTECTED_FIELDS
                )
                if protected:
                    sanitized[key] = item
                    continue
                if trace_root and key == "events":
                    sanitized[key] = [
                        self._sanitize_value(event_value, event=True)
                        for event_value in item
                    ]
                    continue
                sanitized_key = self._replace_text(key)
                if sanitized_key in sanitized:
                    raise SanitizationError(
                        "sanitization would merge two dictionary keys"
                    )
                sanitized[sanitized_key] = self._sanitize_value(item)
            return sanitized
        if isinstance(value, list):
            return [self._sanitize_value(item) for item in value]
        if isinstance(value, str):
            return self._replace_text(value)
        return value

    def _replace_text(self, text: str) -> str:
        if not self.replacements:
            return text
        sensitive_pattern = re.compile(
            "|".join(re.escape(value) for value in self.sensitive_values)
        )

        def replace_untrusted_segment(segment: str) -> str:
            replaced, count = sensitive_pattern.subn(
                lambda match: self.replacements[match.group(0)],
                segment,
            )
            self.replacement_count += count
            return replaced

        if not self._trusted_placeholders:
            return replace_untrusted_segment(text)
        trusted_pattern = re.compile(
            "("
            + "|".join(
                re.escape(value)
                for value in sorted(self._trusted_placeholders, key=len, reverse=True)
            )
            + ")"
        )
        return "".join(
            part
            if part in self._trusted_placeholders
            else replace_untrusted_segment(part)
            for part in trusted_pattern.split(text)
        )


def _normalize_key(value: str) -> str:
    if not isinstance(value, str):
        raise SanitizationError("object keys and sensitive field names must be strings")
    return "".join(character for character in value.casefold() if character.isalnum())


def _placeholder_category(value: str) -> str:
    category = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").upper()
    return category or "FIELD"


def _trusted_placeholders(manifest: RedactionManifest) -> frozenset[str]:
    placeholders = {
        token
        for entry in manifest.entries
        for text in (entry.path, entry.reason, entry.replacement)
        for token in _PLACEHOLDER_RE.findall(text)
    }
    placeholders.update(entry.replacement for entry in manifest.entries)
    if manifest.sanitization is not None:
        placeholders.update(
            token
            for token in manifest.sanitization.placeholder_tokens
            if token == REDACTION_REPLACEMENT or _PLACEHOLDER_RE.fullmatch(token)
        )
    return frozenset(placeholders)


def _require_supported_bundle_files(source_path: Path) -> None:
    allowed = {
        EVENTS_FILE,
        EVIDENCE_FILE,
        FORK_FILE,
        INTEGRITY_FILE,
        MANIFEST_FILE,
        REDACTIONS_FILE,
    }
    files = {
        path.relative_to(source_path).as_posix()
        for path in source_path.rglob("*")
        if path.is_file()
    }
    unknown = files - allowed
    if unknown:
        raise SanitizationError(
            "source trace contains unsupported bundle files: "
            + ", ".join(sorted(unknown))
        )
    if (source_path / FORK_FILE).is_file() or (source_path / EVIDENCE_FILE).is_file():
        raise SanitizationError(
            "fork and evidence sidecars require separate review and are not "
            "preserved by this sanitizer"
        )


def _assert_no_source_values(value: Any, source_values: tuple[str, ...]) -> None:
    serialized = json.dumps(value, ensure_ascii=False, sort_keys=True)
    leaked = [secret for secret in source_values if secret in serialized]
    if leaked:
        raise SanitizationError(
            "one or more configured source values remain after sanitization"
        )


def sanitize_json_payload(
    value: JsonValue, rules: SanitizationRules
) -> tuple[JsonValue, int]:
    """Sanitize a standalone JSON payload using the same trace value rules."""
    if not _is_json_value(value):
        raise SanitizationError("payload contains values outside the JSON data model")
    sanitizer = _ValueSanitizer(rules)
    sanitized = sanitizer.sanitize_payload(value)
    return cast(JsonValue, sanitized), sanitizer.replacement_count


def _is_json_value(value: Any) -> bool:
    if value is None or isinstance(value, str | bool | int):
        return True
    if isinstance(value, float):
        return value == value and value not in (float("inf"), float("-inf"))
    if isinstance(value, list):
        return all(_is_json_value(item) for item in value)
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _is_json_value(item) for key, item in value.items()
        )
    return False


def _assert_no_source_values_in_bundle(
    bundle_path: Path, source_values: tuple[str, ...]
) -> None:
    for path in bundle_path.rglob("*"):
        if not path.is_file():
            continue
        contents = path.read_text(encoding="utf-8")
        if any(secret in contents for secret in source_values):
            raise SanitizationError(
                "one or more configured source values remain in serialized trace data"
            )
