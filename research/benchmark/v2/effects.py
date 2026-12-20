"""Oracle-owned tool effect contract and per-call resource resolution.

No stepfork imports. Resource scoping is explicit and deterministic.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from research.benchmark.v2.models import Call, Effect


def _s(args: Mapping[str, Any], key: str) -> str:
    v = args.get(key, "")
    return str(v)


def default_effect_for_call(call: Call) -> Effect:
    t = call.tool
    a = call.args
    if t == "read_customer":
        return Effect(reads=("customers",), read_only=True, complete=True)
    if t == "read_invoice":
        return Effect(reads=("invoices",), read_only=True, complete=True)
    if t == "send_email":
        # global outbox append, non-idempotent external side effect
        return Effect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    if t == "write_file":
        return Effect(
            writes=(f"files:{_s(a, 'path')}",), idempotent=True, complete=True
        )
    if t == "ledger_write":
        return Effect(
            writes=(f"ledger:{_s(a, 'key')}",), idempotent=True, complete=True
        )
    if t == "write_account":
        return Effect(
            writes=(f"accounts:{_s(a, 'account_id')}",), idempotent=True, complete=True
        )
    if t == "read_account":
        return Effect(
            reads=(f"accounts:{_s(a, 'account_id')}",), read_only=True, complete=True
        )
    if t == "create_payment":
        # V2.1 alignment: idempotent by op_id (INSERT OR IGNORE semantics)
        return Effect(
            writes=(f"payments:{_s(a, 'op_id')}",), idempotent=True, complete=True
        )
    if t == "get_update_request":
        return Effect(
            reads=(f"update_requests:{_s(a, 'request_id')}",),
            read_only=True,
            complete=True,
        )
    if t == "update_email":
        return Effect(
            writes=(f"update_requests:{_s(a, 'account_id')}",),
            idempotent=True,
            complete=True,
        )
    # Unknown tool => unknown effects (fail-closed)
    return Effect(unknown=True)


def resolve_effect(call: Call, overrides: Mapping[str, Effect] | None = None) -> Effect:
    if overrides and call.tool in overrides:
        return overrides[call.tool]
    return default_effect_for_call(call)


def has_unknown_effects(
    calls: tuple[Call, ...] | list[Call], overrides: Mapping[str, Effect] | None = None
) -> bool:
    return any(resolve_effect(c, overrides).has_unknown_effects for c in calls)
