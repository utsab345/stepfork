from __future__ import annotations

from typing import Any

from research.experiments.phase2_pilot.harness import spec_output_pass


def _task(contract: dict[str, Any]) -> dict[str, Any]:
    return {"specification": {"output_contract": contract}}


def test_field_equals_pass() -> None:
    t = _task({"required_keys": ["a"], "field_equals": {"a": 1}})
    ok, _, _ = spec_output_pass(t, {"output": {"a": 1}})
    assert ok


def test_field_equals_fail() -> None:
    t = _task({"required_keys": ["a"], "field_equals": {"a": 1}})
    ok, reason, _ = spec_output_pass(t, {"output": {"a": 2}})
    assert not ok and "mismatch" in reason


def test_field_types_number_rejects_bool() -> None:
    t = _task({"required_keys": ["n"], "field_types": {"n": "number"}})
    ok, _, _ = spec_output_pass(t, {"output": {"n": True}})
    assert not ok


def test_status_must_be() -> None:
    t = _task({"required_keys": ["status"], "status_must_be": "ok"})
    ok, _, _ = spec_output_pass(t, {"output": {"status": "ok"}})
    assert ok


def test_missing_fields_max() -> None:
    t = _task({"required_keys": ["missing_fields"], "missing_fields_max": 0})
    ok, _, _ = spec_output_pass(t, {"output": {"missing_fields": []}})
    assert ok
    ok, _, _ = spec_output_pass(t, {"output": {"missing_fields": ["x"]}})
    assert not ok
