from __future__ import annotations

from research.benchmark.v2.models import Call
from research.benchmark.v2.simulator import simulate


def c(tool: str, **args):  # type: ignore[no-untyped-def]
    return Call(tool, args)


def test_simulate_ledger_insert_dedup_conflict() -> None:
    res = simulate(
        [
            c("ledger_write", key="K1", amount=10),
            c("ledger_write", key="K1", amount=10),
            c("ledger_write", key="K1", amount=99),
        ]
    )
    assert res.state.snapshot()["ledger"] == {"K1": 10}
    assert [r["status"] for r in res.trace] == ["inserted", "deduplicated", "conflict"]


def test_simulate_outbox_appends() -> None:
    res = simulate(
        [
            c("send_email", message="a"),
            c("send_email", message="a"),
        ]
    )
    assert res.state.snapshot()["outbox"] == ["a", "a"]


def test_simulate_payment_dedup() -> None:
    res = simulate(
        [
            c("create_payment", op_id="P1", amount=42),
            c("create_payment", op_id="P1", amount=42),
        ]
    )
    assert res.state.snapshot()["payments"] == {"P1": 42}
    assert [r["status"] for r in res.trace] == ["inserted", "deduplicated"]


def test_simulate_overwrite_file_and_account() -> None:
    res = simulate(
        [
            c("write_file", path="/f", content="v1"),
            c("write_file", path="/f", content="v2"),
            c("write_account", account_id="A1", balance=1, status="active"),
            c("write_account", account_id="A1", balance=2, status="inactive"),
        ]
    )
    snap = res.state.snapshot()
    assert snap["files"] == {"/f": "v2"}
    assert snap["accounts"] == {"A1": {"balance": 2, "status": "inactive"}}


def test_simulate_reads_do_not_mutate_state() -> None:
    res = simulate(
        [
            c("write_account", account_id="A1", balance=100, status="active"),
            c("read_account", account_id="A1"),
            c("read_customer"),
            c("read_invoice"),
            c("get_update_request", request_id="R1"),
        ]
    )
    snap = res.state.snapshot()
    assert snap["accounts"] == {"A1": {"balance": 100, "status": "active"}}
    assert snap["outbox"] == []
    assert snap["ledger"] == {}


def test_simulate_deterministic() -> None:
    calls = [c("ledger_write", key="K1", amount=10), c("send_email", message="m")]
    a = simulate(calls).state.snapshot()
    b = simulate(calls).state.snapshot()
    assert a == b
