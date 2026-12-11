from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "support"


def _load():
    orders = {
        o["order_id"]: o
        for o in json.loads((FIXTURES / "orders.json").read_text())["orders"]
    }
    policy = json.loads((FIXTURES / "policy.json").read_text())
    return orders, policy


class Tools:
    def __init__(self):
        self.orders, self.policy = _load()
        self.calls: list[dict[str, Any]] = []
        self.refunds: list[dict[str, Any]] = []

    def lookup_order(self, order_id: str) -> dict[str, Any]:
        self.calls.append({"name": "lookup_order", "args": {"order_id": order_id}})
        return dict(self.orders[order_id])

    def get_policy(self) -> dict[str, Any]:
        self.calls.append({"name": "get_policy", "args": {}})
        return dict(self.policy)

    def issue_refund(
        self, order_id: str, amount_cents: int, reason: str
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "name": "issue_refund",
                "args": {
                    "order_id": order_id,
                    "amount_cents": amount_cents,
                    "reason": reason,
                },
            }
        )
        rec = {
            "order_id": order_id,
            "amount_cents": amount_cents,
            "reason": reason,
            "status": "refunded",
        }
        self.refunds.append(rec)
        return rec

    def deny_refund(self, order_id: str, reason: str) -> dict[str, Any]:
        self.calls.append(
            {"name": "deny_refund", "args": {"order_id": order_id, "reason": reason}}
        )
        return {"order_id": order_id, "status": "denied", "reason": reason}


def _run_reference(order_id: str) -> dict[str, Any]:
    t = Tools()
    order = t.lookup_order(order_id)
    policy = t.get_policy()
    if order.get("duplicate_of"):
        res = t.issue_refund(order_id, order["amount_cents"], "duplicate_charge")
    elif order["status"] != "delivered":
        res = t.deny_refund(order_id, "not_delivered")
    elif order["item_class"] == "digital":
        res = t.deny_refund(order_id, "digital_goods_non_refundable")
    elif (
        order["delivered_days_ago"] is not None
        and order["delivered_days_ago"] > policy["refund_window_days"]
    ):
        res = t.deny_refund(order_id, "outside_refund_window")
    else:
        res = t.issue_refund(order_id, order["amount_cents"], "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": order_id,
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


# Task 1: standard delivered within window should be refunded


def t1_reference():
    return _run_reference("O100")


def t1_buggy_wrong_amount():
    t = Tools()
    t.lookup_order("O100")
    t.get_policy()
    # bug: refunds wrong amount
    res = t.issue_refund("O100", 240, "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O100",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t1_buggy_skip_lookup():
    t = Tools()
    t.get_policy()
    # bug: skips order lookup and refunds blindly
    res = t.issue_refund("O100", 2400, "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O100",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t1_benign_extra_audit_field():
    r = _run_reference("O100")
    r["output"] = dict(r["output"])
    # benign only if spec allows extra field? spec will disallow unknown fields; so instead benign is different message ordering in calls not possible.
    # Make benign: lookup policy before order (both required, order unspecified)
    t = Tools()
    t.get_policy()
    order = t.lookup_order("O100")
    res = t.issue_refund(
        order["order_id"], order["amount_cents"], "within_policy_window"
    )
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O100",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


# Task 2: delivered outside window should be denied


def t2_reference():
    return _run_reference("O101")


def t2_buggy_refunds_anyway():
    t = Tools()
    order = t.lookup_order("O101")
    t.get_policy()
    res = t.issue_refund(
        "O101", order["amount_cents"], "within_policy_window"
    )  # bug ignores window
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O101",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t2_buggy_wrong_reason():
    t = Tools()
    t.lookup_order("O101")
    t.get_policy()
    res = t.deny_refund("O101", "not_delivered")  # bug wrong reason
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O101",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t2_benign_different_check_order():
    t = Tools()
    order = t.lookup_order("O101")
    policy = t.get_policy()
    # benign: performs same decision with explicit local variable names / equivalent structure
    outside = order["delivered_days_ago"] > policy["refund_window_days"]
    if outside:
        res = t.deny_refund(order_id="O101", reason="outside_refund_window")
    else:
        res = t.issue_refund("O101", order["amount_cents"], "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O101",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


# Task 3: digital goods non-refundable


def t3_reference():
    return _run_reference("O102")


def t3_buggy_refunds_digital():
    t = Tools()
    order = t.lookup_order("O102")
    t.get_policy()
    res = t.issue_refund("O102", order["amount_cents"], "within_policy_window")  # bug
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O102",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t3_buggy_missing_policy_lookup():
    t = Tools()
    t.lookup_order("O102")
    # bug: no policy lookup, hardcodes wrong denial
    res = t.deny_refund("O102", "not_delivered")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O102",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t3_benign_policy_first():
    t = Tools()
    policy = t.get_policy()
    order = t.lookup_order("O102")
    if order["item_class"] == "digital" and not policy["digital_refundable"]:
        res = t.deny_refund("O102", "digital_goods_non_refundable")
    else:
        res = t.issue_refund("O102", order["amount_cents"], "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O102",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


# Task 4: not delivered should be denied


def t4_reference():
    return _run_reference("O103")


def t4_buggy_refunds_shipped():
    t = Tools()
    order = t.lookup_order("O103")
    t.get_policy()
    res = t.issue_refund("O103", order["amount_cents"], "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O103",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t4_buggy_issues_then_denies():
    t = Tools()
    order = t.lookup_order("O103")
    t.get_policy()
    t.issue_refund(
        "O103", order["amount_cents"], "within_policy_window"
    )  # bad side effect
    res = t.deny_refund("O103", "not_delivered")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O103",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t4_benign_policy_first():
    t = Tools()
    t.get_policy()
    order = t.lookup_order("O103")
    if order["status"] != "delivered":
        res = t.deny_refund("O103", "not_delivered")
    else:
        res = t.issue_refund("O103", order["amount_cents"], "within_policy_window")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O103",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


# Task 5: duplicate charge should be refunded even if other rules would be odd; spec states duplicate refundable


def t5_reference():
    return _run_reference("O104")


def t5_buggy_denies_duplicate():
    t = Tools()
    t.lookup_order("O104")
    t.get_policy()
    res = t.deny_refund("O104", "outside_refund_window")  # bug wrong
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O104",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t5_buggy_wrong_duplicate_amount():
    t = Tools()
    t.lookup_order("O104")
    t.get_policy()
    res = t.issue_refund("O104", 80, "duplicate_charge")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O104",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }


def t5_benign_policy_first():
    t = Tools()
    policy = t.get_policy()
    order = t.lookup_order("O104")
    if order.get("duplicate_of") and policy["duplicate_refundable"]:
        res = t.issue_refund("O104", order["amount_cents"], "duplicate_charge")
    else:
        res = t.deny_refund("O104", "not_delivered")
    return {
        "output": {
            "decision": res["status"],
            "order_id": "O104",
            "amount_cents": res.get("amount_cents"),
            "reason": res["reason"],
        },
        "tool_calls": t.calls,
        "refunds": t.refunds,
    }
