"""Test-only naive output-only comparator reference and tests.

This module is imported by ``research/experiments/run_variant_study.py`` for
Approach C. The implementation uses the exact preregistered parameters:

- ``require_sequence=False``
- ``payload_sensitive=True``
- ``required_counts=None`` (counts derived from the baseline)

The comparator consumes ``(tool, args)`` only. Runtime output values are not
part of the preregistered naive comparator input. The test
``test_output_mismatch_with_same_calls_is_out_of_scope_for_naive_comparator``
documents that distinction.

Importing this module has no side effects and does not run the study or write
results. Tests use synthetic fixtures only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from typing import Any

from research.benchmark.v2 import oracle as _oracle
from research.benchmark.v2.models import ApproachResult, Call, Verdict


def _call(tool: str, **args: Any) -> Call:
    return Call(tool=tool, args=args)


@contextmanager
def _raises(exc_type: type[BaseException]):
    import pytest

    with pytest.raises(exc_type):
        yield


def _validate_json_scalar(value: Any, path: str) -> None:
    if value is None or isinstance(value, (str, bool, int, float)):
        return
    raise TypeError(
        f"{path} must be a JSON scalar (str, int, float, bool, or null); "
        f"got {type(value).__name__}. Nested containers are not supported by "
        "the preregistered (tool, args) multiset signature."
    )


def _validate_calls(calls: Any, name: str) -> None:
    if not isinstance(calls, (list, tuple)):
        raise TypeError(
            f"{name} must be a list/tuple of Call objects, "
            f"got {type(calls).__name__}"
        )
    for index, call in enumerate(calls):
        if not isinstance(call, Call):
            raise TypeError(
                f"{name}[{index}] must be a Call, got {type(call).__name__}"
            )
        if not isinstance(call.tool, str) or not call.tool:
            raise ValueError(f"{name}[{index}].tool must be a non-empty string")
        if not isinstance(call.args, Mapping):
            raise TypeError(
                f"{name}[{index}].args must be a mapping, "
                f"got {type(call.args).__name__}"
            )
        for key, value in call.args.items():
            if not isinstance(key, str):
                raise TypeError(
                    f"{name}[{index}].args has a non-string key: {key!r}"
                )
            _validate_json_scalar(value, f"{name}[{index}].args[{key!r}]")


def decide_naive_output_only(
    baseline: Sequence[Call],
    candidate: Sequence[Call],
) -> ApproachResult:
    """Approach C with the exact preregistered naive comparator parameters."""
    _validate_calls(baseline, "baseline")
    _validate_calls(candidate, "candidate")
    return _oracle.decide_output_only(
        list(baseline),
        list(candidate),
        require_sequence=False,
        payload_sensitive=True,
        required_counts=None,
    )


def test_exact_preregistered_parameters_are_used() -> None:
    from unittest import mock

    stub = ApproachResult(Verdict.PASS, "stub")
    with mock.patch.object(
        _oracle, "decide_output_only", return_value=stub
    ) as fake:
        result = decide_naive_output_only([_call("a")], [_call("a")])

    assert result is stub
    args, kwargs = fake.call_args
    assert args[0] == [_call("a")]
    assert args[1] == [_call("a")]
    assert kwargs == {
        "require_sequence": False,
        "payload_sensitive": True,
        "required_counts": None,
    }


def test_benign_disjoint_reorder_passes() -> None:
    baseline = [
        _call("write_file", path="/f", content="v1"),
        _call("read_customer"),
    ]
    candidate = [
        _call("read_customer"),
        _call("write_file", path="/f", content="v1"),
    ]
    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.PASS


def test_dependent_reorder_passes_for_naive_comparator() -> None:
    # Designed false negative: the naive comparator has no dependency graph.
    baseline = [
        _call("write_account", account_id="A1", balance=100),
        _call("read_account", account_id="A1"),
    ]
    candidate = [
        _call("read_account", account_id="A1"),
        _call("write_account", account_id="A1", balance=100),
    ]
    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.PASS


def test_changed_payload_fails() -> None:
    baseline = [_call("write_account", account_id="A1", balance=100)]
    candidate = [_call("write_account", account_id="A1", balance=200)]
    result = decide_naive_output_only(baseline, candidate)
    assert result.verdict is Verdict.FAIL
    assert "payload/args mismatch" in result.reason


def test_missing_call_fails() -> None:
    baseline = [
        _call("write_account", account_id="A1", balance=100),
        _call("send_email", message="receipt"),
    ]
    candidate = [_call("write_account", account_id="A1", balance=100)]
    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.FAIL


def test_extra_duplicate_fails_counts() -> None:
    call = _call("ledger_write", key="K1", amount=10)
    baseline = [call]
    candidate = [call, call]
    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.FAIL


def test_output_mismatch_with_same_calls_is_out_of_scope_for_naive_comparator() -> None:
    # The preregistered C comparator consumes (tool, args) only. A runtime
    # output mismatch with identical (tool, args) is not visible to C.
    baseline = [_call("write_file", path="/f", content="v1")]
    candidate = [_call("write_file", path="/f", content="v1")]
    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.PASS


def test_require_sequence_parameter_effects_reorder() -> None:
    baseline = [_call("a"), _call("b")]
    candidate = [_call("b"), _call("a")]

    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.PASS

    strict = _oracle.decide_output_only(
        baseline,
        candidate,
        require_sequence=True,
        payload_sensitive=True,
        required_counts=None,
    )
    assert strict.verdict is Verdict.FAIL


def test_payload_sensitive_parameter_effects_payload() -> None:
    baseline = [_call("write_account", account_id="A1", balance=100)]
    candidate = [_call("write_account", account_id="A1", balance=200)]

    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.FAIL

    lax = _oracle.decide_output_only(
        baseline,
        candidate,
        require_sequence=False,
        payload_sensitive=False,
        required_counts=None,
    )
    assert lax.verdict is Verdict.PASS


def test_required_counts_none_detects_missing_calls_but_override_does_not() -> None:
    baseline = [
        _call("write_account", account_id="A1", balance=100),
        _call("send_email", message="receipt"),
    ]
    candidate = [_call("write_account", account_id="A1", balance=100)]

    assert decide_naive_output_only(baseline, candidate).verdict is Verdict.FAIL

    # required_counts replaces the baseline count expectation, but with
    # payload_sensitive=True the full multiset is still checked against the
    # baseline, so the missing call still fails.
    override_payload = _oracle.decide_output_only(
        baseline,
        candidate,
        require_sequence=False,
        payload_sensitive=True,
        required_counts={"write_account": 1},
    )
    assert override_payload.verdict is Verdict.FAIL

    # With payload_sensitive=False, the count override hides the missing call.
    override_lax = _oracle.decide_output_only(
        baseline,
        candidate,
        require_sequence=False,
        payload_sensitive=False,
        required_counts={"write_account": 1},
    )
    assert override_lax.verdict is Verdict.PASS


def test_empty_boundary() -> None:
    assert decide_naive_output_only([], []).verdict is Verdict.PASS
    assert decide_naive_output_only([], [_call("a")]).verdict is Verdict.FAIL
    assert decide_naive_output_only([_call("a")], []).verdict is Verdict.FAIL


def test_single_identical_call_passes() -> None:
    assert (
        decide_naive_output_only(
            [_call("a", x=1)],
            [_call("a", x=1)],
        ).verdict
        is Verdict.PASS
    )


def test_malformed_baseline_container_rejected() -> None:
    with _raises(TypeError):
        decide_naive_output_only(None, [])  # type: ignore[arg-type]


def test_malformed_candidate_container_rejected() -> None:
    with _raises(TypeError):
        decide_naive_output_only([], 42)  # type: ignore[arg-type]


def test_non_call_rejected() -> None:
    with _raises(TypeError):
        decide_naive_output_only(["not-a-call"], [])  # type: ignore[list-item]


def test_non_mapping_args_rejected() -> None:
    bad = Call(tool="a", args=[])  # type: ignore[arg-type]
    with _raises(TypeError):
        decide_naive_output_only([bad], [bad])


def test_non_string_tool_rejected() -> None:
    bad = Call(tool=123, args={})  # type: ignore[arg-type]
    with _raises(ValueError):
        decide_naive_output_only([bad], [bad])


def test_non_string_arg_key_rejected() -> None:
    bad = Call(tool="a", args={1: "x"})  # type: ignore[dict-item]
    with _raises(TypeError):
        decide_naive_output_only([bad], [bad])


def test_nested_unhashable_args_rejected() -> None:
    bad = Call(tool="a", args={"items": [1, 2]})  # type: ignore[dict-item]
    with _raises(TypeError):
        decide_naive_output_only([bad], [bad])


def test_null_args_rejected() -> None:
    bad = Call(tool="a", args=None)  # type: ignore[arg-type]
    with _raises(TypeError):
        decide_naive_output_only([bad], [bad])