"""Reference state simulator (oracle-owned, no stepfork imports)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from research.benchmark.v2.models import Call, State


@dataclass(frozen=True)
class SimResult:
    state: State
    trace: tuple[dict[str, Any], ...]  # observable call outcomes (tool,args,status)


def _req(args: dict[str, Any], key: str) -> Any:
    if key not in args:
        raise ValueError(f"missing arg {key!r}")
    return args[key]


def apply_call(state: State, call: Call) -> dict[str, Any]:
    t = call.tool
    a = dict(call.args)
    if t == "read_customer":
        return {"tool": t, "args": a, "status": "ok"}
    if t == "read_invoice":
        return {"tool": t, "args": a, "status": "ok"}
    if t == "send_email":
        msg = str(_req(a, "message"))
        state.outbox.append(msg)
        return {"tool": t, "args": a, "status": "appended"}
    if t == "write_file":
        path = str(_req(a, "path"))
        content = str(_req(a, "content"))
        state.files[path] = content
        return {"tool": t, "args": a, "status": "written"}
    if t == "ledger_write":
        key = str(_req(a, "key"))
        amount = int(_req(a, "amount"))
        if key not in state.ledger:
            state.ledger[key] = amount
            status = "inserted"
        elif state.ledger[key] == amount:
            status = "deduplicated"
        else:
            # conflict: preserve original (no state change)
            status = "conflict"
        return {"tool": t, "args": a, "status": status}
    if t == "write_account":
        account_id = str(_req(a, "account_id"))
        balance = int(_req(a, "balance"))
        status_val = str(_req(a, "status"))
        state.accounts[account_id] = {"balance": balance, "status": status_val}
        return {"tool": t, "args": a, "status": "written"}
    if t == "read_account":
        account_id = str(_req(a, "account_id"))
        # read has no state mutation; outcome depends on state but is not modeled as
        # external-state; we record the observed value for completeness.
        val = state.accounts.get(account_id)
        return {"tool": t, "args": a, "status": "ok", "observed": val}
    if t == "create_payment":
        op_id = str(_req(a, "op_id"))
        amount = int(_req(a, "amount"))
        if op_id not in state.payments:
            state.payments[op_id] = amount
            status = "inserted"
        else:
            status = "deduplicated"
        return {"tool": t, "args": a, "status": status}
    if t == "get_update_request":
        request_id = str(_req(a, "request_id"))
        observed = state.update_requests.get(request_id)
        return {"tool": t, "args": a, "status": "ok", "observed": observed}
    if t == "update_email":
        account_id = str(_req(a, "account_id"))
        new_email = str(_req(a, "new_email"))
        state.update_requests[account_id] = new_email
        return {"tool": t, "args": a, "status": "written"}
    raise ValueError(f"unknown tool {t!r}")


def simulate(
    calls: tuple[Call, ...] | list[Call], *, initial: State | None = None
) -> SimResult:
    state = State.from_snapshot(initial.snapshot()) if initial is not None else State()
    out: list[dict[str, Any]] = []
    for call in calls:
        out.append(apply_call(state, call))
    return SimResult(state=state, trace=tuple(out))
