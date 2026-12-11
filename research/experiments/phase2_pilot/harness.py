from __future__ import annotations

import hashlib
import importlib
import json
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from research.experiments.phase2_pilot.trajectory import evaluate_trajectory
from stepfork.evaluation.observation import Observation, ObservedCall
from stepfork.trace import (
    EventStatus,
    RunEnd,
    RunStart,
    RunStatus,
    ToolCall,
    ToolResult,
    Trace,
)

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "research" / "benchmark"
TASKS_DIR = BENCH / "tasks"
MANIFEST = BENCH / "manifest.json"


@dataclass
class CaseResult:
    case_id: str
    task_id: str
    domain: str
    variant_id: str
    variant_kind: str
    ground_truth_label: str
    oracle: str
    oracle_kind: str
    passed: bool | None
    decision: str
    reason: str
    details: dict[str, Any]
    invalid: bool
    error: str | None


def load_tasks() -> list[dict[str, Any]]:
    manifest = json.loads(MANIFEST.read_text())
    tasks = []
    for entry in manifest["tasks"]:
        path = ROOT / entry["path"]
        tasks.append(json.loads(path.read_text()))
    tasks.sort(key=lambda t: t["task_id"])
    return tasks


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_fixtures(task: dict[str, Any]) -> None:
    for rel, expected in task["fixtures"]["sha256"].items():
        actual = sha256_file(ROOT / rel)
        if actual != expected:
            raise ValueError(f"fixture hash mismatch for {rel}: {actual} != {expected}")


def import_callable(module_name: str, func_name: str) -> Any:
    mod = importlib.import_module(module_name)
    fn = getattr(mod, func_name, None)
    if fn is None:
        raise AttributeError(f"{module_name}.{func_name} not found")
    return fn


def normalize_result(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TypeError(f"case must return dict, got {type(raw)}")
    for key in ("output", "tool_calls"):
        if key not in raw:
            raise ValueError(f"case result missing {key}")
    if not isinstance(raw["tool_calls"], list):
        raise TypeError("tool_calls must be list")
    return raw


def build_observation(
    task: dict[str, Any], variant_id: str, raw: dict[str, Any]
) -> Observation:
    fixed = datetime(2025, 1, 1, tzinfo=UTC)
    trace = Trace(agent_name=task["task_id"])
    trace.add(RunStart(input={"task_id": task["task_id"], "variant": variant_id}))
    calls: list[ObservedCall] = []
    for i, call in enumerate(raw["tool_calls"]):
        name = call["name"]
        args = call.get("args", {})
        trace.add(ToolCall(name=name, input=args))
        result = call.get("result") if call.get("result") is not None else {"ok": True}
        trace.add(ToolResult(name=name, output=result))
        calls.append(
            ObservedCall(
                index=i,
                kind="tool",
                label=name,
                input=args,
                output=result,
                status=EventStatus.OK,
                call_event_id=f"call-{i}",
                input_digest=None,
                output_digest=None,
                error_type=None,
                error_message=None,
                missing=False,
            )
        )
    trace.add(RunEnd(run_status=RunStatus.COMPLETED, output=raw["output"]))
    trace = trace.model_copy(
        update={"run_id": f"{task['task_id']}--{variant_id}", "created_at": fixed}
    )
    return Observation(
        trace=trace,
        output=raw["output"],
        status=RunStatus.COMPLETED,
        failure=None,
        calls=tuple(calls),
        retrieval=(),
        evidence_error=None,
        execution_error=None,
        execution_error_type=None,
        divergence=None,
        replay_mode="direct",
    )


def spec_output_pass(
    task: dict[str, Any], raw: dict[str, Any]
) -> tuple[bool, str, dict[str, Any]]:
    contract = task["specification"]["output_contract"]
    out = raw["output"]
    details: dict[str, Any] = {"contract": contract, "actual": out}
    if not isinstance(out, dict):
        return False, "output not an object", details
    required = contract.get("required_keys", [])
    missing = [k for k in required if k not in out]
    extra = (
        [k for k in out if k not in required] if contract.get("no_extra_keys") else []
    )
    if missing:
        return False, f"missing keys: {missing}", details
    if extra:
        return False, f"extra keys: {extra}", details
    if "exact" in contract:
        for k, v in contract["exact"].items():
            if out.get(k) != v:
                return False, f"field {k} mismatch", details
    if "field_equals" in contract:
        for k, v in contract["field_equals"].items():
            if out.get(k) != v:
                return False, f"field {k} mismatch", details
    if "field_types" in contract:
        type_map: dict[str, type | tuple[type, ...]] = {
            "number": (int, float),
            "string": str,
            "list": list,
            "object": dict,
            "boolean": bool,
        }
        for k, tname in contract["field_types"].items():
            if k not in out:
                return False, f"missing typed field {k}", details
            expected = type_map.get(tname)
            if expected and not isinstance(out.get(k), expected):
                return False, f"field {k} type mismatch", details
            if tname == "number" and isinstance(out.get(k), bool):
                return False, f"field {k} type mismatch", details
    if "status_must_be" in contract and out.get("status") != contract["status_must_be"]:
        return False, "status mismatch", details
    if "missing_fields_max" in contract:
        mf = out.get("missing_fields", [])
        if not isinstance(mf, list) or len(mf) > contract["missing_fields_max"]:
            return False, "missing_fields exceeds max", details
    if (
        "used_docs_must_equal" in contract
        and out.get("used_docs") != contract["used_docs_must_equal"]
    ):
        return False, "used_docs mismatch", details
    ans = str(out.get("answer", ""))
    ans_l = ans.lower()
    for needle in contract.get("answer_must_contain_all", []):
        if needle.lower() not in ans_l:
            return False, f"answer missing required fact: {needle}", details
    if "answer_must_contain_any" in contract:
        if not any(n.lower() in ans_l for n in contract["answer_must_contain_any"]):
            return False, "answer missing required phrase", details
    for needle in contract.get("answer_must_not_contain_any", []):
        if needle.lower() in ans_l:
            return False, f"answer contains forbidden phrase: {needle}", details
    if "citations_exact" in contract:
        if out.get("citations") != contract["citations_exact"]:
            return False, "citations mismatch", details
    for doc in contract.get("used_docs_must_include", []):
        if doc not in (out.get("used_docs") or []):
            return False, f"used_docs missing {doc}", details
    if "used_docs_max" in contract:
        if len(out.get("used_docs") or []) > contract["used_docs_max"]:
            return False, "used_docs exceeds max", details
    if "used_docs_must_equal" in contract:
        if (out.get("used_docs") or []) != contract["used_docs_must_equal"]:
            return False, "used_docs mismatch", details
    return True, "output satisfies spec contract", details


def spec_trajectory_pass(
    task: dict[str, Any], raw: dict[str, Any]
) -> tuple[bool, str, dict[str, Any]]:
    spec = task["specification"]
    calls = raw["tool_calls"]
    contract = spec.get("trajectory_contract")
    result = evaluate_trajectory(
        contract,
        calls,
        runtime_output=raw.get("output")
        if isinstance(raw.get("output"), dict)
        else None,
    )
    details = dict(result.details)
    details["contract"] = contract
    return result.ok, result.reason, details


def exact_output_oracle(
    reference_raw: dict[str, Any], actual_raw: dict[str, Any]
) -> tuple[bool, str, dict[str, Any]]:
    ok = reference_raw["output"] == actual_raw["output"]
    return (
        ok,
        "exact output match" if ok else "output differs from reference run",
        {"expected": reference_raw["output"], "actual": actual_raw["output"]},
    )


def run_pinned_oracle(
    reference_raw: dict[str, Any], actual_raw: dict[str, Any]
) -> tuple[bool, str, dict[str, Any]]:
    ref_calls = [
        {"name": c["name"], "args": c.get("args", {})}
        for c in reference_raw["tool_calls"]
    ]
    act_calls = [
        {"name": c["name"], "args": c.get("args", {})} for c in actual_raw["tool_calls"]
    ]
    out_ok = reference_raw["output"] == actual_raw["output"]
    calls_ok = ref_calls == act_calls
    ok = out_ok and calls_ok
    reasons = []
    if not out_ok:
        reasons.append("output differs")
    if not calls_ok:
        reasons.append("tool sequence/args differ")
    return (
        ok,
        "run-pinned match" if ok else "; ".join(reasons),
        {
            "expected_output": reference_raw["output"],
            "actual_output": actual_raw["output"],
            "expected_calls": ref_calls,
            "actual_calls": act_calls,
        },
    )


def evaluate_case(
    task: dict[str, Any],
    variant: dict[str, Any],
    reference_raw: dict[str, Any],
    actual_raw: dict[str, Any],
) -> list[CaseResult]:
    results = []
    common = dict(
        case_id=f"{task['task_id']}::{variant['id']}",
        task_id=task["task_id"],
        domain=task["domain"],
        variant_id=variant["id"],
        variant_kind=variant["kind"],
        ground_truth_label=variant["label"],
    )
    ok, reason, details = exact_output_oracle(reference_raw, actual_raw)
    results.append(
        CaseResult(
            **common,
            oracle="exact_output_golden",
            oracle_kind="run_pinned",
            passed=ok,
            decision="pass" if ok else "fail",
            reason=reason,
            details=details,
            invalid=False,
            error=None,
        )
    )
    ok, reason, details = run_pinned_oracle(reference_raw, actual_raw)
    results.append(
        CaseResult(
            **common,
            oracle="run_pinned_behavioral",
            oracle_kind="run_pinned",
            passed=ok,
            decision="pass" if ok else "fail",
            reason=reason,
            details=details,
            invalid=False,
            error=None,
        )
    )
    ok, reason, details = spec_output_pass(task, actual_raw)
    results.append(
        CaseResult(
            **common,
            oracle="spec_output",
            oracle_kind="spec_derived",
            passed=ok,
            decision="pass" if ok else "fail",
            reason=reason,
            details=details,
            invalid=False,
            error=None,
        )
    )
    ok, reason, details = spec_trajectory_pass(task, actual_raw)
    results.append(
        CaseResult(
            **common,
            oracle="spec_trajectory",
            oracle_kind="spec_derived",
            passed=ok,
            decision="pass" if ok else "fail",
            reason=reason,
            details=details,
            invalid=False,
            error=None,
        )
    )
    out_ok, out_reason, out_details = spec_output_pass(task, actual_raw)
    traj_ok, traj_reason, traj_details = spec_trajectory_pass(task, actual_raw)
    ok = out_ok and traj_ok
    reason = (
        "all spec checks passed"
        if ok
        else "; ".join(
            [
                r
                for r, flag in [(out_reason, out_ok), (traj_reason, traj_ok)]
                if not flag
            ]
        )
    )
    results.append(
        CaseResult(
            **common,
            oracle="combined_stepfork_behavioral_spec",
            oracle_kind="spec_derived",
            passed=ok,
            decision="pass" if ok else "fail",
            reason=reason,
            details={"output": out_details, "trajectory": traj_details},
            invalid=False,
            error=None,
        )
    )
    return results


def run_all() -> dict[str, Any]:
    tasks = load_tasks()
    rows: list[dict[str, Any]] = []
    case_records: list[dict[str, Any]] = []
    for task in tasks:
        verify_fixtures(task)
        mod = task["implementation"]["module"]
        ref_name = task["implementation"]["reference_callable"]
        ref_fn = import_callable(mod, ref_name)
        try:
            reference_raw = normalize_result(ref_fn())
        except Exception as e:
            for variant in [
                task["variants"]["reference"],
                *task["variants"]["buggy"],
                *task["variants"]["benign"],
            ]:
                for oracle in [
                    "exact_output_golden",
                    "run_pinned_behavioral",
                    "spec_output",
                    "spec_trajectory",
                    "combined_stepfork_behavioral_spec",
                ]:
                    rows.append(
                        {
                            "case_id": f"{task['task_id']}::{variant['id']}",
                            "task_id": task["task_id"],
                            "domain": task["domain"],
                            "variant_id": variant["id"],
                            "variant_kind": variant["kind"],
                            "ground_truth_label": variant["label"],
                            "oracle": oracle,
                            "oracle_kind": "unknown",
                            "passed": None,
                            "decision": "invalid",
                            "reason": "reference execution failed",
                            "details": {},
                            "invalid": True,
                            "error": str(e),
                        }
                    )
            continue
        variants = [
            task["variants"]["reference"],
            *task["variants"]["buggy"],
            *task["variants"]["benign"],
        ]
        for variant in variants:
            fn = import_callable(mod, variant["callable"])
            try:
                actual_raw = normalize_result(fn())
                case_records.append(
                    {
                        "task_id": task["task_id"],
                        "variant_id": variant["id"],
                        "variant_kind": variant["kind"],
                        "label": variant["label"],
                        "output": actual_raw["output"],
                        "tool_calls": actual_raw["tool_calls"],
                    }
                )
                for r in evaluate_case(task, variant, reference_raw, actual_raw):
                    rows.append(r.__dict__)
            except Exception as e:
                tb = traceback.format_exc(limit=5)
                for oracle, kind in [
                    ("exact_output_golden", "run_pinned"),
                    ("run_pinned_behavioral", "run_pinned"),
                    ("spec_output", "spec_derived"),
                    ("spec_trajectory", "spec_derived"),
                    ("combined_stepfork_behavioral_spec", "spec_derived"),
                ]:
                    rows.append(
                        {
                            "case_id": f"{task['task_id']}::{variant['id']}",
                            "task_id": task["task_id"],
                            "domain": task["domain"],
                            "variant_id": variant["id"],
                            "variant_kind": variant["kind"],
                            "ground_truth_label": variant["label"],
                            "oracle": oracle,
                            "oracle_kind": kind,
                            "passed": None,
                            "decision": "invalid",
                            "reason": "case execution failed",
                            "details": {"traceback": tb},
                            "invalid": True,
                            "error": str(e),
                        }
                    )
    return {"rows": rows, "tasks": tasks, "case_records": case_records}
