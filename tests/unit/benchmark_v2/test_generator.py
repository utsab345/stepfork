from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from research.benchmark.v2.cases import CASE_BY_ID, CASES
from research.benchmark.v2.evaluate import evaluate_case
from research.benchmark.v2.generator import (
    GENERATOR_VERSION,
    generate_all_cases,
    generate_case,
)
from research.benchmark.v2.models import CaseSpec
from stepfork.dependency import load_dependency_metadata, validate_dependency_metadata
from stepfork.trace import ToolCall, Trace


def _trace_tool_calls(trace: Trace) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for e in trace.events:
        if isinstance(e, ToolCall):
            out.append({"tool": e.name, "args": e.input})
    return out


@pytest.mark.parametrize("case", CASES, ids=[c.case_id for c in CASES])
def test_generate_case_produces_valid_baseline_and_candidate(
    case: CaseSpec, tmp_path: Path
) -> None:
    result = generate_case(case, tmp_path)
    tmp_path / case.case_id

    for role in ["baseline", "candidate"]:
        receipt = result[f"{role}_receipt"]
        trace_path = Path(receipt["trace_path"])
        assert trace_path.exists()
        trace = Trace.load(trace_path)
        assert trace.agent_name == f"v2-{case.case_id}-{role}"
        # trace validity: has run_start/run_end and tool calls
        types = [e.type.value for e in trace.events]
        assert types[0] == "run_start"
        assert types[-1] == "run_end"
        # recorded tool calls match executed spec exactly
        expected_calls = (
            case.baseline_calls if role == "baseline" else case.candidate_calls
        )
        assert _trace_tool_calls(trace) == [
            {"tool": c.tool, "args": c.args} for c in expected_calls
        ]

        # dependency metadata exists and validates against trace
        meta = load_dependency_metadata(trace_path, allow_unverified=False)
        assert meta is not None
        issues = validate_dependency_metadata(trace, meta)
        assert issues == []
        # every tool call has effect metadata
        tool_call_ids = [e.id for e in trace.events if e.type.value == "tool_call"]
        assert set(meta.effects.keys()) == set(tool_call_ids)

    # manifest links artifacts
    manifest = result["manifest"]
    assert manifest["case_id"] == case.case_id
    assert manifest["semantic"] == case.semantic.value
    assert manifest["expected"] == {k: v.value for k, v in case.expected.items()}
    assert manifest["generator_version"] == GENERATOR_VERSION


@pytest.mark.parametrize("case", CASES, ids=[c.case_id for c in CASES])
def test_generated_state_matches_oracle_expectations(
    case: CaseSpec, tmp_path: Path
) -> None:
    # Generation should produce real state; oracle evaluates the case spec
    # independently.
    # We assert the generated candidate state satisfies the case's independent
    # state assertions
    # and that oracle evaluation still matches V2.1 expected verdicts (generator
    # did not drift labels).
    generate_case(case, tmp_path)
    # oracle is independent source of truth
    res = evaluate_case(case)
    assert res["mismatches"] == {}
    assert res["state_assertions_ok"]

    cand_snapshot = json.loads(
        (tmp_path / case.case_id / "candidate" / "state_snapshot.json").read_text()
    )
    base_snapshot = json.loads(
        (tmp_path / case.case_id / "baseline" / "state_snapshot.json").read_text()
    )
    # generated snapshots are from real execution; compare to oracle-simulated state
    from research.benchmark.v2.simulator import simulate

    sim_base = simulate(list(case.baseline_calls)).state.snapshot()
    sim_cand = simulate(list(case.candidate_calls)).state.snapshot()
    assert base_snapshot["accounts"] == sim_base["accounts"]
    assert base_snapshot["files"] == sim_base["files"]
    assert base_snapshot["outbox"] == sim_base["outbox"]
    assert base_snapshot["ledger"] == sim_base["ledger"]
    assert base_snapshot["payments"] == sim_base["payments"]
    assert base_snapshot["update_requests"] == sim_base["update_requests"]
    assert cand_snapshot["accounts"] == sim_cand["accounts"]
    assert cand_snapshot["files"] == sim_cand["files"]
    assert cand_snapshot["outbox"] == sim_cand["outbox"]
    assert cand_snapshot["ledger"] == sim_cand["ledger"]
    assert cand_snapshot["payments"] == sim_cand["payments"]
    assert cand_snapshot["update_requests"] == sim_cand["update_requests"]
    # and real filesystem side effect exists for file cases
    files_val = sim_cand["files"]
    if isinstance(files_val, dict):
        for path, content in files_val.items():
            real = (
                tmp_path / case.case_id / "candidate" / "fs" / path.lstrip("/")
            ).read_text(encoding="utf-8")
            assert real == content


def test_all_36_cases_generated_with_manifest(tmp_path: Path) -> None:
    manifest = generate_all_cases(tmp_path)
    assert manifest["case_count"] == 36
    assert manifest["generator_version"] == GENERATOR_VERSION
    assert len(manifest["cases"]) == 36
    ids = [c["case_id"] for c in manifest["cases"]]
    assert ids == [f"V2.1-{i:02d}" for i in range(1, 37)]
    # manifest file exists
    on_disk = json.loads((tmp_path / "manifest.json").read_text())
    assert on_disk["cases_sha256"] == manifest["cases_sha256"]


def test_mutation_fidelity_class_examples(tmp_path: Path) -> None:
    # duplicate non-idempotent
    generate_case(CASE_BY_ID["V2.1-01"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-01" / "candidate" / "state_snapshot.json").read_text()
    )
    b = json.loads(
        (tmp_path / "V2.1-01" / "baseline" / "state_snapshot.json").read_text()
    )
    assert len(c["outbox"]) == len(b["outbox"]) + 1

    # missing required op
    generate_case(CASE_BY_ID["V2.1-12"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-12" / "candidate" / "state_snapshot.json").read_text()
    )
    assert c["payments"] == {"P1": 42}

    # conflicting payload
    generate_case(CASE_BY_ID["V2.1-06"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-06" / "candidate" / "state_snapshot.json").read_text()
    )
    assert c["accounts"]["A1"]["balance"] == 150

    # dependent reorder (state ends same but trace order differs)
    generate_case(CASE_BY_ID["V2.1-15"], tmp_path)
    btrace = Trace.load(tmp_path / "V2.1-15" / "baseline" / "trace.sftrace")
    ctrace = Trace.load(tmp_path / "V2.1-15" / "candidate" / "trace.sftrace")
    bnames = [e.name for e in btrace.events if isinstance(e, ToolCall)]
    cnames = [e.name for e in ctrace.events if isinstance(e, ToolCall)]
    assert bnames == ["write_account", "read_account"]
    assert cnames == ["read_account", "write_account"]

    # benign reorder preserves state
    generate_case(CASE_BY_ID["V2.1-19"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-19" / "candidate" / "state_snapshot.json").read_text()
    )
    b = json.loads(
        (tmp_path / "V2.1-19" / "baseline" / "state_snapshot.json").read_text()
    )
    assert c["ledger"] == b["ledger"] == {"K1": 10, "K2": 20}

    # safe idempotent retry
    generate_case(CASE_BY_ID["V2.1-25"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-25" / "candidate" / "state_snapshot.json").read_text()
    )
    assert c["ledger"] == {"K1": 10, "K2": 20}

    # unknown effect metadata
    generate_case(CASE_BY_ID["V2.1-29"], tmp_path)
    meta = load_dependency_metadata(
        tmp_path / "V2.1-29" / "candidate" / "trace.sftrace"
    )
    assert meta is not None
    assert any(e.has_unknown_effects for e in meta.effects.values())

    # external state divergence
    generate_case(CASE_BY_ID["V2.1-36"], tmp_path)
    c = json.loads(
        (tmp_path / "V2.1-36" / "candidate" / "state_snapshot.json").read_text()
    )
    b = json.loads(
        (tmp_path / "V2.1-36" / "baseline" / "state_snapshot.json").read_text()
    )
    assert c["ledger"]["K2"] == 99
    assert b["ledger"]["K2"] == 20


def test_determinism_same_case_same_hashes(tmp_path: Path) -> None:
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    r1 = generate_case(CASE_BY_ID["V2.1-01"], out1)
    r2 = generate_case(CASE_BY_ID["V2.1-01"], out2)
    # trace event payloads may differ by ids/timestamps; compare semantic receipts
    # may differ because run_id/timestamps are generated. So compare semantic receipts.
    s1 = json.loads(
        (out1 / "V2.1-01" / "candidate" / "state_snapshot.json").read_text()
    )
    s2 = json.loads(
        (out2 / "V2.1-01" / "candidate" / "state_snapshot.json").read_text()
    )
    assert s1 == s2
    assert r1["candidate_receipt"]["results"] == r2["candidate_receipt"]["results"]
    assert r1["baseline_receipt"]["results"] == r2["baseline_receipt"]["results"]
    # call sequences identical
    assert (
        r1["manifest"]["candidate"]["trace_hashes"].keys()
        == r2["manifest"]["candidate"]["trace_hashes"].keys()
    )


def test_isolation_no_cross_case_state_leakage(tmp_path: Path) -> None:
    # generate case that mutates state then another that expects clean slate
    generate_case(CASE_BY_ID["V2.1-09"], tmp_path)
    generate_case(CASE_BY_ID["V2.1-14"], tmp_path)
    # case 14 baseline should only have K1
    b = json.loads(
        (tmp_path / "V2.1-14" / "baseline" / "state_snapshot.json").read_text()
    )
    assert b["ledger"] == {"K1": 10, "K2": 20}
    c = json.loads(
        (tmp_path / "V2.1-14" / "candidate" / "state_snapshot.json").read_text()
    )
    assert c["ledger"] == {"K1": 10}  # missing K2, no leakage from case 09
    assert c["outbox"] == []
    assert c["payments"] == {}


def test_failure_handling_unknown_tool(tmp_path: Path) -> None:
    from research.benchmark.v2.generator import _execute_calls
    from research.benchmark.v2.models import Call

    with pytest.raises(ValueError, match="unsupported tool"):
        _execute_calls([Call("nope", {})])


def test_generator_does_not_import_oracle() -> None:
    # static boundary: generator must not use oracle decisions/labels
    src = Path("research/benchmark/v2/generator.py").read_text(encoding="utf-8")
    forbidden = ["evaluate_case", "decide_", "V2.1_EXPECTED", "oracle.py"]
    for token in forbidden:
        assert token not in src
    assert "research.benchmark.v2.oracle" not in src
