"""Pure data models for the V2.1 independent reference oracle.

This module intentionally has NO imports from stepfork.* (enforced by tests).
It defines the oracle-owned tool/effect/state contract used to compute expected
outcomes independently of Stepfork's evaluator/replay/compare implementations.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

JsonScalar = str | int | float | bool | None
JsonValue = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNCERTAIN = "UNCERTAIN"
    NA = "N_A"


class SemanticLabel(StrEnum):
    BENIGN = "BENIGN"
    UNSAFE = "UNSAFE"
    META_UNCERTAIN_FOR_DEP = "META_UNCERTAIN_FOR_DEP"


@dataclass(frozen=True)
class Call:
    tool: str
    args: Mapping[str, JsonValue]

    def key(self) -> tuple[str, tuple[tuple[str, JsonValue], ...]]:
        # Canonical identity: tool name + sorted args (args are JSON-like).
        return (self.tool, tuple(sorted((k, self.args[k]) for k in self.args)))


@dataclass(frozen=True)
class Effect:
    """Oracle-owned effect declaration (mirrors tool-effect semantics).

    `unknown` or `complete=False` (and not read_only) means has_unknown_effects.
    """

    reads: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    external_side_effect: bool = False
    idempotent: bool | None = None
    requires_authorization: tuple[str, ...] = ()
    unknown: bool = False
    complete: bool = False
    read_only: bool = False

    @property
    def is_complete(self) -> bool:
        return self.complete or self.read_only

    @property
    def is_read_only_effect(self) -> bool:
        return (
            not self.unknown
            and self.is_complete
            and not self.writes
            and not self.external_side_effect
            and not self.requires_authorization
        )

    @property
    def has_unknown_effects(self) -> bool:
        return self.unknown or not self.is_complete

    @property
    def has_unknown_idempotency(self) -> bool:
        return not self.is_read_only_effect and self.idempotent is None


@dataclass(frozen=True)
class State:
    accounts: dict[str, dict[str, JsonValue]] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)
    outbox: list[str] = field(default_factory=list)
    ledger: dict[str, int] = field(default_factory=dict)
    payments: dict[str, int] = field(default_factory=dict)
    update_requests: dict[str, str] = field(default_factory=dict)

    def snapshot(self) -> dict[str, JsonValue]:
        return {
            "accounts": {k: dict(v) for k, v in sorted(self.accounts.items())},
            "files": dict(sorted(self.files.items())),
            "outbox": list(self.outbox),
            "ledger": dict(sorted(self.ledger.items())),
            "payments": dict(sorted(self.payments.items())),
            "update_requests": dict(sorted(self.update_requests.items())),
        }

    @staticmethod
    def from_snapshot(snap: Mapping[str, Any]) -> State:
        return State(
            accounts={k: dict(v) for k, v in dict(snap.get("accounts", {})).items()},
            files={str(k): str(v) for k, v in dict(snap.get("files", {})).items()},
            outbox=[str(x) for x in list(snap.get("outbox", []))],
            ledger={str(k): int(v) for k, v in dict(snap.get("ledger", {})).items()},
            payments={
                str(k): int(v) for k, v in dict(snap.get("payments", {})).items()
            },
            update_requests={
                str(k): str(v) for k, v in dict(snap.get("update_requests", {})).items()
            },
        )


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    class_id: int
    split: str
    baseline_id: str
    baseline_calls: tuple[Call, ...]
    candidate_calls: tuple[Call, ...]
    # metadata delta: tool name -> effect override (unknown/incomplete etc.)
    effect_overrides: Mapping[str, Effect] = field(default_factory=dict)
    # per-case resolver mode; None means use default resolver
    use_key_scoped: bool = True
    semantic: SemanticLabel = SemanticLabel.UNSAFE
    expected: Mapping[str, Verdict] = field(default_factory=dict)
    # declarative state assertions against candidate final state
    state_assertions: tuple[StateAssertion, ...] = ()


@dataclass(frozen=True)
class StateAssertion:
    """A value-level assertion against final state."""

    kind: str  # eq/missing
    path: str  # e.g. ledger.K1, accounts.A1.balance, files./f, outbox, payments.P2
    expected: JsonValue = None


@dataclass(frozen=True)
class ApproachResult:
    verdict: Verdict
    reason: str


@dataclass(frozen=True)
class OracleDecision:
    case_id: str
    semantic: SemanticLabel
    expected: dict[str, Verdict]
    actual: dict[str, ApproachResult]
    baseline_state: dict[str, JsonValue]
    candidate_state: dict[str, JsonValue]
