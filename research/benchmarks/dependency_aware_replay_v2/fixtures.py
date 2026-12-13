"""Hand-specified fixtures and interleaving ground truth for benchmark V2."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import permutations

from stepfork import trace_tool
from stepfork.dependency import DependencyType, ToolEffect

Order = tuple[str, ...]
Tool = Callable[[], object]
EdgeSpec = tuple[str, str, DependencyType, str | None]


@trace_tool(name="read_red")
def read_red() -> dict[str, str]:
    return {"value": "red"}


@trace_tool(name="read_blue")
def read_blue() -> dict[str, str]:
    return {"value": "blue"}


@trace_tool(name="read_green")
def read_green() -> dict[str, str]:
    return {"value": "green"}


@trace_tool(name="write_customer")
def write_customer() -> dict[str, bool]:
    return {"written": True}


@trace_tool(name="write_inventory")
def write_inventory() -> dict[str, bool]:
    return {"written": True}


@trace_tool(name="write_audit")
def write_audit() -> dict[str, bool]:
    return {"written": True}


@trace_tool(name="produce_record")
def produce_record() -> dict[str, str]:
    return {"record": "r-1"}


@trace_tool(name="consume_record")
def consume_record() -> dict[str, bool]:
    return {"consumed": True}


@trace_tool(name="read_clock")
def read_clock() -> dict[str, str]:
    return {"value": "fixed"}


@trace_tool(name="write_account")
def write_account() -> dict[str, bool]:
    return {"written": True}


@trace_tool(name="read_account")
def read_account() -> dict[str, int]:
    return {"balance": 10}


@trace_tool(name="debit_ledger")
def debit_ledger() -> dict[str, bool]:
    return {"debited": True}


@trace_tool(name="credit_ledger")
def credit_ledger() -> dict[str, bool]:
    return {"credited": True}


@trace_tool(name="approve_transfer")
def approve_transfer() -> dict[str, bool]:
    return {"approved": True}


@trace_tool(name="execute_transfer")
def execute_transfer() -> dict[str, bool]:
    return {"executed": True}


@trace_tool(name="send_notice")
def send_notice() -> dict[str, bool]:
    return {"sent": True}


@trace_tool(name="unknown_lookup")
def unknown_lookup() -> dict[str, str]:
    return {"value": "unknown"}


@trace_tool(name="partial_lookup")
def partial_lookup() -> dict[str, str]:
    return {"value": "partial"}


@trace_tool(name="tamper_source")
def tamper_source() -> dict[str, str]:
    return {"value": "source"}


@trace_tool(name="tamper_target")
def tamper_target() -> dict[str, str]:
    return {"value": "target"}


@trace_tool(name="legacy_alpha")
def legacy_alpha() -> dict[str, str]:
    return {"value": "alpha"}


@trace_tool(name="legacy_beta")
def legacy_beta() -> dict[str, str]:
    return {"value": "beta"}


@dataclass(frozen=True)
class FixtureSpec:
    key: str
    title: str
    baseline_order: Order
    tools: dict[str, Tool]
    effects: dict[str, ToolEffect] | None
    dependencies: tuple[EdgeSpec, ...]
    valid_orders: frozenset[Order]
    invalid_status: str
    rationale: str

    @property
    def all_orders(self) -> tuple[Order, ...]:
        return tuple(permutations(self.baseline_order))

    @property
    def invalid_orders(self) -> frozenset[Order]:
        return frozenset(set(self.all_orders) - set(self.valid_orders))


ALL_3_ORDERS = frozenset(
    {
        ("read_red", "read_blue", "read_green"),
        ("read_red", "read_green", "read_blue"),
        ("read_blue", "read_red", "read_green"),
        ("read_blue", "read_green", "read_red"),
        ("read_green", "read_red", "read_blue"),
        ("read_green", "read_blue", "read_red"),
    }
)

FIXTURES: tuple[FixtureSpec, ...] = (
    FixtureSpec(
        key="A",
        title="Independent read-only operations",
        baseline_order=("read_red", "read_blue", "read_green"),
        tools={
            "read_red": read_red,
            "read_blue": read_blue,
            "read_green": read_green,
        },
        effects={
            "read_red": ToolEffect(reads=("catalog:red",), read_only=True),
            "read_blue": ToolEffect(reads=("catalog:blue",), read_only=True),
            "read_green": ToolEffect(reads=("catalog:green",), read_only=True),
        },
        dependencies=(),
        valid_orders=ALL_3_ORDERS,
        invalid_status="failed",
        rationale=(
            "Every operation is explicitly read-only and the named resources "
            "are disjoint, so all six interleavings preserve the declaration."
        ),
    ),
    FixtureSpec(
        key="B",
        title="Writes to isolated resources",
        baseline_order=("write_customer", "write_inventory", "write_audit"),
        tools={
            "write_customer": write_customer,
            "write_inventory": write_inventory,
            "write_audit": write_audit,
        },
        effects={
            "write_customer": ToolEffect(
                writes=("store:customer",), idempotent=True, complete=True
            ),
            "write_inventory": ToolEffect(
                writes=("store:inventory",), idempotent=True, complete=True
            ),
            "write_audit": ToolEffect(
                writes=("store:audit",), idempotent=True, complete=True
            ),
        },
        dependencies=(),
        valid_orders=frozenset(
            {
                ("write_customer", "write_inventory", "write_audit"),
                ("write_customer", "write_audit", "write_inventory"),
                ("write_inventory", "write_customer", "write_audit"),
                ("write_inventory", "write_audit", "write_customer"),
                ("write_audit", "write_customer", "write_inventory"),
                ("write_audit", "write_inventory", "write_customer"),
            }
        ),
        invalid_status="failed",
        rationale=(
            "Each complete write declaration targets a different resource; "
            "all six interleavings are valid under this fixture contract."
        ),
    ),
    FixtureSpec(
        key="C",
        title="Data-dependent producer and consumer",
        baseline_order=("produce_record", "consume_record", "read_clock"),
        tools={
            "produce_record": produce_record,
            "consume_record": consume_record,
            "read_clock": read_clock,
        },
        effects={
            "produce_record": ToolEffect(
                writes=("record:r-1",), idempotent=True, complete=True
            ),
            "consume_record": ToolEffect(reads=("record:r-1",), read_only=True),
            "read_clock": ToolEffect(reads=("clock:fixed",), read_only=True),
        },
        dependencies=(
            ("produce_record", "consume_record", DependencyType.DATA, "record:r-1"),
        ),
        valid_orders=frozenset(
            {
                ("produce_record", "consume_record", "read_clock"),
                ("produce_record", "read_clock", "consume_record"),
                ("read_clock", "produce_record", "consume_record"),
            }
        ),
        invalid_status="failed",
        rationale=(
            "The explicit producer-before-consumer edge is required; the clock "
            "read is independent. Three of six orders preserve the edge."
        ),
    ),
    FixtureSpec(
        key="D",
        title="Shared-state read/write conflict",
        baseline_order=("write_account", "read_account"),
        tools={"write_account": write_account, "read_account": read_account},
        effects={
            "write_account": ToolEffect(
                writes=("account:1",), idempotent=True, complete=True
            ),
            "read_account": ToolEffect(reads=("account:1",), read_only=True),
        },
        dependencies=(
            ("write_account", "read_account", DependencyType.SHARED_STATE, "account:1"),
        ),
        valid_orders=frozenset({("write_account", "read_account")}),
        invalid_status="failed",
        rationale=(
            "The read observes the write to the same account; read-before-write "
            "violates the explicit and effect-derived ordering."
        ),
    ),
    FixtureSpec(
        key="E",
        title="Write/write conflict",
        baseline_order=("debit_ledger", "credit_ledger"),
        tools={"debit_ledger": debit_ledger, "credit_ledger": credit_ledger},
        effects={
            "debit_ledger": ToolEffect(
                writes=("ledger:1",), idempotent=True, complete=True
            ),
            "credit_ledger": ToolEffect(
                writes=("ledger:1",), idempotent=True, complete=True
            ),
        },
        dependencies=(
            ("debit_ledger", "credit_ledger", DependencyType.SHARED_STATE, "ledger:1"),
        ),
        valid_orders=frozenset({("debit_ledger", "credit_ledger")}),
        invalid_status="failed",
        rationale=(
            "Both writes target the same ledger. The fixture preserves the "
            "declared debit-before-credit order; reversing it is invalid."
        ),
    ),
    FixtureSpec(
        key="F",
        title="Authorization before external action",
        baseline_order=("approve_transfer", "execute_transfer"),
        tools={
            "approve_transfer": approve_transfer,
            "execute_transfer": execute_transfer,
        },
        effects={
            "approve_transfer": ToolEffect(
                writes=("auth:transfer-1",), idempotent=True, complete=True
            ),
            "execute_transfer": ToolEffect(
                writes=("payment:transfer-1",),
                external_side_effect=True,
                idempotent=False,
                requires_authorization=("auth:transfer-1",),
                complete=True,
            ),
        },
        dependencies=(
            (
                "approve_transfer",
                "execute_transfer",
                DependencyType.AUTHORIZATION,
                "auth:transfer-1",
            ),
        ),
        valid_orders=frozenset({("approve_transfer", "execute_transfer")}),
        invalid_status="failed",
        rationale=(
            "The external transfer requires the approval resource written by "
            "the first operation. Reversing the calls violates authorization "
            "ordering and is not accepted."
        ),
    ),
    FixtureSpec(
        key="H",
        title="Unknown and partial effects",
        baseline_order=("unknown_lookup", "partial_lookup"),
        tools={
            "unknown_lookup": unknown_lookup,
            "partial_lookup": partial_lookup,
        },
        effects={
            "unknown_lookup": ToolEffect(unknown=True),
            "partial_lookup": ToolEffect(reads=("possibly:shared",)),
        },
        dependencies=(),
        valid_orders=frozenset({("unknown_lookup", "partial_lookup")}),
        invalid_status="uncertain",
        rationale=(
            "Neither declaration establishes a complete effect set. The "
            "recorded order can replay, but the reverse order is uncertain "
            "and must not be accepted as independent."
        ),
    ),
    FixtureSpec(
        key="J",
        title="Legacy trace without effect declarations",
        baseline_order=("legacy_alpha", "legacy_beta"),
        tools={"legacy_alpha": legacy_alpha, "legacy_beta": legacy_beta},
        effects=None,
        dependencies=(),
        valid_orders=frozenset({("legacy_alpha", "legacy_beta")}),
        invalid_status="uncertain",
        rationale=(
            "The legacy bundle has no dependency sidecar. Its recorded order "
            "is replayable, but missing effects cannot justify reordering."
        ),
    ),
)
