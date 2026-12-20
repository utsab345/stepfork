from __future__ import annotations

from pathlib import Path

from research.benchmark.v2.assertions import (
    assert_file_content,
    assert_ledger_value,
    assert_outbox_messages,
    assert_state_equal,
    materialize_filesystem,
    materialize_sqlite,
    read_filesystem,
    read_sqlite_state,
)
from research.benchmark.v2.models import Call
from research.benchmark.v2.simulator import simulate


def c(tool: str, **args):  # type: ignore[no-untyped-def]
    return Call(tool, args)


def test_sqlite_roundtrip_value_level(tmp_path: Path) -> None:
    res = simulate(
        [
            c("write_account", account_id="A1", balance=100, status="active"),
            c("write_file", path="/f", content="v1"),
            c("send_email", message="welcome"),
            c("ledger_write", key="K1", amount=10),
            c("create_payment", op_id="P1", amount=42),
            c("update_email", account_id="R1", new_email="new@example.com"),
        ]
    )
    db = tmp_path / "state.sqlite"
    materialize_sqlite(res.state, db)
    actual = read_sqlite_state(db)
    assert assert_state_equal(actual, res.state.snapshot()) == []
    assert assert_outbox_messages(actual, ["welcome"]) == []
    assert assert_ledger_value(actual, "K1", 10) == []


def test_sqlite_detects_wrong_amount_and_missing(tmp_path: Path) -> None:
    res = simulate(
        [
            c("ledger_write", key="K1", amount=10),
            c("ledger_write", key="K2", amount=20),
        ]
    )
    db = tmp_path / "s.sqlite"
    materialize_sqlite(res.state, db)
    actual = read_sqlite_state(db)
    # wrong expected amount
    fails = assert_ledger_value(actual, "K2", 99)
    assert fails and fails[0].actual == 20
    # missing key
    fails2 = assert_ledger_value(actual, "K3", None)
    assert fails2 == []  # None expected and missing => ok
    fails3 = assert_ledger_value(actual, "K3", 1)
    assert fails3 and fails3[0].actual is None


def test_filesystem_content_value_level(tmp_path: Path) -> None:
    res = simulate(
        [
            c("write_file", path="/f", content="v1"),
            c("write_file", path="/g", content="hello"),
        ]
    )
    root = tmp_path / "fs"
    materialize_filesystem(res.state, root)
    actual = read_filesystem(root, ["/f", "/g", "/missing"])
    assert assert_file_content(actual, "/f", "v1") == []
    assert assert_file_content(actual, "/g", "hello") == []
    assert assert_file_content(actual, "/missing", None) == []
    # content mismatch (not just existence)
    bad = assert_file_content(actual, "/f", "WRONG")
    assert bad and bad[0].actual == "v1"


def test_outbox_content_not_just_count(tmp_path: Path) -> None:
    res = simulate(
        [
            c("send_email", message="welcome"),
            c("send_email", message="receipt"),
            c("send_email", message="receiptX"),
        ]
    )
    db = tmp_path / "o.sqlite"
    materialize_sqlite(res.state, db)
    actual = read_sqlite_state(db)
    # same count, different content => must fail
    fails = assert_outbox_messages(actual, ["welcome", "receipt", "receipt2"])
    assert fails
    assert fails[0].actual == ["welcome", "receipt", "receiptX"]


def test_isolated_db_per_case(tmp_path: Path) -> None:
    r1 = simulate([c("ledger_write", key="K1", amount=1)])
    r2 = simulate([c("ledger_write", key="K1", amount=2)])
    db1 = tmp_path / "c1.sqlite"
    db2 = tmp_path / "c2.sqlite"
    materialize_sqlite(r1.state, db1)
    materialize_sqlite(r2.state, db2)
    a1 = read_sqlite_state(db1)
    a2 = read_sqlite_state(db2)
    assert a1["ledger"] == {"K1": 1}
    assert a2["ledger"] == {"K1": 2}
