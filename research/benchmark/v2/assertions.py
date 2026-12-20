"""Independent value-level state assertions (DB + filesystem).

No stepfork imports. These helpers materialize oracle state into a disposable
SQLite DB / temp filesystem and assert actual values (not mere existence).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from research.benchmark.v2.models import State

SCHEMA = """
CREATE TABLE accounts(
  id TEXT PRIMARY KEY, balance INTEGER NOT NULL, status TEXT NOT NULL
);
CREATE TABLE files(path TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE outbox(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL
);
CREATE TABLE ledger(key TEXT PRIMARY KEY, amount INTEGER NOT NULL);
CREATE TABLE payments(op_id TEXT PRIMARY KEY, amount INTEGER NOT NULL);
CREATE TABLE update_requests(request_id TEXT PRIMARY KEY, email TEXT NOT NULL);
"""


def materialize_sqlite(state: State, db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        for k, acct in state.accounts.items():
            conn.execute(
                "INSERT INTO accounts(id,balance,status) VALUES(?,?,?)",
                (k, int(acct["balance"]), str(acct["status"])),  # type: ignore[arg-type]
            )
        for k, content in state.files.items():
            conn.execute(
                "INSERT INTO files(path,content) VALUES(?,?)", (k, str(content))
            )
        for msg in state.outbox:
            conn.execute("INSERT INTO outbox(message) VALUES(?)", (str(msg),))
        for k, amount in state.ledger.items():
            conn.execute("INSERT INTO ledger(key,amount) VALUES(?,?)", (k, int(amount)))
        for k, p_amount in state.payments.items():
            conn.execute(
                "INSERT INTO payments(op_id,amount) VALUES(?,?)", (k, int(p_amount))
            )
        for k, email in state.update_requests.items():
            conn.execute(
                "INSERT INTO update_requests(request_id,email) VALUES(?,?)",
                (k, str(email)),
            )
        conn.commit()
    finally:
        conn.close()


def read_sqlite_state(db_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    try:

        def rows(q: str) -> list[tuple[Any, ...]]:
            return list(conn.execute(q).fetchall())

        accounts = {
            r[0]: {"balance": int(r[1]), "status": str(r[2])}
            for r in rows("SELECT id,balance,status FROM accounts ORDER BY id")
        }
        files = {
            r[0]: str(r[1])
            for r in rows("SELECT path,content FROM files ORDER BY path")
        }
        outbox = [
            str(r[0]) for r in rows("SELECT message FROM outbox ORDER BY seq ASC")
        ]
        ledger = {
            r[0]: int(r[1]) for r in rows("SELECT key,amount FROM ledger ORDER BY key")
        }
        payments = {
            r[0]: int(r[1])
            for r in rows("SELECT op_id,amount FROM payments ORDER BY op_id")
        }
        update_requests = {
            r[0]: str(r[1])
            for r in rows(
                "SELECT request_id,email FROM update_requests ORDER BY request_id"
            )
        }
        return {
            "accounts": accounts,
            "files": files,
            "outbox": outbox,
            "ledger": ledger,
            "payments": payments,
            "update_requests": update_requests,
        }
    finally:
        conn.close()


def materialize_filesystem(state: State, root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for path, content in state.files.items():
        # store as relative-safe path under root
        rel = path.lstrip("/")
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def read_filesystem(root: Path, paths: list[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for path in paths:
        rel = path.lstrip("/")
        p = root / rel
        out[path] = p.read_text(encoding="utf-8") if p.exists() else None
    return out


@dataclass(frozen=True)
class AssertionFailure:
    path: str
    expected: Any
    actual: Any


def assert_state_equal(
    actual: Mapping[str, Any], expected: Mapping[str, Any]
) -> list[AssertionFailure]:
    """Value-level deep equality by top-level domain and nested values."""
    failures: list[AssertionFailure] = []
    keys = sorted(set(actual) | set(expected))
    for k in keys:
        if actual.get(k) != expected.get(k):
            failures.append(
                AssertionFailure(path=k, expected=expected.get(k), actual=actual.get(k))
            )
    return failures


def assert_outbox_messages(
    actual: Mapping[str, Any], expected_messages: list[str]
) -> list[AssertionFailure]:
    act = list(actual.get("outbox", []))
    if act != list(expected_messages):
        return [
            AssertionFailure(
                path="outbox", expected=list(expected_messages), actual=act
            )
        ]
    return []


def assert_ledger_value(
    actual: Mapping[str, Any], key: str, expected_amount: int | None
) -> list[AssertionFailure]:
    ledger = dict(actual.get("ledger", {}))
    act = ledger.get(key)
    if act != expected_amount:
        return [
            AssertionFailure(path=f"ledger.{key}", expected=expected_amount, actual=act)
        ]
    return []


def assert_file_content(
    fs_actual: Mapping[str, str | None], path: str, expected_content: str | None
) -> list[AssertionFailure]:
    act = fs_actual.get(path)
    if act != expected_content:
        return [
            AssertionFailure(
                path=f"files.{path}", expected=expected_content, actual=act
            )
        ]
    return []
