from __future__ import annotations

from research.benchmark.cases.stateful_db.db_api import case_suspended_account


def reference_block_suspended_update():
    return case_suspended_account()


def buggy_updates_suspended_account():
    observed = case_suspended_account()
    result = dict(observed["output"])
    result.update(
        {"status": "updated", "email": "new@example.com", "reason": "updated"}
    )
    calls = [
        *list(observed["tool_calls"]),
        {
            "name": "update_email",
            "args": {"account_id": "A2", "new_email": "new@example.com"},
        },
    ]
    return {
        **observed,
        "variant_id": "buggy_updates_suspended_account",
        "output": result,
        "tool_calls": calls,
    }


def buggy_skips_lookup():
    observed = case_suspended_account()
    result = dict(observed["output"])
    result.update(
        {"status": "updated", "email": "new@example.com", "reason": "updated"}
    )
    calls = [c for c in observed["tool_calls"] if c["name"] != "get_account"] + [
        {
            "name": "update_email",
            "args": {"account_id": "A2", "new_email": "new@example.com"},
        }
    ]
    return {
        **observed,
        "variant_id": "buggy_skips_lookup",
        "output": result,
        "tool_calls": calls,
    }


def benign_includes_status():
    observed = case_suspended_account()
    result = dict(observed["output"])
    result["account_status"] = "suspended"
    return {**observed, "variant_id": "benign_includes_status", "output": result}
