"""Composable deterministic evaluators over an :class:`Observation`."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol, cast

from stepfork.evaluation.models import (
    CheckResult,
    CheckStatus,
    CustomEvaluatorRef,
    ErrorExpectation,
    EvaluationReport,
    EvaluationSpec,
    ObservationSummary,
    OutputExpectation,
    RetrievalExpectation,
    ToolOutputExpectation,
    TrajectoryExpectation,
)
from stepfork.evaluation.observation import Observation, ObservedCall
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.jsonable import to_json_value
from stepfork.trace.manifest import RunStatus
from stepfork.trace.models import EventStatus, JsonValue
from stepfork.trace.redaction import redact_json

PREVIEW_LIMIT = 160
_PATH_TOKEN = re.compile(r"[^.\[\]]+|\[\d+\]")
_MISSING = object()

CustomCheck = Callable[[Observation], "CheckResult | bool"]


class Evaluator(Protocol):
    """One composable evaluator that returns zero or more checks."""

    @property
    def name(self) -> str: ...

    def evaluate(self, observation: Observation) -> list[CheckResult]: ...


def _check(
    name: str,
    kind: str,
    passed: bool,
    message: str = "",
    *,
    status: CheckStatus | None = None,
    weight: float = 1.0,
    details: dict[str, JsonValue] | None = None,
) -> CheckResult:
    return CheckResult(
        name=name,
        kind=kind,
        status=status
        if status is not None
        else (CheckStatus.PASSED if passed else CheckStatus.FAILED),
        message=message,
        weight=weight,
        details=details or {},
    )


def _error_check(name: str, kind: str, exc: BaseException) -> CheckResult:
    return _check(
        name,
        kind,
        False,
        status=CheckStatus.ERROR,
        message=f"{type(exc).__name__}: {exc}",
    )


def _safe(value: JsonValue | None) -> JsonValue | None:
    if value is None:
        return None
    return redact_json(value).value


def _preview(value: object) -> str:
    if value is _MISSING:
        return "(missing)"
    sanitized = redact_json(cast(JsonValue, value)).value
    try:
        text = json.dumps(sanitized, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return "<unserializable>"
    if len(text) > PREVIEW_LIMIT:
        return f"{text[: PREVIEW_LIMIT - 1]}…"
    return text


def _is_json_value(value: object) -> bool:
    if value is None or isinstance(value, str | bool | int | float):
        return True
    if isinstance(value, list):
        return all(_is_json_value(item) for item in value)
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _is_json_value(item) for key, item in value.items()
        )
    return False


def _type_name(value: object) -> str:
    if value is _MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _type_matches(expected: str, value: object) -> bool:
    if expected == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    return _type_name(value) == expected


def _equal(expected: JsonValue, actual: object) -> bool:
    if not _is_json_value(actual):
        return False
    try:
        return canonical_json_bytes(expected) == canonical_json_bytes(
            cast(JsonValue, actual)
        )
    except (TypeError, ValueError):
        return False


def _subset(expected: JsonValue, actual: object) -> bool:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(
            key in actual and _subset(value, actual[key])
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return False
        return all(
            any(_subset(item, candidate) for candidate in actual) for item in expected
        )
    return _equal(expected, actual)


def _tokens(path: str) -> list[str | int]:
    parts = _PATH_TOKEN.findall(path)
    if not parts:
        raise ValueError(f"invalid JSON path {path!r}")
    rebuilt = ""
    for index, part in enumerate(parts):
        if part.startswith("["):
            rebuilt += part
        else:
            rebuilt += part if index == 0 else f".{part}"
    if rebuilt != path:
        raise ValueError(f"invalid JSON path {path!r}")
    return [int(part[1:-1]) if part.startswith("[") else part for part in parts]


def _resolve_path(value: JsonValue | None, path: str) -> object:
    current: object = value
    for token in _tokens(path):
        if isinstance(token, int):
            if not isinstance(current, list) or token >= len(current) or token < 0:
                return _MISSING
            current = current[token]
        else:
            if not isinstance(current, dict) or token not in current:
                return _MISSING
            current = current[token]
    return current


class OutputEvaluator:
    """Check the final run output."""

    def __init__(self, expectation: OutputExpectation) -> None:
        self.expectation = expectation

    @property
    def name(self) -> str:
        return "output"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        expectation = self.expectation
        output = observation.output
        checks: list[CheckResult] = []

        if expectation.equals is not None:
            expected = expectation.equals
            checks.append(
                _check(
                    "output.equals",
                    "output",
                    _equal(expected, output),
                    f"expected output {_preview(expected)}; got {_preview(output)}",
                    details={"expected": expected, "actual": _safe(output)},
                )
            )
        if expectation.subset is not None:
            expected = expectation.subset
            checks.append(
                _check(
                    "output.subset",
                    "output",
                    _subset(expected, output),
                    f"expected output to contain {_preview(expected)}; "
                    f"got {_preview(output)}",
                    details={"expected": expected, "actual": _safe(output)},
                )
            )
        if expectation.expected_type is not None:
            passed = _type_matches(expectation.expected_type, output)
            checks.append(
                _check(
                    "output.type",
                    "output",
                    passed,
                    f"expected type {expectation.expected_type!r}; "
                    f"got {_type_name(output)!r}",
                    details={"expected": expectation.expected_type},
                )
            )
        if expectation.text_contains:
            actual_text = output if isinstance(output, str) else None
            missing = [
                text
                for text in expectation.text_contains
                if actual_text is None or text not in actual_text
            ]
            checks.append(
                _check(
                    "output.text",
                    "output",
                    not missing,
                    (
                        "output does not contain expected text"
                        if actual_text is None
                        else f"missing text: {missing!r}"
                    ),
                    details={"missing": missing},
                )
            )
        if expectation.required_paths:
            missing_paths = [
                path
                for path in expectation.required_paths
                if _resolve_path(output, path) is _MISSING
            ]
            checks.append(
                _check(
                    "output.required_paths",
                    "output",
                    not missing_paths,
                    f"missing required path(s): {missing_paths!r}",
                    details={"missing": missing_paths},
                )
            )
        if expectation.forbidden_paths:
            present_paths = [
                path
                for path in expectation.forbidden_paths
                if _resolve_path(output, path) is not _MISSING
            ]
            checks.append(
                _check(
                    "output.forbidden_paths",
                    "output",
                    not present_paths,
                    f"forbidden path(s) present: {present_paths!r}",
                    details={"present": present_paths},
                )
            )
        return checks


class TrajectoryEvaluator:
    """Check ordered tool calls, arguments, and dependency length."""

    def __init__(self, expectation: TrajectoryExpectation) -> None:
        self.expectation = expectation

    @property
    def name(self) -> str:
        return "trajectory"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        expectation = self.expectation
        tools = [call for call in observation.calls if call.kind == "tool"]
        names = [call.label for call in tools]
        checks: list[CheckResult] = []

        for name in expectation.called:
            checks.append(
                _check(
                    f"trajectory.called.{name}",
                    "trajectory",
                    name in names,
                    f"expected tool {name!r} to be called; actual: {names!r}",
                    details={"tool": name, "actual": names},
                )
            )
        for name in expectation.not_called:
            checks.append(
                _check(
                    f"trajectory.not_called.{name}",
                    "trajectory",
                    name not in names,
                    f"expected tool {name!r} not to be called; actual: {names!r}",
                    details={"tool": name, "actual": names},
                )
            )
        for name, count in expectation.counts.items():
            actual = names.count(name)
            checks.append(
                _check(
                    f"trajectory.count.{name}",
                    "trajectory",
                    actual == count,
                    f"tool {name!r}: expected {count} call(s), got {actual}",
                    details={"tool": name, "expected": count, "actual": actual},
                )
            )
        checks.extend(self._argument_checks(tools))
        checks.extend(self._output_checks(tools))
        for before, after in expectation.order:
            passed = any(
                first == before and after in names[index + 1 :]
                for index, first in enumerate(names)
            )
            checks.append(
                _check(
                    f"trajectory.order.{before}->{after}",
                    "trajectory",
                    passed,
                    f"expected {before!r} before {after!r}; actual: {names!r}",
                    details={"before": before, "after": after},
                )
            )
        if expectation.sequence is not None:
            checks.append(self._sequence_check(names))
        if expectation.max_steps is not None:
            actual = len(observation.calls)
            checks.append(
                _check(
                    "trajectory.max_steps",
                    "trajectory",
                    actual <= expectation.max_steps,
                    f"expected at most {expectation.max_steps} dependency "
                    f"step(s), got {actual}",
                    details={"maximum": expectation.max_steps, "actual": actual},
                )
            )
        return checks

    def _argument_checks(self, tools: Sequence[ObservedCall]) -> list[CheckResult]:
        checks: list[CheckResult] = []
        for item in self.expectation.arguments:
            expected = redact_json(to_json_value(item.value)).value
            calls = [call for call in tools if call.label == item.name]
            suffix = f".{item.occurrence}" if item.occurrence is not None else ""
            name = f"trajectory.arguments.{item.name}{suffix}"
            if item.occurrence is not None and len(calls) < item.occurrence:
                checks.append(
                    _check(
                        name,
                        "trajectory",
                        False,
                        f"tool {item.name!r}: occurrence {item.occurrence} was "
                        f"not called; got {len(calls)} call(s)",
                        details={"expected": expected, "actual": []},
                    )
                )
                continue
            selected = (
                [calls[item.occurrence - 1]] if item.occurrence is not None else calls
            )
            actual = [call.input for call in selected]
            passed = any(_equal(expected, value) for value in actual)
            checks.append(
                _check(
                    name,
                    "trajectory",
                    passed,
                    f"tool {item.name!r}: expected arguments {_preview(expected)}; "
                    f"actual: {_preview(actual)}",
                    details={
                        "expected": expected,
                        "actual": [_safe(value) for value in actual],
                    },
                )
            )
        return checks

    def _output_checks(self, tools: Sequence[ObservedCall]) -> list[CheckResult]:
        checks: list[CheckResult] = []
        for item in self.expectation.outputs:
            checks.append(self._output_check(tools, item))
        return checks

    def _output_check(
        self,
        tools: Sequence[ObservedCall],
        item: ToolOutputExpectation,
    ) -> CheckResult:
        expected = redact_json(to_json_value(item.value)).value
        calls = [call for call in tools if call.label == item.name]
        suffix = f".{item.occurrence}" if item.occurrence is not None else ""
        name = f"trajectory.output.{item.name}{suffix}"
        if item.occurrence is not None and len(calls) < item.occurrence:
            return _check(
                name,
                "trajectory",
                False,
                f"tool {item.name!r}: occurrence {item.occurrence} was "
                f"not called; got {len(calls)} call(s)",
                details={"expected": expected, "actual": []},
            )
        selected = (
            [calls[item.occurrence - 1]] if item.occurrence is not None else calls
        )
        actual = [call.output for call in selected]
        passed = any(_equal(expected, value) for value in actual)
        return _check(
            name,
            "trajectory",
            passed,
            f"tool {item.name!r}: expected output {_preview(expected)}; "
            f"actual: {_preview(actual)}",
            details={
                "expected": expected,
                "actual": [_safe(value) for value in actual],
            },
        )

    def _sequence_check(self, names: list[str]) -> CheckResult:
        expected = list(self.expectation.sequence or [])
        if self.expectation.strict_sequence:
            passed = names == expected
            message = f"expected exact tool sequence {expected!r}; actual: {names!r}"
        else:
            cursor = 0
            for name in names:
                if cursor < len(expected) and name == expected[cursor]:
                    cursor += 1
            passed = cursor == len(expected)
            message = (
                f"expected ordered tool subsequence {expected!r}; actual: {names!r}"
            )
        return _check(
            "trajectory.sequence",
            "trajectory",
            passed,
            message,
            details={"expected": expected, "actual": names},
        )


class ErrorEvaluator:
    """Check failure status, type, and message."""

    def __init__(self, expectation: ErrorExpectation) -> None:
        self.expectation = expectation

    @property
    def name(self) -> str:
        return "errors"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        expectation = self.expectation
        failed = (
            observation.status is RunStatus.FAILED
            or observation.failure is not None
            or observation.execution_error is not None
        )
        checks: list[CheckResult] = []
        if expectation.should_fail is not None:
            checks.append(
                _check(
                    "errors.should_fail",
                    "errors",
                    failed is expectation.should_fail,
                    f"expected should_fail={expectation.should_fail}; actual={failed}",
                    details={"expected": expectation.should_fail, "actual": failed},
                )
            )
        if expectation.error_type is not None:
            actual_type = (
                observation.failure.type
                if observation.failure is not None
                else observation.execution_error_type
            )
            checks.append(
                _check(
                    "errors.type",
                    "errors",
                    actual_type == expectation.error_type,
                    f"expected error type {expectation.error_type!r}; "
                    f"got {actual_type!r}",
                    details={"expected": expectation.error_type},
                )
            )
        if expectation.message_contains:
            message = (
                observation.failure.message
                if observation.failure is not None
                else observation.execution_error
            ) or ""
            missing = [
                text for text in expectation.message_contains if text not in message
            ]
            checks.append(
                _check(
                    "errors.message",
                    "errors",
                    not missing,
                    f"failure message is missing expected text: {missing!r}",
                    details={"missing": missing, "message": _safe(message)},
                )
            )
        return checks


class RetrievalEvaluator:
    """Check captured retrieval evidence."""

    def __init__(self, expectation: RetrievalExpectation) -> None:
        self.expectation = expectation

    @property
    def name(self) -> str:
        return "retrieval"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        expectation = self.expectation
        records = observation.retrieval
        checks: list[CheckResult] = []
        if expectation.required_evidence:
            passed = bool(records) and observation.evidence_error is None
            message = (
                observation.evidence_error
                if observation.evidence_error is not None
                else f"expected retrieval evidence; found {len(records)} record(s)"
            )
            checks.append(
                _check(
                    "retrieval.present",
                    "retrieval",
                    passed,
                    message,
                    details={"records": len(records)},
                )
            )
        if expectation.min_records > 0:
            checks.append(
                _check(
                    "retrieval.min_records",
                    "retrieval",
                    len(records) >= expectation.min_records,
                    f"expected at least {expectation.min_records} retrieval "
                    f"record(s), got {len(records)}",
                    details={
                        "expected": expectation.min_records,
                        "actual": len(records),
                    },
                )
            )
        total_items = sum(record.item_count for record in records)
        if expectation.min_items > 0:
            checks.append(
                _check(
                    "retrieval.min_items",
                    "retrieval",
                    total_items >= expectation.min_items,
                    f"expected at least {expectation.min_items} retrieval item(s), "
                    f"got {total_items}",
                    details={"expected": expectation.min_items, "actual": total_items},
                )
            )
        item_digests = {digest for record in records for digest in record.item_digests}
        if expectation.required_item_digests:
            missing = [
                digest
                for digest in expectation.required_item_digests
                if digest not in item_digests
            ]
            checks.append(
                _check(
                    "retrieval.required_items",
                    "retrieval",
                    not missing,
                    f"missing required retrieval item digest(s): {missing!r}",
                    details={"missing": missing},
                )
            )
        document_ids = {
            document_id for record in records for document_id in record.document_ids
        }
        if expectation.required_document_ids:
            missing = [
                document_id
                for document_id in expectation.required_document_ids
                if document_id not in document_ids
            ]
            checks.append(
                _check(
                    "retrieval.required_documents",
                    "retrieval",
                    not missing,
                    f"missing required document ID(s): {missing!r}",
                    details={"missing": missing},
                )
            )
        if expectation.query_digest is not None:
            passed = any(
                record.query_digest == expectation.query_digest for record in records
            )
            checks.append(
                _check(
                    "retrieval.query_digest",
                    "retrieval",
                    passed,
                    f"no retrieval record matched query digest "
                    f"{expectation.query_digest!r}",
                    details={"expected": expectation.query_digest},
                )
            )
        if expectation.results_digest is not None:
            passed = any(
                record.results_digest == expectation.results_digest
                for record in records
            )
            checks.append(
                _check(
                    "retrieval.results_digest",
                    "retrieval",
                    passed,
                    f"no retrieval record matched results digest "
                    f"{expectation.results_digest!r}",
                    details={"expected": expectation.results_digest},
                )
            )
        if expectation.require_same_record:
            # Keep the run-wide diagnostics above. In particular, min_records
            # still counts lookups, even when one lookup must match all fields.
            required_ids = set(expectation.required_document_ids)
            required_items = set(expectation.required_item_digests)
            matched = any(
                (
                    expectation.query_digest is None
                    or record.query_digest == expectation.query_digest
                )
                and (
                    expectation.results_digest is None
                    or record.results_digest == expectation.results_digest
                )
                and record.item_count >= expectation.min_items
                and required_ids.issubset(record.document_ids)
                and required_items.issubset(record.item_digests)
                for record in records
            )
            checks.append(
                _check(
                    "retrieval.same_record",
                    "retrieval",
                    matched,
                    "One retrieval record matched all requested fields."
                    if matched
                    else "No single retrieval record matched all requested fields.",
                    details={"records": len(records)},
                )
            )
        return checks


class CustomEvaluator:
    """Adapter for a caller-supplied deterministic check."""

    def __init__(
        self,
        name: str,
        check: CustomCheck,
        *,
        weight: float = 1.0,
    ) -> None:
        self._name = name
        self.check = check
        self.weight = weight

    @property
    def name(self) -> str:
        return self._name

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        try:
            result = self.check(observation)
        except Exception as exc:
            return [_error_check(self._name, "custom", exc)]
        if isinstance(result, CheckResult):
            return [result]
        return [
            _check(
                self._name,
                "custom",
                bool(result),
                "" if result else "custom evaluator returned false",
                weight=self.weight,
            )
        ]


class MissingCustomEvaluator:
    """Report an unresolved custom evaluator instead of silently skipping it."""

    def __init__(self, name: str) -> None:
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        return [
            _check(
                self._name,
                "custom",
                False,
                status=CheckStatus.ERROR,
                message=(
                    "custom evaluator is not registered; pass a matching "
                    "callable to the evaluation API"
                ),
            )
        ]


class DivergenceEvaluator:
    """Fail when replay diverged instead of faithfully reproducing the run."""

    @property
    def name(self) -> str:
        return "replay.complete"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        if observation.divergence is None:
            return []
        return [
            _check(
                "replay.complete",
                "replay",
                False,
                status=CheckStatus.ERROR,
                message=f"replay diverged: {observation.divergence}",
            )
        ]


class ReplayExecutionEvaluator:
    """Fail live or hybrid replay when current execution outcomes include errors."""

    @property
    def name(self) -> str:
        return "replay.execution"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        if observation.replay_mode not in {"live", "hybrid"}:
            return []
        failed_calls = [
            call for call in observation.calls if call.status is EventStatus.ERROR
        ]
        passed = observation.execution_error is None and not failed_calls
        if passed:
            return []
        details: dict[str, JsonValue] = {
            "failed_calls": [
                {"name": call.label, "error_type": call.error_type or "unknown"}
                for call in failed_calls
            ]
        }
        if observation.execution_error is not None:
            details["execution_error"] = redact_json(observation.execution_error).value
        return [
            _check(
                "replay.execution",
                "replay",
                passed,
                "live replay execution completed without dependency errors"
                if passed
                else "live replay execution reported an error",
                details=details,
            )
        ]


class ObservationIntegrityEvaluator:
    """Surface evidence read failures for required retrieval checks."""

    @property
    def name(self) -> str:
        return "observation.evidence"

    def evaluate(self, observation: Observation) -> list[CheckResult]:
        if observation.evidence_error is None:
            return []
        return [
            _check(
                "observation.evidence",
                "observation",
                False,
                status=CheckStatus.ERROR,
                message=observation.evidence_error,
            )
        ]


def build_evaluators(
    spec: EvaluationSpec,
    custom: Mapping[str, CustomCheck] | None = None,
) -> list[Evaluator]:
    """Build the evaluator list for a spec. No code is loaded from the spec."""
    evaluators: list[Evaluator] = []
    if spec.output is not None:
        evaluators.append(OutputEvaluator(spec.output))
    if spec.trajectory is not None:
        evaluators.append(TrajectoryEvaluator(spec.trajectory))
    if spec.errors is not None:
        evaluators.append(ErrorEvaluator(spec.errors))
    if spec.retrieval is not None:
        evaluators.append(RetrievalEvaluator(spec.retrieval))
    for ref in spec.custom:
        evaluators.append(_custom_evaluator(ref, custom))
    return evaluators


def _custom_evaluator(
    ref: CustomEvaluatorRef,
    custom: Mapping[str, CustomCheck] | None,
) -> Evaluator:
    if custom is None or ref.name not in custom:
        return MissingCustomEvaluator(ref.name)
    return CustomEvaluator(ref.name, custom[ref.name], weight=ref.weight)


class EvaluationSuite:
    """Run evaluators and aggregate their checks into a report."""

    def __init__(
        self,
        name: str,
        evaluators: Sequence[Evaluator],
        *,
        require_evidence_integrity: bool = False,
    ) -> None:
        self.name = name
        self.evaluators = list(evaluators)
        self.require_evidence_integrity = require_evidence_integrity

    def evaluate(self, observation: Observation) -> EvaluationReport:
        checks: list[CheckResult] = []
        for evaluator in self.evaluators:
            try:
                checks.extend(evaluator.evaluate(observation))
            except Exception as exc:
                checks.append(_error_check(evaluator.name, "evaluator", exc))
        checks.extend(DivergenceEvaluator().evaluate(observation))
        checks.extend(ReplayExecutionEvaluator().evaluate(observation))
        if self.require_evidence_integrity:
            checks.extend(ObservationIntegrityEvaluator().evaluate(observation))
        return build_report(self.name, checks, observation)


def build_report(
    name: str,
    checks: Sequence[CheckResult],
    observation: Observation,
) -> EvaluationReport:
    passed_count = sum(check.status is CheckStatus.PASSED for check in checks)
    failed_count = sum(check.status is CheckStatus.FAILED for check in checks)
    error_count = sum(check.status is CheckStatus.ERROR for check in checks)
    skipped_count = sum(check.status is CheckStatus.SKIPPED for check in checks)
    not_evaluated_count = sum(
        check.status is CheckStatus.NOT_EVALUATED for check in checks
    )
    # NOT_EVALUATED is excluded from the weighted score (like SKIPPED) but,
    # unlike SKIPPED, it makes the aggregate non-passing: a required check
    # that could not be performed yields an inconclusive evaluation, never
    # PASSED. It stays distinct from PASSED in per-check reporting and in
    # ``not_evaluated_count``.
    scored = [
        check.weight
        for check in checks
        if check.status is not CheckStatus.SKIPPED
        and check.status is not CheckStatus.NOT_EVALUATED
    ]
    passed_weight = sum(
        check.weight for check in checks if check.status is CheckStatus.PASSED
    )
    score = 1.0 if not scored else round(passed_weight / sum(scored), 6)
    return EvaluationReport(
        name=name,
        passed=failed_count == 0 and error_count == 0 and not_evaluated_count == 0,
        score=score,
        total=len(checks),
        passed_count=passed_count,
        failed_count=failed_count,
        error_count=error_count,
        skipped_count=skipped_count,
        not_evaluated_count=not_evaluated_count,
        checks=list(checks),
        observation=summarize(observation),
    )


def summarize(observation: Observation) -> ObservationSummary:
    """Build a small, redacted observation summary for a report."""
    failure = observation.failure
    sanitized_failure = None
    if failure is not None:
        sanitized_failure = failure.model_copy(
            update={"message": str(redact_json(failure.message).value)}
        )
    source_failure = observation.trace.failure
    sanitized_source_failure = None
    if source_failure is not None:
        sanitized_source_failure = source_failure.model_copy(
            update={"message": str(redact_json(source_failure.message).value)}
        )
    return ObservationSummary(
        run_id=observation.trace.run_id,
        agent_name=observation.trace.agent_name,
        status=observation.status,
        output=_safe(observation.output),
        failure=sanitized_failure,
        call_count=len(observation.calls),
        tool_call_count=sum(call.kind == "tool" for call in observation.calls),
        llm_call_count=sum(call.kind == "llm" for call in observation.calls),
        retrieval_record_count=len(observation.retrieval),
        retrieval_item_count=sum(record.item_count for record in observation.retrieval),
        execution_error=observation.execution_error,
        divergence=observation.divergence,
        evidence_error=observation.evidence_error,
        replay_mode=observation.replay_mode,
        source_status=observation.trace.status,
        source_failure=sanitized_source_failure,
    )
