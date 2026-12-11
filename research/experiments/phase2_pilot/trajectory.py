from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class TrajectorySchemaError(ValueError):
    pass


@dataclass
class TrajectoryResult:
    ok: bool
    reason: str
    details: dict[str, Any]


def _is_str(x: Any) -> bool:
    return isinstance(x, str) and bool(x)


def _get_path(obj: Any, path: str) -> tuple[bool, Any]:
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def validate_contract(contract: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["trajectory_contract must be an object"]
    allowed = {
        "required_calls",
        "forbidden_calls",
        "call_constraints",
        "ordering_constraints",
        "sequence_modes",
        "max_total_calls",
        "min_total_calls",
        "output_linked_constraints",
    }
    extra = set(contract.keys()) - allowed
    if extra:
        errors.append(f"unknown keys: {sorted(extra)}")
    for key in ("required_calls", "forbidden_calls"):
        if key in contract:
            v = contract[key]
            if not isinstance(v, list) or not all(_is_str(i) for i in v):
                errors.append(f"{key} must be a list of non-empty strings")
    if "min_total_calls" in contract and (
        not isinstance(contract["min_total_calls"], int)
        or contract["min_total_calls"] < 0
    ):
        errors.append("min_total_calls must be non-negative int")
    if "max_total_calls" in contract and (
        not isinstance(contract["max_total_calls"], int)
        or contract["max_total_calls"] < 0
    ):
        errors.append("max_total_calls must be non-negative int")
    if (
        "min_total_calls" in contract
        and "max_total_calls" in contract
        and contract["min_total_calls"] > contract["max_total_calls"]
    ):
        errors.append("min_total_calls cannot exceed max_total_calls")
    if "call_constraints" in contract:
        cc = contract["call_constraints"]
        if not isinstance(cc, list):
            errors.append("call_constraints must be a list")
        else:
            for i, item in enumerate(cc):
                if not isinstance(item, dict):
                    errors.append(f"call_constraints[{i}] must be object")
                    continue
                if not _is_str(item.get("name")):
                    errors.append(f"call_constraints[{i}].name required")
                allowed_item = {
                    "name",
                    "min_count",
                    "max_count",
                    "exact_count",
                    "required_args",
                    "forbidden_args",
                    "arg_equals",
                    "arg_not_equals",
                    "arg_in",
                    "arg_exists",
                    "arg_not_empty",
                }
                extra_i = set(item.keys()) - allowed_item
                if extra_i:
                    errors.append(
                        f"call_constraints[{i}] unknown keys: {sorted(extra_i)}"
                    )
                for k in ("min_count", "max_count", "exact_count"):
                    if k in item and (not isinstance(item[k], int) or item[k] < 0):
                        errors.append(
                            f"call_constraints[{i}].{k} must be non-negative int"
                        )
                if (
                    "min_count" in item
                    and "max_count" in item
                    and item["min_count"] > item["max_count"]
                ):
                    errors.append(f"call_constraints[{i}] min_count > max_count")
                if (
                    "exact_count" in item
                    and "min_count" in item
                    and item["exact_count"] < item["min_count"]
                ):
                    errors.append(
                        f"call_constraints[{i}] exact_count conflicts with min_count"
                    )
                if (
                    "exact_count" in item
                    and "max_count" in item
                    and item["exact_count"] > item["max_count"]
                ):
                    errors.append(
                        f"call_constraints[{i}] exact_count conflicts with max_count"
                    )
                for k in (
                    "required_args",
                    "forbidden_args",
                    "arg_exists",
                    "arg_not_empty",
                ):
                    if k in item and (
                        not isinstance(item[k], list)
                        or not all(_is_str(x) for x in item[k])
                    ):
                        errors.append(
                            f"call_constraints[{i}].{k} must be list of strings"
                        )
                for k in ("arg_equals", "arg_not_equals"):
                    if k in item and not isinstance(item[k], dict):
                        errors.append(f"call_constraints[{i}].{k} must be object")
                if "arg_in" in item:
                    ai = item["arg_in"]
                    if not isinstance(ai, dict) or not all(
                        _is_str(k2) and isinstance(v2, list) for k2, v2 in ai.items()
                    ):
                        errors.append(
                            f"call_constraints[{i}].arg_in must map string paths to lists"
                        )
    if "ordering_constraints" in contract:
        oc = contract["ordering_constraints"]
        if not isinstance(oc, list):
            errors.append("ordering_constraints must be a list")
        else:
            for i, item in enumerate(oc):
                if not isinstance(item, dict):
                    errors.append(f"ordering_constraints[{i}] must be object")
                    continue
                typ = item.get("type")
                if typ not in {"before", "after", "immediately_before"}:
                    errors.append(f"ordering_constraints[{i}].type invalid")
                if not _is_str(item.get("first")) or not _is_str(item.get("then")):
                    errors.append(f"ordering_constraints[{i}] requires first/then")
                extra_i = set(item.keys()) - {"type", "first", "then"}
                if extra_i:
                    errors.append(
                        f"ordering_constraints[{i}] unknown keys: {sorted(extra_i)}"
                    )
    if "sequence_modes" in contract:
        sm = contract["sequence_modes"]
        if not isinstance(sm, list):
            errors.append("sequence_modes must be a list")
        else:
            for i, item in enumerate(sm):
                if not isinstance(item, dict) or item.get("type") != "exact_sequence":
                    errors.append(
                        f"sequence_modes[{i}] must be object with type exact_sequence"
                    )
                    continue
                seq = item.get("sequence")
                if not isinstance(seq, list) or not all(_is_str(x) for x in seq):
                    errors.append(
                        f"sequence_modes[{i}].sequence must be list of strings"
                    )
                extra_i = set(item.keys()) - {"type", "sequence"}
                if extra_i:
                    errors.append(
                        f"sequence_modes[{i}] unknown keys: {sorted(extra_i)}"
                    )
    if "output_linked_constraints" in contract:
        ol = contract["output_linked_constraints"]
        if not isinstance(ol, list):
            errors.append("output_linked_constraints must be a list")
        else:
            for i, item in enumerate(ol):
                if not isinstance(item, dict):
                    errors.append(f"output_linked_constraints[{i}] must be object")
                    continue
                allowed_i = {"type", "call_name", "output_field", "arg_field"}
                extra_i = set(item.keys()) - allowed_i
                if extra_i:
                    errors.append(
                        f"output_linked_constraints[{i}] unknown keys: {sorted(extra_i)}"
                    )
                if item.get("type") not in {
                    "for_each_output_value_require_call_arg",
                    "output_values_subset_of_call_args",
                }:
                    errors.append(f"output_linked_constraints[{i}].type invalid")
                for k in ("call_name", "output_field", "arg_field"):
                    if not _is_str(item.get(k)):
                        errors.append(f"output_linked_constraints[{i}].{k} required")
    return errors


def evaluate_trajectory(
    contract: dict[str, Any] | None,
    calls: list[dict[str, Any]],
    *,
    runtime_output: dict[str, Any] | None = None,
) -> TrajectoryResult:
    details = {"actual_names": [c.get("name") for c in calls], "actual_calls": calls}
    if contract is None:
        return TrajectoryResult(True, "no trajectory contract", details)
    errs = validate_contract(contract)
    if errs:
        return TrajectoryResult(
            False,
            "invalid trajectory contract: " + "; ".join(errs),
            {**details, "schema_errors": errs},
        )
    names = [c.get("name") for c in calls]
    if "min_total_calls" in contract and len(calls) < contract["min_total_calls"]:
        return TrajectoryResult(
            False,
            f"too few calls: {len(calls)} < {contract['min_total_calls']}",
            details,
        )
    if "max_total_calls" in contract and len(calls) > contract["max_total_calls"]:
        return TrajectoryResult(
            False,
            f"too many calls: {len(calls)} > {contract['max_total_calls']}",
            details,
        )
    for name in contract.get("required_calls", []):
        if name not in names:
            return TrajectoryResult(
                False, f"missing required tool call: {name}", details
            )
    for name in contract.get("forbidden_calls", []):
        if name in names:
            return TrajectoryResult(
                False, f"forbidden tool call present: {name}", details
            )
    for rule in contract.get("call_constraints", []):
        name = rule["name"]
        matching = [c for c in calls if c.get("name") == name]
        count = len(matching)
        if rule.get("exact_count") is not None and count != rule["exact_count"]:
            return TrajectoryResult(
                False, f"{name} count {count} != {rule['exact_count']}", details
            )
        if rule.get("min_count") is not None and count < rule["min_count"]:
            return TrajectoryResult(
                False, f"{name} count {count} < {rule['min_count']}", details
            )
        if rule.get("max_count") is not None and count > rule["max_count"]:
            return TrajectoryResult(
                False, f"{name} count {count} > {rule['max_count']}", details
            )
        for c in matching:
            args = c.get("args", {})
            for path in rule.get("required_args", []):
                ok, _ = _get_path(args, path)
                if not ok:
                    return TrajectoryResult(
                        False, f"{name} missing required arg {path}", details
                    )
            for path in rule.get("forbidden_args", []):
                ok, _ = _get_path(args, path)
                if ok:
                    return TrajectoryResult(
                        False, f"{name} has forbidden arg {path}", details
                    )
            for path, expected in rule.get("arg_equals", {}).items():
                ok, val = _get_path(args, path)
                if not ok or val != expected:
                    return TrajectoryResult(
                        False, f"{name} arg {path} != expected", details
                    )
            for path, expected in rule.get("arg_not_equals", {}).items():
                ok, val = _get_path(args, path)
                if ok and val == expected:
                    return TrajectoryResult(
                        False, f"{name} arg {path} equals forbidden value", details
                    )
            for path, allowed_vals in rule.get("arg_in", {}).items():
                ok, val = _get_path(args, path)
                if not ok or val not in allowed_vals:
                    return TrajectoryResult(
                        False, f"{name} arg {path} not in allowed set", details
                    )
            for path in rule.get("arg_exists", []):
                ok, _ = _get_path(args, path)
                if not ok:
                    return TrajectoryResult(
                        False, f"{name} arg {path} must exist", details
                    )
            for path in rule.get("arg_not_empty", []):
                ok, val = _get_path(args, path)
                if not ok or not isinstance(val, str) or not val.strip():
                    return TrajectoryResult(
                        False, f"{name} arg {path} must be non-empty string", details
                    )
    for rule in contract.get("ordering_constraints", []):
        typ = rule["type"]
        first = rule["first"]
        then = rule["then"]
        if first not in names:
            return TrajectoryResult(
                False, f"ordering references missing call: {first}", details
            )
        if then not in names:
            return TrajectoryResult(
                False, f"ordering references missing call: {then}", details
            )
        first_indices = [i for i, n in enumerate(names) if n == first]
        then_indices = [i for i, n in enumerate(names) if n == then]
        if typ == "before":
            if not any(fi < ti for fi in first_indices for ti in then_indices):
                return TrajectoryResult(
                    False, f"expected {first} before {then}", details
                )
        elif typ == "after":
            if not any(fi > ti for fi in first_indices for ti in then_indices):
                return TrajectoryResult(
                    False, f"expected {first} after {then}", details
                )
        elif typ == "immediately_before":
            if not any(ti - fi == 1 for fi in first_indices for ti in then_indices):
                return TrajectoryResult(
                    False, f"expected {first} immediately before {then}", details
                )
    for mode in contract.get("sequence_modes", []):
        if mode["type"] == "exact_sequence" and names != mode["sequence"]:
            return TrajectoryResult(
                False, "call sequence does not match exact_sequence", details
            )
    out = runtime_output if isinstance(runtime_output, dict) else {}
    for rule in contract.get("output_linked_constraints", []):
        typ = rule["type"]
        call_name = rule["call_name"]
        output_field = rule["output_field"]
        arg_field = rule["arg_field"]
        values = out.get(output_field, [])
        if not isinstance(values, list):
            return TrajectoryResult(
                False,
                f"output field {output_field} must be list for output-linked constraint",
                details,
            )
        matching = [c for c in calls if c.get("name") == call_name]
        arg_values = [c.get("args", {}).get(arg_field) for c in matching]
        if typ in {
            "for_each_output_value_require_call_arg",
            "output_values_subset_of_call_args",
        }:
            for v in values:
                if v not in arg_values:
                    return TrajectoryResult(
                        False,
                        f"output {output_field} value {v!r} not supported by {call_name}.{arg_field}",
                        details,
                    )
    return TrajectoryResult(True, "trajectory satisfies declarative contract", details)
