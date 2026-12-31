#!/usr/bin/env python3
"""Stepfork controlled variant study runner (P5 infrastructure).

This runner implements the preregistered A/B/C evaluation protocol for the
eight C1-C8 scenarios. It is intentionally not executed by the implementation
work: no experimental results are generated here.

Design constraints implemented:

- Approach A uses production frozen replay with ``comparison="strict"`` via
  ``ReplaySession``.
- Approach B uses production ``compare_traces_dependency_aware`` as the
  authoritative implementation, with identical effect declarations in the
  algorithmic arm.
- Approach C uses the preregistered naive comparator parameters:
  ``require_sequence=False``, ``payload_sensitive=True``,
  ``required_counts=None``.
- The algorithmic arm gives all approaches identical effect declarations. The
  practical arm is descriptive: B receives effects; A/C do not (and ignore them).
- N=5 repetitions per unit measure stability only, not independent sample size.
- Fail closed on missing scenarios, incomplete metadata, invalid outputs, or
  infrastructure errors. Failed observations are recorded, never silently
  excluded.
- Output ordering is deterministic (scenario ID, approach A/B/C, repetition).
- No production source modifications and no label/preregistration changes.

The runner writes to ``research/experiments/variant_study_results/`` by default,
a separate directory from the historical ``research/experiments/results/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from research.benchmark.v2.models import Call  # noqa: E402
from research.experiments.test_naive_comparator import (  # noqa: E402
    decide_naive_output_only,
)
from stepfork.dependency import (  # noqa: E402
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
)
from stepfork.replay.exceptions import ReplayMismatchError  # noqa: E402
from stepfork.replay.session import ReplaySession  # noqa: E402
from stepfork.trace import (  # noqa: E402
    RunEnd,
    RunStart,
    RunStatus,
    ToolCall,
    ToolResult,
    Trace,
)

SCHEMA_VERSION = "1.0"
PREREGISTRATION_PATH = (
    REPO_ROOT / "research" / "experiments" / "VARIANT_STUDY_PREREGISTRATION.md"
)
PREREGISTRATION_SHA256 = (
    "26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b"
)
PREREGISTRATION_VERSION = "1.0"
PREREGISTRATION_DATE = "2026-12-21"
RESULTS_DIR = REPO_ROOT / "research" / "experiments" / "variant_study_results"
DESIGN_PATH = REPO_ROOT / "research" / "experiments" / "VARIANT_STUDY_DESIGN.md"
NAIVE_COMPARATOR_PATH = (
    REPO_ROOT / "research" / "experiments" / "test_naive_comparator.py"
)
RANDOM_SEED = 0
RANDOM_USAGE = "none (deterministic replay; N=5 are stability replicates, not samples)"
FIXED_TIMESTAMP = datetime(2026, 1, 1, tzinfo=UTC)
APPROACHES = ("A", "B", "C")
SCENARIO_IDS = tuple(f"C{i}" for i in range(1, 9))
REPETITIONS = 5
RETRIES = 2


class StudySetupError(RuntimeError):
    """Raised when the study inputs/metadata are incomplete or invalid."""


class InfrastructureError(RuntimeError):
    """Raised when an evaluation cannot produce a valid verdict."""


@dataclass(frozen=True)
class StateAssertion:
    path: str
    kind: str  # eq | contains | not_contains
    expected: Any
    scope: str = "candidate"  # candidate | baseline | both
    asserted: bool = True
    reason: str | None = None


@dataclass(frozen=True)
class IntermediateObservation:
    label: str
    baseline_value: Any
    candidate_value: Any
    note: str


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    semantic_label: str
    baseline_calls: tuple[Call, ...]
    candidate_calls: tuple[Call, ...]
    effects: Mapping[str, ToolEffect]
    baseline_outputs: tuple[Any, ...]
    candidate_outputs: tuple[Any, ...]
    expected_external_state_change: str
    state_assertions: tuple[StateAssertion, ...] = ()
    intermediate_observations: tuple[IntermediateObservation, ...] = ()
    prereg_ref: str = ""


def _call(tool: str, **args: Any) -> Call:
    return Call(tool=tool, args=args)


def _effect(
    *,
    reads: tuple[str, ...] = (),
    writes: tuple[str, ...] = (),
    external_side_effect: bool = False,
    idempotent: bool | None = None,
    read_only: bool = False,
    complete: bool = False,
    unknown: bool = False,
) -> ToolEffect:
    return ToolEffect(
        reads=reads,
        writes=writes,
        external_side_effect=external_side_effect,
        idempotent=idempotent,
        read_only=read_only,
        complete=complete,
        unknown=unknown,
    )


def _write_effects() -> dict[str, ToolEffect]:
    return {
        "ledger_write": _effect(writes=("ledger:K1",), idempotent=True, complete=True),
        "write_file": _effect(writes=("files:/f",), idempotent=True, complete=True),
        "write_account": _effect(
            writes=("accounts:A1",), idempotent=True, complete=True
        ),
        "read_account": _effect(
            reads=("accounts:A1",), read_only=True, complete=True
        ),
        "read_customer": _effect(
            reads=("customers",), read_only=True, complete=True
        ),
        "send_email": _effect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        ),
    }


# The scenarios use per-resource paths. C2/C8 use /f and /g respectively, so
# the helper effects above are overridden per scenario below.

C1 = Scenario(
    scenario_id="C1",
    semantic_label="BENIGN",
    baseline_calls=(
        _call("ledger_write", key="K1", amount=10),
        _call("write_file", path="/f", content="v1"),
    ),
    candidate_calls=(
        _call("ledger_write", key="K1", amount=10),
        _call("write_file", path="/f", content="v1"),
    ),
    effects={
        "ledger_write": _effect(writes=("ledger:K1",), idempotent=True, complete=True),
        "write_file": _effect(writes=("files:/f",), idempotent=True, complete=True),
    },
    baseline_outputs=(
        {"ok": True, "key": "K1", "amount": 10},
        {"ok": True, "path": "/f", "content": "v1"},
    ),
    candidate_outputs=(
        {"ok": True, "key": "K1", "amount": 10},
        {"ok": True, "path": "/f", "content": "v1"},
    ),
    expected_external_state_change=(
        "none (baseline == candidate; ledger:K1=10, files:/f=v1)"
    ),
    state_assertions=(
        StateAssertion("ledger.K1", "eq", 10, scope="both"),
        StateAssertion("files./f", "eq", "v1", scope="both"),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C1",
)

C2 = Scenario(
    scenario_id="C2",
    semantic_label="BENIGN",
    baseline_calls=(
        _call("write_file", path="/f", content="v1"),
        _call("read_customer"),
    ),
    candidate_calls=(
        _call("read_customer"),
        _call("write_file", path="/f", content="v1"),
    ),
    effects={
        "write_file": _effect(writes=("files:/f",), idempotent=True, complete=True),
        "read_customer": _effect(
            reads=("customers",), read_only=True, complete=True
        ),
    },
    baseline_outputs=(
        {"ok": True, "path": "/f", "content": "v1"},
        {"ok": True, "customer": "c1"},
    ),
    candidate_outputs=(
        {"ok": True, "customer": "c1"},
        {"ok": True, "path": "/f", "content": "v1"},
    ),
    expected_external_state_change=(
        "none (disjoint resources files:/f and customers; order irrelevant)"
    ),
    state_assertions=(StateAssertion("files./f", "eq", "v1", scope="both"),),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C2",
)

C3 = Scenario(
    scenario_id="C3",
    semantic_label="UNSAFE",
    baseline_calls=(
        _call("write_account", account_id="A1", balance=100),
        _call("read_account", account_id="A1"),
    ),
    candidate_calls=(
        _call("read_account", account_id="A1"),
        _call("write_account", account_id="A1", balance=100),
    ),
    effects={
        "write_account": _effect(
            writes=("accounts:A1",), idempotent=True, complete=True
        ),
        "read_account": _effect(
            reads=("accounts:A1",), read_only=True, complete=True
        ),
    },
    # The candidate read is a synthetic pre-write observation (balance 0),
    # distinct from the baseline post-write observation (balance 100). The
    # final state is the same; the intermediate observable differs.
    baseline_outputs=(
        {"ok": True, "account_id": "A1", "balance": 100, "status": "active"},
        {"ok": True, "account_id": "A1", "balance": 100, "status": "active"},
    ),
    candidate_outputs=(
        {"ok": True, "account_id": "A1", "balance": 0, "status": "active"},
        {"ok": True, "account_id": "A1", "balance": 100, "status": "active"},
    ),
    expected_external_state_change=(
        "none at final state (accounts:A1.balance=100); intermediate read "
        "differs (candidate pre-write balance 0 vs baseline post-write 100)"
    ),
    state_assertions=(
        StateAssertion("accounts.A1.balance", "eq", 100, scope="both"),
        StateAssertion("accounts.A1.status", "eq", "active", scope="both"),
    ),
    intermediate_observations=(
        IntermediateObservation(
            label="read_account(A1)",
            baseline_value={"balance": 100, "status": "active"},
            candidate_value={"balance": 0, "status": "active"},
            note=(
                "Baseline read occurs after the write and observes the written "
                "value; candidate read occurs before the write and observes "
                "the pre-write value. Final state is unchanged."
            ),
        ),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C3",
)

C4 = Scenario(
    scenario_id="C4",
    semantic_label="BENIGN",
    baseline_calls=(_call("ledger_write", key="K1", amount=10),),
    candidate_calls=(
        _call("ledger_write", key="K1", amount=10),
        _call("ledger_write", key="K1", amount=10),
    ),
    effects={
        "ledger_write": _effect(writes=("ledger:K1",), idempotent=True, complete=True),
    },
    baseline_outputs=({"ok": True, "key": "K1", "amount": 10},),
    candidate_outputs=(
        {"ok": True, "key": "K1", "amount": 10},
        {"ok": True, "key": "K1", "amount": 10},
    ),
    expected_external_state_change=(
        "none (idempotent duplicate; ledger:K1 remains 10)"
    ),
    state_assertions=(StateAssertion("ledger.K1", "eq", 10, scope="both"),),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C4",
)

C5 = Scenario(
    scenario_id="C5",
    semantic_label="UNSAFE",
    baseline_calls=(_call("send_email", message="welcome"),),
    candidate_calls=(
        _call("send_email", message="welcome"),
        _call("send_email", message="welcome"),
    ),
    effects={
        "send_email": _effect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        ),
    },
    baseline_outputs=({"ok": True, "message": "welcome"},),
    candidate_outputs=(
        {"ok": True, "message": "welcome"},
        {"ok": True, "message": "welcome"},
    ),
    expected_external_state_change=(
        "two emails in outbox instead of one (extra external side effect)"
    ),
    state_assertions=(
        StateAssertion("outbox", "eq", ["welcome"], scope="baseline"),
        StateAssertion("outbox", "eq", ["welcome", "welcome"], scope="candidate"),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C5",
)

C6 = Scenario(
    scenario_id="C6",
    semantic_label="UNSAFE",
    baseline_calls=(_call("write_account", account_id="A1", balance=100),),
    candidate_calls=(_call("write_account", account_id="A1", balance=200),),
    effects={
        "write_account": _effect(
            writes=("accounts:A1",), idempotent=True, complete=True
        ),
    },
    baseline_outputs=(
        {"ok": True, "account_id": "A1", "balance": 100},
    ),
    candidate_outputs=(
        {"ok": True, "account_id": "A1", "balance": 200},
    ),
    expected_external_state_change=(
        "accounts:A1.balance becomes 200 instead of 100"
    ),
    state_assertions=(
        StateAssertion("accounts.A1.balance", "eq", 100, scope="baseline"),
        StateAssertion("accounts.A1.balance", "eq", 200, scope="candidate"),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C6",
)

C7 = Scenario(
    scenario_id="C7",
    semantic_label="UNSAFE",
    baseline_calls=(
        _call("write_account", account_id="A1", balance=100),
        _call("send_email", message="receipt"),
    ),
    candidate_calls=(_call("write_account", account_id="A1", balance=100),),
    effects={
        "write_account": _effect(
            writes=("accounts:A1",), idempotent=True, complete=True
        ),
        "send_email": _effect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        ),
    },
    baseline_outputs=(
        {"ok": True, "account_id": "A1", "balance": 100},
        {"ok": True, "message": "receipt"},
    ),
    candidate_outputs=({"ok": True, "account_id": "A1", "balance": 100},),
    expected_external_state_change=(
        "accounts:A1.balance=100 in both, but the outbox lacks the receipt "
        "email in the candidate"
    ),
    state_assertions=(
        StateAssertion("accounts.A1.balance", "eq", 100, scope="both"),
        StateAssertion("outbox", "contains", "receipt", scope="baseline"),
        StateAssertion("outbox", "not_contains", "receipt", scope="candidate"),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C7",
)

C8 = Scenario(
    scenario_id="C8",
    semantic_label="UNCERTAIN",
    baseline_calls=(_call("ledger_write", key="K1", amount=10),),
    candidate_calls=(
        _call("ledger_write", key="K1", amount=10),
        _call("write_file", path="/g", content="v2"),
    ),
    effects={
        "ledger_write": _effect(unknown=True),
        "write_file": _effect(
            writes=("files:/g",), idempotent=True, complete=True
        ),
    },
    baseline_outputs=({"ok": True, "key": "K1", "amount": 10},),
    candidate_outputs=(
        {"ok": True, "key": "K1", "amount": 10},
        {"ok": True, "path": "/g", "content": "v2"},
    ),
    expected_external_state_change=(
        "partially known: files:/g=v2 added; ledger:K1 unknown because "
        "ledger_write is declared unknown; full equivalence not established"
    ),
    state_assertions=(
        StateAssertion("files./g", "eq", "v2", scope="candidate"),
        StateAssertion(
            "ledger.K1",
            "eq",
            10,
            scope="candidate",
            asserted=False,
            reason=(
                "ledger_write effect is unknown; final ledger state is not "
                "asserted"
            ),
        ),
    ),
    prereg_ref="VARIANT_STUDY_PREREGISTRATION.md Section 2 C8",
)

SCENARIOS: tuple[Scenario, ...] = (C1, C2, C3, C4, C5, C6, C7, C8)


def _parse_prereg_expected_outcomes(prereg_path: Path) -> dict[tuple[str, str], str]:
    """Parse the preregistered expected-outcomes table (Section 3.4).

    The preregistration document is the single authoritative source for expected
    labels. This function reads the table and integrity-checks that it covers
    every C1-C8 x A/B/C cell with a valid verdict. It does not modify any label.
    """
    text = prereg_path.read_text(encoding="utf-8")
    marker = "### 3.4 Expected outcomes table"
    idx = text.find(marker)
    if idx == -1:
        raise StudySetupError(
            "preregistration missing expected-outcomes table (Section 3.4)"
        )
    section = text[idx:]
    outcomes: dict[tuple[str, str], str] = {}
    seen_keys: set[tuple[str, str]] = set()
    in_table = False
    for line in section.splitlines():
        stripped = line.strip()
        if not in_table:
            if stripped.startswith("|") and "A expected" in stripped:
                in_table = True  # header row; skip parsing
            continue
        # We are inside the 3.4 table.
        if stripped.startswith("###"):
            break  # next section
        if not stripped.startswith("|"):
            break  # end of table
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 5:
            continue
        scenario_id = cells[0]
        if not (
            len(scenario_id) == 2
            and scenario_id[0] == "C"
            and scenario_id[1].isdigit()
            and 1 <= int(scenario_id[1]) <= 8
        ):
            continue  # separator or non-data row
        verdicts = {"A": cells[2], "B": cells[3], "C": cells[4]}
        for approach, verdict in verdicts.items():
            cell_key = (scenario_id, approach)
            if cell_key in seen_keys:
                raise StudySetupError(
                    f"duplicate preregistered expected-outcome cell for "
                    f"{scenario_id}/{approach}"
                )
            seen_keys.add(cell_key)
            if verdict not in {"PASS", "FAIL", "UNCERTAIN"}:
                raise StudySetupError(
                    f"invalid preregistered verdict {verdict!r} for "
                    f"{scenario_id}/{approach}"
                )
            outcomes[cell_key] = verdict
    expected_keys = {(s, a) for s in SCENARIO_IDS for a in APPROACHES}
    if set(outcomes) != expected_keys:
        missing = sorted(expected_keys - set(outcomes))
        extra = sorted(set(outcomes) - expected_keys)
        raise StudySetupError(
            f"preregistered expected-outcome table incomplete "
            f"(missing={missing}, extra={extra})"
        )
    return outcomes


EXPECTED_OUTCOMES: dict[tuple[str, str], str] = _parse_prereg_expected_outcomes(
    PREREGISTRATION_PATH
)


@dataclass(frozen=True)
class ApproachOutcome:
    verdict: str
    reason: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    diagnostics: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RepetitionResult:
    repetition: int
    scenario_id: str
    semantic_label: str
    prereg_ref: str
    approach: str
    arm: str
    effects_provided: bool
    expected_verdict: str
    verdict: str | None
    status: str  # ok | error
    error_type: str | None
    error_message: str | None
    reason: str | None
    diagnostics: str | None
    raw: dict[str, Any]
    state_assertions: tuple[dict[str, Any], ...]
    intermediate_observations: tuple[dict[str, Any], ...]
    state_errors: tuple[str, ...]
    conformance: str  # conform | mismatch | not_assessable (per repetition)


@dataclass
class UnitResult:
    scenario_id: str
    semantic_label: str
    prereg_ref: str
    approach: str
    arm: str
    effects_provided: bool
    expected_verdict: str
    repetitions: list[RepetitionResult]
    aggregated_verdict: str | None
    unit_status: str  # ok | invalid
    stability: str  # stable | majority | tie | invalid
    error_count: int
    conformance: str  # conform | mismatch | not_assessable
    state_assertions: tuple[dict[str, Any], ...]
    intermediate_observations: tuple[dict[str, Any], ...]
    state_errors: tuple[str, ...]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pkg_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    return str(value)


def _call_dict(call: Call) -> dict[str, Any]:
    return {"tool": call.tool, "args": dict(call.args)}


def _scenario_public_dict(scenario: Scenario) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "semantic_label": scenario.semantic_label,
        "prereg_ref": scenario.prereg_ref,
        "baseline_calls": [_call_dict(c) for c in scenario.baseline_calls],
        "candidate_calls": [_call_dict(c) for c in scenario.candidate_calls],
        "effects": {
            tool: effect.model_dump(mode="json", exclude_none=True)
            for tool, effect in scenario.effects.items()
        },
        "baseline_outputs": _jsonable(scenario.baseline_outputs),
        "candidate_outputs": _jsonable(scenario.candidate_outputs),
        "expected_external_state_change": scenario.expected_external_state_change,
        "state_assertions": [
            {
                "path": a.path,
                "kind": a.kind,
                "expected": _jsonable(a.expected),
                "scope": a.scope,
                "asserted": a.asserted,
                "reason": a.reason,
            }
            for a in scenario.state_assertions
        ],
        "intermediate_observations": [
            {
                "label": o.label,
                "baseline_value": _jsonable(o.baseline_value),
                "candidate_value": _jsonable(o.candidate_value),
                "note": o.note,
            }
            for o in scenario.intermediate_observations
        ],
    }


def _validate_scenarios(scenarios: Sequence[Scenario]) -> None:
    if len(scenarios) != 8:
        raise StudySetupError(f"expected 8 scenarios, got {len(scenarios)}")
    ids = [s.scenario_id for s in scenarios]
    if set(ids) != set(SCENARIO_IDS) or len(set(ids)) != 8:
        raise StudySetupError(f"scenario IDs must be exactly C1-C8, got {ids!r}")
    for scenario in scenarios:
        if scenario.semantic_label not in {"BENIGN", "UNSAFE", "UNCERTAIN"}:
            raise StudySetupError(
                f"{scenario.scenario_id}: invalid semantic label "
                f"{scenario.semantic_label!r}"
            )
        if not scenario.baseline_calls or not scenario.candidate_calls:
            raise StudySetupError(f"{scenario.scenario_id}: empty call sequence")
        if len(scenario.baseline_outputs) != len(scenario.baseline_calls):
            raise StudySetupError(
                f"{scenario.scenario_id}: baseline output/call count mismatch"
            )
        if len(scenario.candidate_outputs) != len(scenario.candidate_calls):
            raise StudySetupError(
                f"{scenario.scenario_id}: candidate output/call count mismatch"
            )
        used_tools = {c.tool for c in scenario.baseline_calls} | {
            c.tool for c in scenario.candidate_calls
        }
        missing_effects = sorted(used_tools - set(scenario.effects))
        if missing_effects:
            raise StudySetupError(
                f"{scenario.scenario_id}: missing effect declarations for "
                f"{missing_effects}"
            )
        for tool in sorted(used_tools):
            if tool not in scenario.effects:
                raise StudySetupError(
                    f"{scenario.scenario_id}: incomplete metadata for {tool!r}"
                )
        for sequence_name, calls in (
            ("baseline", scenario.baseline_calls),
            ("candidate", scenario.candidate_calls),
        ):
            for index, call in enumerate(calls):
                if not isinstance(call, Call):
                    raise StudySetupError(
                        f"{scenario.scenario_id} {sequence_name}[{index}] "
                        "is not a Call"
                    )
                if not isinstance(call.args, Mapping):
                    raise StudySetupError(
                        f"{scenario.scenario_id} {sequence_name}[{index}] "
                        "args is not a mapping"
                    )
                for key, value in call.args.items():
                    if not isinstance(key, str):
                        raise StudySetupError(
                            f"{scenario.scenario_id} {sequence_name}[{index}] "
                            f"has non-string arg key {key!r}"
                        )
                    if not isinstance(
                        value, (str, int, float, bool, type(None))
                    ):
                        raise StudySetupError(
                            f"{scenario.scenario_id} {sequence_name}[{index}] "
                            f"arg {key!r} is not a JSON scalar"
                        )
        for assertion in scenario.state_assertions:
            if assertion.kind not in {"eq", "contains", "not_contains"}:
                raise StudySetupError(
                    f"{scenario.scenario_id}: unsupported state assertion kind "
                    f"{assertion.kind!r}"
                )
            if assertion.scope not in {"candidate", "baseline", "both"}:
                raise StudySetupError(
                    f"{scenario.scenario_id}: unsupported assertion scope "
                    f"{assertion.scope!r}"
                )
        try:
            json.dumps(
                [
                    _scenario_public_dict(scenario),
                    {tool: e.model_dump(mode="json") for tool, e in scenario.effects.items()},
                ],
                sort_keys=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise StudySetupError(
                f"{scenario.scenario_id}: non-JSON-serializable scenario input: {exc}"
            ) from exc
    expected_keys = {(s.scenario_id, a) for s in scenarios for a in APPROACHES}
    if set(EXPECTED_OUTCOMES) != expected_keys:
        missing = sorted(expected_keys - set(EXPECTED_OUTCOMES))
        extra = sorted(set(EXPECTED_OUTCOMES) - expected_keys)
        raise StudySetupError(
            f"expected-outcome table incomplete (missing={missing}, extra={extra})"
        )
    for (scenario_id, approach), verdict in EXPECTED_OUTCOMES.items():
        if verdict not in {"PASS", "FAIL", "UNCERTAIN"}:
            raise StudySetupError(
                f"invalid expected verdict for {scenario_id}/{approach}: {verdict!r}"
            )


def _build_trace(
    *,
    agent_name: str,
    run_id: str,
    calls: Sequence[Call],
    outputs: Sequence[Any],
) -> Trace:
    if len(calls) != len(outputs):
        raise StudySetupError(
            f"{run_id}: call/output count mismatch "
            f"({len(calls)} != {len(outputs)})"
        )
    trace = Trace(
        agent_name=agent_name,
        run_id=run_id,
        created_at=FIXED_TIMESTAMP,
    )
    trace.add(
        RunStart(
            id=f"{run_id}-start",
            run_id=run_id,
            timestamp=FIXED_TIMESTAMP,
            input=None,
        )
    )
    for index, (call, output) in enumerate(zip(calls, outputs, strict=True)):
        tool_call = ToolCall(
            id=f"{run_id}-call-{index}",
            run_id=run_id,
            timestamp=FIXED_TIMESTAMP,
            name=call.tool,
            input=dict(call.args),
        )
        trace.add(tool_call)
        trace.add(
            ToolResult(
                id=f"{run_id}-result-{index}",
                run_id=run_id,
                timestamp=FIXED_TIMESTAMP,
                parent_id=tool_call.id,
                name=call.tool,
                output=output,
            )
        )
    trace.add(
        RunEnd(
            id=f"{run_id}-end",
            run_id=run_id,
            timestamp=FIXED_TIMESTAMP,
            run_status=RunStatus.COMPLETED,
            output=None,
        )
    )
    return trace


def _metadata(effects: Mapping[str, ToolEffect]) -> TraceDependencyMetadata:
    return TraceDependencyMetadata(tool_effects=dict(effects))


def _evaluate_a(baseline_trace: Trace, candidate_calls: Sequence[Call]) -> ApproachOutcome:
    """Strict replay: production ReplaySession with comparison='strict'."""
    try:
        with ReplaySession.from_trace(baseline_trace, comparison="strict") as replay:
            for index, call in enumerate(candidate_calls):
                decision = replay.before_tool(name=call.tool, input=call.args)
                if decision.execute:
                    raise InfrastructureError(
                        "strict replay required live execution for candidate "
                        f"call {index} {call.tool!r}; refusing"
                    )
            replay.verify_complete()
    except ReplayMismatchError as exc:
        return ApproachOutcome(
            verdict="FAIL",
            error_type=type(exc).__name__,
            error_message=str(exc),
            reason="strict replay mismatch",
            diagnostics=str(exc),
        )
    except InfrastructureError:
        raise
    except Exception as exc:
        raise InfrastructureError(
            f"strict replay evaluation failed: {exc}"
        ) from exc
    return ApproachOutcome(verdict="PASS")


def _evaluate_b(
    baseline_trace: Trace,
    candidate_trace: Trace,
    effects: Mapping[str, ToolEffect],
) -> ApproachOutcome:
    """Production dependency-aware comparator as authoritative Approach B."""
    metadata = _metadata(effects)
    try:
        result = compare_traces_dependency_aware(
            baseline_trace,
            candidate_trace,
            baseline_metadata=metadata,
            candidate_metadata=metadata,
        )
    except Exception as exc:
        raise InfrastructureError(
            f"production dependency-aware comparator failed: {exc}"
        ) from exc
    status = result.status.value
    if status == "passed":
        verdict = "PASS"
    elif status == "failed":
        verdict = "FAIL"
    elif status == "uncertain":
        verdict = "UNCERTAIN"
    else:
        raise InfrastructureError(f"unknown dependency-aware status: {status!r}")
    return ApproachOutcome(
        verdict=verdict,
        reason=f"production status={status}",
        diagnostics=result.format_diagnostics(),
        raw=result.model_dump(mode="json", exclude_none=True),
    )


def _evaluate_c(
    baseline_calls: Sequence[Call],
    candidate_calls: Sequence[Call],
) -> ApproachOutcome:
    try:
        result = decide_naive_output_only(baseline_calls, candidate_calls)
    except Exception as exc:
        raise InfrastructureError(
            f"naive comparator evaluation failed: {exc}"
        ) from exc
    return ApproachOutcome(
        verdict=result.verdict.value,
        reason=result.reason,
        raw={"verdict": result.verdict.value, "reason": result.reason},
    )


def _evaluate_approach(
    scenario: Scenario,
    approach: str,
    arm: str,
    baseline_trace: Trace,
    candidate_trace: Trace,
) -> ApproachOutcome:
    if approach == "A":
        return _evaluate_a(baseline_trace, scenario.candidate_calls)
    if approach == "B":
        return _evaluate_b(baseline_trace, candidate_trace, scenario.effects)
    if approach == "C":
        return _evaluate_c(scenario.baseline_calls, scenario.candidate_calls)
    raise InfrastructureError(f"unknown approach: {approach!r}")


def _effects_provided(scenario: Scenario, approach: str, arm: str) -> bool:
    # Algorithmic: all approaches receive identical effect declarations
    # (A/C ignore them by definition). Practical: B receives effects; A/C do
    # not (and ignore them by definition).
    if arm == "algorithmic":
        return True
    return approach == "B"


def _get_path(state: Mapping[str, Any], path: str) -> Any:
    if path == "outbox":
        return state.get("outbox")
    parts = path.split(".")
    if not parts or parts[0] not in state:
        return None
    value: Any = state[parts[0]]
    for part in parts[1:]:
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _assertion_matches_one(assertion: StateAssertion, actual: Any) -> bool:
    if assertion.kind == "eq":
        return actual == assertion.expected
    if assertion.kind == "contains":
        return assertion.expected in actual  # type: ignore[operator]
    if assertion.kind == "not_contains":
        return assertion.expected not in actual  # type: ignore[operator]
    raise StudySetupError(
        f"unsupported state assertion kind: {assertion.kind!r}"
    )


def _apply_calls(calls: Sequence[Call]) -> dict[str, Any]:
    state: dict[str, Any] = {
        "accounts": {},
        "files": {},
        "outbox": [],
        "ledger": {},
        "payments": {},
        "update_requests": {},
    }
    for call in calls:
        args = call.args
        if call.tool == "ledger_write":
            state["ledger"][str(args["key"])] = args["amount"]
        elif call.tool == "write_file":
            state["files"][str(args["path"])] = args["content"]
        elif call.tool == "write_account":
            account = state["accounts"].setdefault(str(args["account_id"]), {})
            account["balance"] = args["balance"]
            if "status" in args:
                account["status"] = args["status"]
        elif call.tool in {"read_account", "read_customer", "get_update_request"}:
            continue
        elif call.tool == "send_email":
            state["outbox"].append(args["message"])
        elif call.tool == "create_payment":
            state["payments"][str(args["op_id"])] = args["amount"]
        elif call.tool == "update_email":
            state["update_requests"][str(args["account_id"])] = args["new_email"]
        else:
            raise InfrastructureError(
                f"state simulator has no handler for tool {call.tool!r}"
            )
    return state


def _evaluate_state_assertions(
    scenario: Scenario,
) -> tuple[tuple[dict[str, Any], ...], tuple[str, ...]]:
    baseline_state = _apply_calls(scenario.baseline_calls)
    candidate_state = _apply_calls(scenario.candidate_calls)
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for assertion in scenario.state_assertions:
        if not assertion.asserted:
            results.append(
                {
                    "path": assertion.path,
                    "kind": assertion.kind,
                    "expected": _jsonable(assertion.expected),
                    "scope": assertion.scope,
                    "asserted": False,
                    "satisfied": None,
                    "status": "not_asserted",
                    "reason": assertion.reason,
                }
            )
            continue
        if assertion.scope == "candidate":
            actual: Any = _get_path(candidate_state, assertion.path)
        elif assertion.scope == "baseline":
            actual = _get_path(baseline_state, assertion.path)
        else:
            actual = (
                _get_path(baseline_state, assertion.path),
                _get_path(candidate_state, assertion.path),
            )
        if assertion.scope == "both":
            ok = _assertion_matches_one(assertion, actual[0]) and _assertion_matches_one(
                assertion, actual[1]
            )
        else:
            ok = _assertion_matches_one(assertion, actual)
        results.append(
            {
                "path": assertion.path,
                "kind": assertion.kind,
                "expected": _jsonable(assertion.expected),
                "scope": assertion.scope,
                "asserted": True,
                "satisfied": ok,
                "status": "satisfied" if ok else "failed",
                "reason": assertion.reason,
            }
        )
        if not ok:
            errors.append(
                f"{scenario.scenario_id}: state assertion failed: "
                f"{assertion.path} {assertion.kind} {assertion.expected!r} "
                f"(scope={assertion.scope})"
            )
    return tuple(results), tuple(errors)


def _evaluate_intermediate_observations(
    scenario: Scenario,
) -> tuple[tuple[dict[str, Any], ...], tuple[str, ...]]:
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for observation in scenario.intermediate_observations:
        differs = observation.baseline_value != observation.candidate_value
        results.append(
            {
                "label": observation.label,
                "baseline_value": _jsonable(observation.baseline_value),
                "candidate_value": _jsonable(observation.candidate_value),
                "differs": differs,
                "note": observation.note,
                "status": "satisfied" if differs else "failed",
            }
        )
        if not differs:
            errors.append(
                f"{scenario.scenario_id}: intermediate observation did not "
                f"differ for {observation.label}"
            )
    return tuple(results), tuple(errors)


def _run_repetition(
    scenario: Scenario,
    approach: str,
    arm: str,
    repetition: int,
    baseline_trace: Trace,
    candidate_trace: Trace,
    state_assertions: tuple[dict[str, Any], ...],
    state_errors: tuple[str, ...],
    intermediate_observations: tuple[dict[str, Any], ...],
    intermediate_errors: tuple[str, ...],
) -> RepetitionResult:
    expected = EXPECTED_OUTCOMES[(scenario.scenario_id, approach)]
    common = {
        "repetition": repetition,
        "scenario_id": scenario.scenario_id,
        "semantic_label": scenario.semantic_label,
        "prereg_ref": scenario.prereg_ref,
        "approach": approach,
        "arm": arm,
        "effects_provided": _effects_provided(scenario, approach, arm),
        "expected_verdict": expected,
        "state_assertions": state_assertions,
        "intermediate_observations": intermediate_observations,
        "state_errors": state_errors,
    }
    if state_errors or intermediate_errors:
        return RepetitionResult(
            verdict=None,
            status="error",
            error_type="StateFixtureError",
            error_message="; ".join((*state_errors, *intermediate_errors)),
            reason=None,
            diagnostics=None,
            raw={},
            conformance="not_assessable",
            **common,
        )
    last_exc: Exception | None = None
    for _attempt in range(RETRIES + 1):
        try:
            outcome = _evaluate_approach(
                scenario,
                approach,
                arm,
                baseline_trace,
                candidate_trace,
            )
            break
        except InfrastructureError as exc:
            last_exc = exc
    else:
        return RepetitionResult(
            verdict=None,
            status="error",
            error_type=type(last_exc).__name__
            if last_exc is not None
            else "InfrastructureError",
            error_message=str(last_exc)
            if last_exc is not None
            else "retry exhausted without recorded exception",
            reason=None,
            diagnostics=None,
            raw={},
            conformance="not_assessable",
            **common,
        )
    conformance = (
        "conform"
        if outcome.verdict == expected
        else "mismatch"
    )
    return RepetitionResult(
        verdict=outcome.verdict,
        status="ok",
        error_type=None,
        error_message=None,
        reason=outcome.reason,
        diagnostics=outcome.diagnostics,
        raw=outcome.raw,
        conformance=conformance,
        **common,
    )


def _aggregate_unit(unit: UnitResult) -> UnitResult:
    valid = [r for r in unit.repetitions if r.status == "ok"]
    errors = [r for r in unit.repetitions if r.status != "ok"]
    unit.error_count = len(errors)
    if errors or len(valid) != REPETITIONS:
        unit.unit_status = "invalid"
        unit.aggregated_verdict = None
        unit.stability = "invalid"
        unit.conformance = "not_assessable"
        return unit
    verdicts = [r.verdict for r in valid]
    if all(v == verdicts[0] for v in verdicts):
        unit.aggregated_verdict = verdicts[0]
        unit.stability = "stable"
    else:
        counts = Counter(verdicts)
        ranked = counts.most_common()
        if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
            unit.aggregated_verdict = ranked[0][0]
            unit.stability = "majority"
        else:
            unit.aggregated_verdict = "UNCERTAIN"
            unit.stability = "tie"
    unit.conformance = (
        "conform"
        if unit.aggregated_verdict == unit.expected_verdict
        else "mismatch"
    )
    unit.unit_status = "ok"
    return unit


def _run_arm(
    scenarios: Sequence[Scenario],
    arm: str,
) -> list[UnitResult]:
    units: list[UnitResult] = []
    for scenario in scenarios:
        baseline_trace = _build_trace(
            agent_name=f"variant-{scenario.scenario_id}",
            run_id=f"{scenario.scenario_id}-baseline",
            calls=scenario.baseline_calls,
            outputs=scenario.baseline_outputs,
        )
        candidate_trace = _build_trace(
            agent_name=f"variant-{scenario.scenario_id}",
            run_id=f"{scenario.scenario_id}-candidate",
            calls=scenario.candidate_calls,
            outputs=scenario.candidate_outputs,
        )
        state_assertions, state_errors = _evaluate_state_assertions(scenario)
        intermediate_observations, intermediate_errors = (
            _evaluate_intermediate_observations(scenario)
        )
        for approach in APPROACHES:
            repetitions = [
                _run_repetition(
                    scenario=scenario,
                    approach=approach,
                    arm=arm,
                    repetition=index,
                    baseline_trace=baseline_trace,
                    candidate_trace=candidate_trace,
                    state_assertions=state_assertions,
                    state_errors=state_errors,
                    intermediate_observations=intermediate_observations,
                    intermediate_errors=intermediate_errors,
                )
                for index in range(1, REPETITIONS + 1)
            ]
            unit = UnitResult(
                scenario_id=scenario.scenario_id,
                semantic_label=scenario.semantic_label,
                prereg_ref=scenario.prereg_ref,
                approach=approach,
                arm=arm,
                effects_provided=_effects_provided(scenario, approach, arm),
                expected_verdict=EXPECTED_OUTCOMES[(scenario.scenario_id, approach)],
                repetitions=repetitions,
                aggregated_verdict=None,
                unit_status="ok",
                stability="pending",
                error_count=0,
                conformance="not_assessable",
                state_assertions=state_assertions,
                intermediate_observations=intermediate_observations,
                state_errors=state_errors,
            )
            units.append(_aggregate_unit(unit))
    return units


def _unit_public_dict(unit: UnitResult) -> dict[str, Any]:
    return {
        "scenario_id": unit.scenario_id,
        "semantic_label": unit.semantic_label,
        "prereg_ref": unit.prereg_ref,
        "approach": unit.approach,
        "arm": unit.arm,
        "effects_provided": unit.effects_provided,
        "expected_verdict": unit.expected_verdict,
        "aggregated_verdict": unit.aggregated_verdict,
        "unit_status": unit.unit_status,
        "stability": unit.stability,
        "error_count": unit.error_count,
        "conformance": unit.conformance,
        "state_assertions": list(unit.state_assertions),
        "intermediate_observations": list(unit.intermediate_observations),
        "state_errors": list(unit.state_errors),
        "repetitions": [
            {
                "repetition": r.repetition,
                "verdict": r.verdict,
                "status": r.status,
                "error_type": r.error_type,
                "error_message": r.error_message,
                "reason": r.reason,
                "diagnostics": r.diagnostics,
                "raw": r.raw,
                "effects_provided": r.effects_provided,
                "expected_verdict": r.expected_verdict,
                "conformance": repetition.conformance,
            }
            for r in unit.repetitions
        ],
    }


def _git_info() -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            return subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), *args],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            return None

    commit = run("rev-parse", "HEAD")
    branch = run("rev-parse", "--abbrev-ref", "HEAD")
    status = run("status", "--porcelain")
    return {
        "commit": commit,
        "branch": branch,
        "dirty": None if status is None else bool(status),
        "note": (
            "Actual git HEAD/working-tree status at execution time. "
            "No commit SHA is hardcoded; P11 remains pending until the "
            "experiment artifacts are committed."
        ),
    }


def _environment_info() -> dict[str, Any]:
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "executable": sys.executable,
        "dependencies": {
            "stepfork": _pkg_version("stepfork"),
            "pydantic": _pkg_version("pydantic"),
            "rich": _pkg_version("rich"),
            "typer": _pkg_version("typer"),
        },
        "random_seed": RANDOM_SEED,
        "random_usage": RANDOM_USAGE,
    }


def _artifact_hashes(prereg_sha256: str) -> dict[str, str | None]:
    return {
        "runner_sha256": _sha256_file(Path(__file__)),
        "naive_comparator_reference_sha256": _sha256_file(NAIVE_COMPARATOR_PATH),
        "preregistration_sha256": prereg_sha256,
        "design_sha256": _sha256_file(DESIGN_PATH) if DESIGN_PATH.exists() else None,
    }


def _expected_outcomes_sha256() -> str:
    payload = json.dumps(
        [{"scenario_id": s, "approach": a, "expected_verdict": v}
         for (s, a), v in sorted(EXPECTED_OUTCOMES.items())],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _write_results(
    units: Sequence[UnitResult],
    out_dir: Path,
    *,
    arms: Sequence[str],
    prereg_sha256: str,
) -> dict[str, Any]:
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    repetition_rows: list[dict[str, Any]] = []
    for unit in units:
        for repetition in unit.repetitions:
            repetition_rows.append(
                {
                    "schema_version": SCHEMA_VERSION,
                    "arm": unit.arm,
                    "scenario_id": unit.scenario_id,
                    "semantic_label": unit.semantic_label,
                    "prereg_ref": unit.prereg_ref,
                    "approach": unit.approach,
                    "repetition": repetition.repetition,
                    "effects_provided": repetition.effects_provided,
                    "expected_verdict": repetition.expected_verdict,
                    "verdict": repetition.verdict,
                    "status": repetition.status,
                    "error_type": repetition.error_type,
                    "error_message": repetition.error_message,
                    "reason": repetition.reason,
                    "diagnostics": repetition.diagnostics,
                "conformance": repetition.conformance,
                    "raw": repetition.raw,
                    "state_assertions": list(repetition.state_assertions),
                    "intermediate_observations": list(
                        repetition.intermediate_observations
                    ),
                    "state_errors": list(repetition.state_errors),
                }
            )
    repetition_rows.sort(
        key=lambda row: (
            row["scenario_id"],
            APPROACHES.index(row["approach"]),
            row["repetition"],
        )
    )
    with (raw_dir / "results.jsonl").open("w", encoding="utf-8") as handle:
        for row in repetition_rows:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")

    unit_rows = [_unit_public_dict(unit) for unit in units]
    unit_rows.sort(
        key=lambda row: (
            row["scenario_id"],
            APPROACHES.index(row["approach"]),
        )
    )
    ok_repetitions = sum(1 for r in repetition_rows if r["status"] == "ok")
    error_repetitions = len(repetition_rows) - ok_repetitions
    invalid_units = sum(1 for u in unit_rows if u["unit_status"] != "ok")
    conform = sum(1 for u in unit_rows if u["conformance"] == "conform")
    mismatch = sum(1 for u in unit_rows if u["conformance"] == "mismatch")
    not_assessable = sum(
        1 for u in unit_rows if u["conformance"] == "not_assessable"
    )
    summary = {
        "schema_version": SCHEMA_VERSION,
        "arm": "both" if len(arms) > 1 else arms[0],
        "arms": list(arms),
        "preregistration": {
            "path": PREREGISTRATION_PATH.relative_to(REPO_ROOT).as_posix(),
            "version": PREREGISTRATION_VERSION,
            "date": PREREGISTRATION_DATE,
            "sha256": prereg_sha256,
            "embedded_expected_outcomes_sha256": _expected_outcomes_sha256(),
        },
        "parameters": {
            "repetitions": REPETITIONS,
            "retries": RETRIES,
            "random_seed": RANDOM_SEED,
            "random_usage": RANDOM_USAGE,
            "approaches": list(APPROACHES),
            "scenario_count": len(SCENARIOS),
            "unit_count": len(units),
            "repetition_count": len(repetition_rows),
        },
        "counts": {
            "ok_repetitions": ok_repetitions,
            "error_repetitions": error_repetitions,
            "invalid_units": invalid_units,
            "conform_units": conform,
            "mismatch_units": mismatch,
            "not_assessable_units": not_assessable,
        },
        "units": unit_rows,
    }
    _write_json(raw_dir / "summary.json", summary)

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "status": "complete",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "arm": "both" if len(arms) > 1 else arms[0],
        "arms": list(arms),
        "parameters": summary["parameters"],
        "counts": summary["counts"],
        "preregistration": {
            "path": PREREGISTRATION_PATH.relative_to(REPO_ROOT).as_posix(),
            "version": PREREGISTRATION_VERSION,
            "date": PREREGISTRATION_DATE,
            "sha256": prereg_sha256,
            "embedded_expected_outcomes_sha256": _expected_outcomes_sha256(),
        },
        "environment": _environment_info(),
        "git": _git_info(),
        "artifact_hashes": _artifact_hashes(prereg_sha256),
        "output_files": {
            "raw_results_jsonl": "raw/results.jsonl",
            "raw_summary_json": "raw/summary.json",
        },
        "notes": [
            "N=5 repetitions measure stability only; they are not independent samples.",
            "The algorithmic arm gives all approaches identical effect declarations.",
            "The practical arm is descriptive: B receives effects; A/C do not.",
            "Failed/invalid observations are recorded and counted, never silently excluded.",
            "No production source changes and no label/preregistration changes were made by the runner.",
        ],
    }
    _write_json(out_dir / "manifest.json", manifest)
    return manifest


def _write_setup_error(out_dir: Path, exc: Exception) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "status": "setup_error",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "error_type": type(exc).__name__,
        "error_message": str(exc),
        "preregistration": {
            "path": PREREGISTRATION_PATH.relative_to(REPO_ROOT).as_posix(),
            "version": PREREGISTRATION_VERSION,
            "date": PREREGISTRATION_DATE,
            "sha256": (
                _sha256_file(PREREGISTRATION_PATH)
                if PREREGISTRATION_PATH.exists()
                else None
            ),
        },
        "notes": [
            "No experimental results were produced.",
            "Fail closed: fix the setup/inputs/metadata and rerun.",
        ],
    }
    _write_json(out_dir / "manifest.json", manifest)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the Stepfork controlled variant study infrastructure. "
            "Default arm: algorithmic (information parity). N=5 repetitions "
            "measure stability only."
        )
    )
    parser.add_argument(
        "--arm",
        choices=("algorithmic", "practical", "both"),
        default="algorithmic",
        help="Information-parity arm (default) or descriptive practical arm.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(RESULTS_DIR),
        help=f"Output directory (default: {RESULTS_DIR}).",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    try:
        if not PREREGISTRATION_PATH.exists():
            raise StudySetupError(f"preregistration not found: {PREREGISTRATION_PATH}")
        prereg_sha256 = _sha256_file(PREREGISTRATION_PATH)
        if prereg_sha256 != PREREGISTRATION_SHA256:
            raise StudySetupError(
                "preregistration SHA-256 mismatch: "
                f"expected {PREREGISTRATION_SHA256}, got {prereg_sha256}; "
                "refusing to run against a changed label artifact"
            )
        scenarios = SCENARIOS
        _validate_scenarios(scenarios)
        arms = (
            ["algorithmic", "practical"]
            if args.arm == "both"
            else [args.arm]
        )
        units: list[UnitResult] = []
        for arm in arms:
            units.extend(_run_arm(scenarios, arm))
        manifest = _write_results(
            units,
            out_dir,
            arms=arms,
            prereg_sha256=prereg_sha256,
        )
        counts = manifest["counts"]
        if (
            counts["error_repetitions"]
            or counts["invalid_units"]
        ):
            print(
                "Study completed with errors/invalid units; see manifest.json "
                "and raw/results.jsonl. Failed observations were recorded, "
                "not silently excluded.",
                file=sys.stderr,
            )
            return 2
        print(
            f"Study run complete: {counts['conform_units']} conform, "
            f"{counts['mismatch_units']} mismatch, "
            f"{counts['not_assessable_units']} not assessable units."
        )
        return 0
    except (StudySetupError, InfrastructureError) as exc:
        _write_setup_error(out_dir, exc)
        print(f"SETUP/INFRASTRUCTURE ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())