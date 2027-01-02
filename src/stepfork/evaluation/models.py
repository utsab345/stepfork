"""Declarative evaluation specifications and machine-readable reports."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from stepfork.trace.manifest import FailureInfo, RunStatus
from stepfork.trace.models import JsonValue


class EvaluationError(ValueError):
    """Raised when an evaluation specification or report is invalid."""


class CheckStatus(StrEnum):
    """Outcome of one deterministic evaluation check."""

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"
    NOT_EVALUATED = "not_evaluated"


class OutputExpectation(BaseModel):
    """Expectations over the final run output."""

    model_config = ConfigDict(extra="forbid")

    equals: JsonValue | None = None
    subset: JsonValue | None = None
    text_contains: list[str] = Field(default_factory=list)
    required_paths: list[str] = Field(default_factory=list)
    forbidden_paths: list[str] = Field(default_factory=list)
    expected_type: (
        Literal["object", "array", "string", "number", "boolean", "null"] | None
    ) = None

    @model_validator(mode="after")
    def _validate_strings(self) -> Self:
        for label, values in (
            ("text_contains", self.text_contains),
            ("required_paths", self.required_paths),
            ("forbidden_paths", self.forbidden_paths),
        ):
            if any(not isinstance(item, str) or not item for item in values):
                raise ValueError(f"{label} must contain non-empty strings")
        return self


class ArgumentExpectation(BaseModel):
    """Expected exact arguments for one tool occurrence."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    value: JsonValue
    occurrence: int | None = Field(default=None, ge=1)


class ToolOutputExpectation(BaseModel):
    """Expected exact output for one tool occurrence."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    value: JsonValue
    occurrence: int | None = Field(default=None, ge=1)


class TrajectoryExpectation(BaseModel):
    """Declarative expectations over ordered tool calls."""

    model_config = ConfigDict(extra="forbid")

    called: list[str] = Field(default_factory=list)
    not_called: list[str] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    arguments: list[ArgumentExpectation] = Field(default_factory=list)
    outputs: list[ToolOutputExpectation] = Field(default_factory=list)
    order: list[tuple[str, str]] = Field(default_factory=list)
    sequence: list[str] | None = None
    strict_sequence: bool = True
    max_steps: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_names(self) -> Self:
        for label, values in (
            ("called", self.called),
            ("not_called", self.not_called),
        ):
            if any(not isinstance(item, str) or not item for item in values):
                raise ValueError(f"{label} must contain non-empty tool names")
        for name, count in self.counts.items():
            if not isinstance(name, str) or not name:
                raise ValueError("counts must use non-empty tool names")
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError("counts must be non-negative integers")
        for pair in self.order:
            if len(pair) != 2 or any(not name for name in pair):
                raise ValueError("order must contain two non-empty tool names")
        if self.sequence is not None:
            if not self.sequence:
                raise ValueError("sequence must contain at least one tool")
            if any(not isinstance(name, str) or not name for name in self.sequence):
                raise ValueError("sequence must contain non-empty tool names")
        return self


class ErrorExpectation(BaseModel):
    """Expectations about a failed run."""

    model_config = ConfigDict(extra="forbid")

    should_fail: bool | None = None
    error_type: str | None = Field(default=None, min_length=1)
    message_contains: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_messages(self) -> Self:
        if any(not isinstance(item, str) or not item for item in self.message_contains):
            raise ValueError("message_contains must contain non-empty strings")
        return self


class RetrievalExpectation(BaseModel):
    """Expectations over captured retrieval evidence."""

    model_config = ConfigDict(extra="forbid")

    required_evidence: bool = False
    require_same_record: bool = False
    min_records: int = Field(default=0, ge=0)
    min_items: int = Field(default=0, ge=0)
    required_item_digests: list[str] = Field(default_factory=list)
    required_document_ids: list[str] = Field(default_factory=list)
    query_digest: str | None = Field(default=None, min_length=1)
    results_digest: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_digests(self) -> Self:
        for label, values in (
            ("required_item_digests", self.required_item_digests),
            ("required_document_ids", self.required_document_ids),
        ):
            if any(not isinstance(item, str) or not item for item in values):
                raise ValueError(f"{label} must contain non-empty strings")
        return self


class CustomEvaluatorRef(BaseModel):
    """Reference to a code-registered evaluator by name.

    Specifications never contain executable code. A custom reference only
    resolves when the caller supplies a matching callable to the evaluation
    API; otherwise the check is reported as an error.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    weight: float = Field(default=1.0, gt=0)


class EvaluationSpec(BaseModel):
    """Portable, reviewed expectations for one agent run."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["0.1"] = "0.1"
    name: str = Field(min_length=1)
    description: str | None = None
    output: OutputExpectation | None = None
    trajectory: TrajectoryExpectation | None = None
    errors: ErrorExpectation | None = None
    retrieval: RetrievalExpectation | None = None
    custom: list[CustomEvaluatorRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_expectation(self) -> Self:
        if (
            not any(
                value is not None
                for value in (
                    self.output,
                    self.trajectory,
                    self.errors,
                    self.retrieval,
                )
            )
            and not self.custom
        ):
            raise ValueError("evaluation spec must define at least one expectation")
        names = [item.name for item in self.custom]
        if len(names) != len(set(names)):
            raise ValueError("custom evaluator names must be unique")
        return self


class CheckResult(BaseModel):
    """Outcome of one evaluator check."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    status: CheckStatus
    message: str = ""
    weight: float = Field(default=1.0, gt=0)
    details: dict[str, JsonValue] = Field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status is CheckStatus.PASSED

    @property
    def failed(self) -> bool:
        return self.status in {CheckStatus.FAILED, CheckStatus.ERROR}


class ObservationSummary(BaseModel):
    """Small deterministic summary of the evaluated run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    agent_name: str
    status: RunStatus
    output: JsonValue | None = None
    failure: FailureInfo | None = None
    call_count: int = Field(ge=0)
    tool_call_count: int = Field(ge=0)
    llm_call_count: int = Field(ge=0)
    retrieval_record_count: int = Field(default=0, ge=0)
    retrieval_item_count: int = Field(default=0, ge=0)
    execution_error: str | None = None
    divergence: str | None = None
    evidence_error: str | None = None
    replay_mode: str | None = None
    source_status: RunStatus | None = None
    source_failure: FailureInfo | None = None


class EvaluationReport(BaseModel):
    """Machine-readable result of evaluating one observation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["0.1"] = "0.1"
    name: str = Field(min_length=1)
    passed: bool
    score: float = Field(ge=0, le=1)
    total: int = Field(ge=0)
    passed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    error_count: int = Field(ge=0)
    skipped_count: int = Field(ge=0)
    not_evaluated_count: int = Field(ge=0)
    checks: list[CheckResult] = Field(default_factory=list)
    observation: ObservationSummary

    @property
    def aggregate_status(self) -> str:
        """Explicit aggregate status derived from counts.

        INCONCLUSIVE takes precedence over PASSED when any required check
        returned NOT_EVALUATED. FAILED and ERROR take precedence over
        INCONCLUSIVE.
        """
        if self.error_count > 0:
            return "error"
        if self.failed_count > 0:
            return "failed"
        if self.not_evaluated_count > 0:
            return "inconclusive"
        return "passed"


_spec_adapter: TypeAdapter[EvaluationSpec] = TypeAdapter(EvaluationSpec)


def load_evaluation_spec(path: str | Path) -> EvaluationSpec:
    """Load and validate an evaluation spec from a JSON file."""
    spec_path = Path(path).expanduser()
    try:
        raw = spec_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EvaluationError(f"unable to read evaluation spec: {exc}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EvaluationError(f"evaluation spec is not valid JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise EvaluationError("evaluation spec must be a JSON object")
    try:
        return _spec_adapter.validate_python(payload)
    except ValueError as exc:
        raise EvaluationError(f"invalid evaluation spec: {exc}") from exc
