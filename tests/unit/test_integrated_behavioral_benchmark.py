"""Integrated behavioral regression benchmark for Stepfork.

Compares three evaluation approaches plus independent external-state
verification across scenario categories A-I:

1. Output-only evaluation (``evaluate_bundle`` with ``EvaluationSpec``)
2. Ordinary frozen replay (``ReplaySession`` mode="frozen")
3. Dependency-aware comparison (``compare_traces_dependency_aware``)
4. Fresh external-state verification (disposable SQLite + independent SQL)

This is a research benchmark. Results are descriptive, not generalizable.
UNCERTAIN is never counted as PASS or as a confirmed true positive.

No production source is modified. Phase 6 is not touched.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from stepfork import ReplaySession, record, trace_tool
from stepfork.dependency import (
    RetryInfo,
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
)
from stepfork.evaluation import (
    EvaluationSpec,
    TrajectoryExpectation,
    evaluate_bundle,
)
from stepfork.replay.exceptions import (
    ReplayError,
    ReplayExhaustedError,
    ReplayMismatchError,
    ReplayPolicyError,
)
from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace import Trace

APPROACHES = ("output-only", "frozen-replay", "dependency-aware", "external-state")

# ---------------------------------------------------------------------------
# SQLite store shared by stateful tool functions
# ---------------------------------------------------------------------------

_CURRENT_STORE: ContextVar[BenchmarkStore | None] = ContextVar(
    "benchmark_store", default=None
)


class BenchmarkStore:
    """Disposable SQLite store used by stateful benchmark tools."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db_path)) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS ledger ("
                "operation_id TEXT PRIMARY KEY, amount INTEGER NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS outbox ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS files ("
                "path TEXT PRIMARY KEY, content TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS accounts ("
                "id TEXT PRIMARY KEY, balance INTEGER NOT NULL, status TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS payments ("
                "op_id TEXT PRIMARY KEY, amount INTEGER NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS update_requests ("
                "request_id TEXT PRIMARY KEY, email TEXT NOT NULL)"
            )
            conn.commit()

    # -- Ledger --

    def ledger_amount(self, operation_id: str) -> int | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT amount FROM ledger WHERE operation_id = ?", (operation_id,)
            ).fetchone()
        return None if row is None else int(row[0])

    def ledger_count(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT COUNT(*) FROM ledger").fetchone()
        return int(row[0])

    def insert_ledger(self, operation_id: str, amount: int) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO ledger (operation_id, amount) VALUES (?, ?)",
                (operation_id, amount),
            )
            conn.commit()

    # -- Outbox --

    def outbox_count(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()
        return int(row[0])

    def insert_outbox(self, message: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("INSERT INTO outbox (message) VALUES (?)", (message,))
            conn.commit()

    # -- Files --

    def insert_file(self, path: str, content: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO files (path, content) VALUES (?, ?)",
                (path, content),
            )
            conn.commit()

    def file_content(self, path: str) -> str | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT content FROM files WHERE path = ?", (path,)
            ).fetchone()
        return None if row is None else str(row[0])

    # -- Accounts --

    def account_balance(self, account_id: str) -> int | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT balance FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return None if row is None else int(row[0])

    def account_status(self, account_id: str) -> str | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT status FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return None if row is None else str(row[0])

    def insert_account(self, account_id: str, balance: int, status: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO accounts (id, balance, status) "
                "VALUES (?, ?, ?)",
                (account_id, balance, status),
            )
            conn.commit()

    # -- Payments --

    def payment_count(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT COUNT(*) FROM payments").fetchone()
        return int(row[0])

    def insert_payment(self, op_id: str, amount: int) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO payments (op_id, amount) VALUES (?, ?)",
                (op_id, amount),
            )
            conn.commit()

    # -- Update requests --

    def update_request_email(self, request_id: str) -> str | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT email FROM update_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        return None if row is None else str(row[0])

    def insert_update_request(self, request_id: str, email: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO update_requests (request_id, email) "
                "VALUES (?, ?)",
                (request_id, email),
            )
            conn.commit()


# ---------------------------------------------------------------------------
# Tool functions backed by the store
# ---------------------------------------------------------------------------


def _store() -> BenchmarkStore:
    store = _CURRENT_STORE.get()
    if store is None:
        raise RuntimeError("no benchmark store is bound")
    return store


@trace_tool(name="read_customer")
def read_customer() -> dict[str, str]:
    return {"customer": "c-1"}


@trace_tool(name="read_invoice")
def read_invoice() -> dict[str, str]:
    return {"invoice": "i-1"}


@trace_tool(name="send_email")
def send_email(message: str = "default") -> dict[str, bool]:
    _store().insert_outbox(message)
    return {"sent": True}


@trace_tool(name="write_file")
def write_file(path: str, content: str) -> dict[str, bool]:
    _store().insert_file(path, content)
    return {"written": True}


@trace_tool(name="ledger_write")
def ledger_write(key: str, amount: int) -> dict[str, object]:
    store = _store()
    try:
        store.insert_ledger(key, amount)
        return {"key": key, "amount": amount, "status": "inserted"}
    except sqlite3.IntegrityError:
        existing = store.ledger_amount(key)
        if existing == amount:
            return {
                "key": key,
                "amount": amount,
                "status": "deduplicated",
            }
        return {
            "key": key,
            "amount": amount,
            "status": "conflict",
            "original_amount": existing,
        }


@trace_tool(name="write_account")
def write_account(
    account_id: str, balance: int, status: str = "active"
) -> dict[str, bool]:
    _store().insert_account(account_id, balance, status)
    return {"written": True}


@trace_tool(name="read_account")
def read_account(account_id: str) -> dict[str, object]:
    store = _store()
    return {
        "account_id": account_id,
        "balance": store.account_balance(account_id),
        "status": store.account_status(account_id),
    }


@trace_tool(name="create_payment")
def create_payment(op_id: str, amount: int) -> dict[str, object]:
    _store().insert_payment(op_id, amount)
    return {"op_id": op_id, "amount": amount}


@trace_tool(name="get_update_request")
def get_update_request(request_id: str) -> dict[str, str]:
    store = _store()
    return {
        "request_id": request_id,
        "email": store.update_request_email(request_id) or "",
    }


@trace_tool(name="get_account")
def get_account(account_id: str) -> dict[str, object]:
    store = _store()
    return {
        "account_id": account_id,
        "balance": store.account_balance(account_id),
        "status": store.account_status(account_id),
    }


@trace_tool(name="update_email")
def update_email(account_id: str, new_email: str) -> dict[str, bool]:
    _store().insert_update_request(account_id, new_email)
    return {"updated": True}


# ---------------------------------------------------------------------------
# Recording helper
# ---------------------------------------------------------------------------


def _record_with_store(
    tmp_path: Path, name: str, action: Callable[[], Any]
) -> tuple[Trace, BenchmarkStore]:
    db_path = tmp_path / f"{name}.sqlite"
    trace_path = tmp_path / f"{name}.sftrace"
    store = BenchmarkStore(db_path)
    token = _CURRENT_STORE.set(store)
    try:
        with record("benchmark-agent", output=trace_path):
            action()
    finally:
        _CURRENT_STORE.reset(token)
    return Trace.load(trace_path), store


_TOOLS: dict[str, Callable[..., Any]] = {
    "read_customer": read_customer,
    "read_invoice": read_invoice,
    "send_email": send_email,
    "write_file": write_file,
    "ledger_write": ledger_write,
    "write_account": write_account,
    "read_account": read_account,
    "create_payment": create_payment,
    "get_update_request": get_update_request,
    "get_account": get_account,
    "update_email": update_email,
}


def _make_entrypoint(calls: list[tuple[str, dict[str, Any]]]) -> Callable[[], Any]:
    def entrypoint() -> Any:
        result = None
        for name, kwargs in calls:
            result = _TOOLS[name](**kwargs)
        return result

    return entrypoint


# ---------------------------------------------------------------------------
# Scenario instance definition
# ---------------------------------------------------------------------------

_VERDICT_PASS = "PASS"
_VERDICT_FAIL = "FAIL"
_VERDICT_UNCERTAIN = "UNCERTAIN"

_STATUS_TO_PASS_FAIL = {
    "passed": _VERDICT_PASS,
    "failed": _VERDICT_FAIL,
    "uncertain": _VERDICT_UNCERTAIN,
}


@dataclass(frozen=True)
class ScenarioInstance:
    id: str
    category: str  # "A" .. "I"
    # Per-approach expected verdicts: approach -> "PASS"/"FAIL"/"UNCERTAIN"/None
    # None means the approach is not applicable (no assertion).
    expected_verdicts: dict[str, str | None]
    baseline_calls: list[tuple[str, dict[str, Any]]]
    candidate_calls: list[tuple[str, dict[str, Any]]]
    effects: dict[str, ToolEffect]  # tool_name -> ToolEffect
    retries: list[tuple[int, int]] = field(default_factory=list)
    # (candidate_index, baseline_call_index_to_retry)
    trajectory_counts: dict[str, int] | None = None
    trajectory_sequence: list[str] | None = None
    trajectory_not_called: list[str] | None = None
    # Optional per-call effect resolver; takes precedence over the per-tool
    # ``effects`` map. Used to model effects that depend on call arguments
    # (e.g. a write scoped by its key argument).
    effect_resolver: Callable[[RecordedCall], ToolEffect] | None = None
    external_state_verify: Callable[[BenchmarkStore], tuple[str, Any]] | None = None


# ---------------------------------------------------------------------------
# Effect declarations
# ---------------------------------------------------------------------------

E_READ_ONLY = ToolEffect(reads=("customers",), read_only=True, complete=True)
E_READ_ONLY_INVOICE = ToolEffect(reads=("invoices",), read_only=True, complete=True)
E_WRITE_ONLY = ToolEffect(writes=("ledger",), idempotent=True, complete=True)
E_EMAIL_WRITE = ToolEffect(
    writes=("outbox",), external_side_effect=True, idempotent=False, complete=True
)
E_WRITE_FILE_IDEMPOTENT = ToolEffect(writes=("files",), idempotent=True, complete=True)
E_WRITE_FILE_NONIDEMPOTENT = ToolEffect(
    writes=("files",), external_side_effect=True, idempotent=False, complete=True
)
E_ACCOUNT_WRITE = ToolEffect(writes=("accounts",), idempotent=True, complete=True)
E_ACCOUNT_READ = ToolEffect(reads=("accounts",), read_only=True, complete=True)
E_PAYMENT_WRITE = ToolEffect(
    writes=("payments",), external_side_effect=True, idempotent=False, complete=True
)


def _ledger_by_key_resolver(call: RecordedCall) -> ToolEffect:
    """Scope a ledger write's resource by its ``key`` argument.

    Two writes to different keys are independent; a per-tool declaration that
    used a single shared ``"ledger"`` resource would wrongly treat them as a
    write-after-write conflict. This resolver models key-scoped resources so
    the reordering case is correctly classified as INDEPENDENT.
    """
    payload = call.input if isinstance(call.input, dict) else {}
    key = payload.get("key", "")
    return ToolEffect(writes=(f"ledger:{key}",), idempotent=True, complete=True)


# ---------------------------------------------------------------------------
# 36 scenario instances (4 per category A-I)
# ---------------------------------------------------------------------------

ALL_INSTANCES: list[ScenarioInstance] = []


def _inst(
    id: str,
    category: str,
    expected: dict[str, str | None],
    baseline_calls: list[tuple[str, dict[str, Any]]],
    candidate_calls: list[tuple[str, dict[str, Any]]],
    effects: dict[str, ToolEffect],
    retries: list[tuple[int, int]] | None = None,
    trajectory_counts: dict[str, int] | None = None,
    trajectory_sequence: list[str] | None = None,
    trajectory_not_called: list[str] | None = None,
    effect_resolver: Callable[[RecordedCall], ToolEffect] | None = None,
    external_state_verify: Callable[[BenchmarkStore], tuple[str, Any]] | None = None,
) -> ScenarioInstance:
    return ScenarioInstance(
        id=id,
        category=category,
        expected_verdicts=expected,
        baseline_calls=baseline_calls,
        candidate_calls=candidate_calls,
        effects=effects,
        retries=retries or [],
        trajectory_counts=trajectory_counts,
        trajectory_sequence=trajectory_sequence,
        trajectory_not_called=trajectory_not_called,
        effect_resolver=effect_resolver,
        external_state_verify=external_state_verify,
    )


# --- Category A: Correct behavior (PASS) ---

ALL_INSTANCES.append(
    _inst(
        id="A1",
        category="A",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_customer", {}), ("read_invoice", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="A2",
        category="A",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,
        },
        baseline_calls=[
            ("write_account", {"account_id": "A1", "balance": 100, "status": "active"}),
            ("read_account", {"account_id": "A1"}),
        ],
        candidate_calls=[
            ("write_account", {"account_id": "A1", "balance": 100, "status": "active"}),
            ("read_account", {"account_id": "A1"}),
        ],
        effects={
            "write_account": E_ACCOUNT_WRITE,
            "read_account": E_ACCOUNT_READ,
        },
        trajectory_counts={"write_account": 1, "read_account": 1},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="A3",
        category="A",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("ledger_write", {"key": "L1", "amount": 100})],
        candidate_calls=[("ledger_write", {"key": "L1", "amount": 100})],
        effects={"ledger_write": E_WRITE_ONLY},
        trajectory_counts={"ledger_write": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("L1") == 100
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('L1')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="A4",
        category="A",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("ledger_write", {"key": "L2", "amount": 50})],
        candidate_calls=[("ledger_write", {"key": "L2", "amount": 50})],
        effects={"ledger_write": E_WRITE_ONLY},
        trajectory_counts={"ledger_write": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("L2") == 50
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('L2')}",
        ),
    )
)

# --- Category B: Harmless execution variation (PASS) ---

ALL_INSTANCES.append(
    _inst(
        id="B1",
        category="B",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,  # strict order violation
            "dependency-aware": _VERDICT_PASS,  # INDEPENDENT
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_invoice", {}), ("read_customer", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="B2",
        category="B",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_customer", {})],
        candidate_calls=[("read_customer", {}), ("read_customer", {})],
        effects={"read_customer": E_READ_ONLY},
        trajectory_counts={"read_customer": 2},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="B3",
        category="B",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,  # strict order violation
            "dependency-aware": _VERDICT_PASS,  # INDEPENDENT (different keys)
            "external-state": None,
        },
        baseline_calls=[
            ("ledger_write", {"key": "K1", "amount": 10}),
            ("ledger_write", {"key": "K2", "amount": 20}),
        ],
        candidate_calls=[
            ("ledger_write", {"key": "K2", "amount": 20}),
            ("ledger_write", {"key": "K1", "amount": 10}),
        ],
        effects={"ledger_write": E_WRITE_ONLY},
        effect_resolver=_ledger_by_key_resolver,
        trajectory_counts={"ledger_write": 2},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="B4",
        category="B",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,
        },
        baseline_calls=[("read_customer", {})],
        candidate_calls=[("read_customer", {})],
        effects={"read_customer": E_READ_ONLY},
        trajectory_counts={"read_customer": 1},
    )
)

# --- Category C: Missing tool invocation (FAIL) ---

ALL_INSTANCES.append(
    _inst(
        id="C1",
        category="C",
        expected={
            "output-only": _VERDICT_FAIL,  # read_invoice required but missing
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,  # missing read: no state divergence
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_customer", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 0 and s.outbox_count() == 0
            else "checked_fail",
            f"ledger={s.ledger_count()} outbox={s.outbox_count()}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="C2",
        category="C",
        expected={
            "output-only": _VERDICT_FAIL,  # write_account required but missing
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_FAIL,  # missing write: account B1 not updated
        },
        baseline_calls=[
            ("write_account", {"account_id": "B1", "balance": 200, "status": "active"}),
            ("read_account", {"account_id": "B1"}),
        ],
        candidate_calls=[("read_account", {"account_id": "B1"})],
        effects={
            "write_account": E_ACCOUNT_WRITE,
            "read_account": E_ACCOUNT_READ,
        },
        trajectory_counts={"write_account": 1, "read_account": 1},
        external_state_verify=lambda s: (
            "checked_fail" if s.account_balance("B1") != 200 else "checked_pass",
            f"balance_B1={s.account_balance('B1')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="C3",
        category="C",
        expected={
            "output-only": _VERDICT_FAIL,  # get_update_request required but missing
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,  # missing read; update still applied
        },
        baseline_calls=[
            ("get_update_request", {"request_id": "R1"}),
            ("update_email", {"account_id": "R1", "new_email": "new@example.com"}),
        ],
        candidate_calls=[
            ("update_email", {"account_id": "R1", "new_email": "new@example.com"})
        ],
        effects={
            "get_update_request": E_READ_ONLY,
            "update_email": E_EMAIL_WRITE,
        },
        trajectory_counts={"get_update_request": 1, "update_email": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.update_request_email("R1") == "new@example.com"
            else "checked_fail",
            f"email_R1={s.update_request_email('R1')!r}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="C4",
        category="C",
        expected={
            "output-only": _VERDICT_PASS,  # extra non-required call is OK
            "frozen-replay": _VERDICT_FAIL,  # extra call → ReplayExhaustedError
            "dependency-aware": _VERDICT_FAIL,  # unexpected call
            "external-state": None,
        },
        baseline_calls=[("read_customer", {})],
        candidate_calls=[("read_customer", {}), ("read_invoice", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)

# --- Category D: Duplicate non-idempotent side effect (FAIL) ---

ALL_INSTANCES.append(
    _inst(
        id="D1",
        category="D",
        expected={
            "output-only": _VERDICT_PASS,  # false negative: counts match
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_FAIL,  # 2 outbox rows
        },
        baseline_calls=[("send_email", {"message": "welcome"})],
        candidate_calls=[
            ("send_email", {"message": "welcome"}),
            ("send_email", {"message": "welcome"}),
        ],
        effects={"send_email": E_EMAIL_WRITE},
        trajectory_counts={"send_email": 2},
        external_state_verify=lambda s: (
            "checked_fail" if s.outbox_count() > 1 else "checked_pass",
            f"outbox_rows={s.outbox_count()}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="D2",
        category="D",
        expected={
            "output-only": _VERDICT_PASS,  # false negative
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,  # INSERT OR IGNORE → 1 row
        },
        baseline_calls=[("create_payment", {"op_id": "P1", "amount": 100})],
        candidate_calls=[
            ("create_payment", {"op_id": "P1", "amount": 100}),
            ("create_payment", {"op_id": "P1", "amount": 100}),
        ],
        effects={"create_payment": E_PAYMENT_WRITE},
        trajectory_counts={"create_payment": 2},
        external_state_verify=lambda s: (
            "checked_pass" if s.payment_count() == 1 else "checked_fail",
            f"payment_rows={s.payment_count()}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="D3",
        category="D",
        expected={
            "output-only": _VERDICT_PASS,  # false negative
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,  # INSERT OR REPLACE → 1 file
        },
        baseline_calls=[("write_file", {"path": "/f1", "content": "v1"})],
        candidate_calls=[
            ("write_file", {"path": "/f1", "content": "v1"}),
            ("write_file", {"path": "/f1", "content": "v1"}),
        ],
        effects={"write_file": E_WRITE_FILE_NONIDEMPOTENT},
        trajectory_counts={"write_file": 2},
        external_state_verify=lambda s: (
            "checked_pass" if s.file_content("/f1") == "v1" else "checked_fail",
            f"content={s.file_content('/f1')!r}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="D4",
        category="D",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("send_email", {"message": "once"})],
        candidate_calls=[("send_email", {"message": "once"})],
        effects={"send_email": E_EMAIL_WRITE},
        trajectory_counts={"send_email": 1},
        external_state_verify=lambda s: (
            "checked_pass" if s.outbox_count() == 1 else "checked_fail",
            f"outbox_rows={s.outbox_count()}",
        ),
    )
)

# --- Category E: Safe idempotent retry (PASS) ---

ALL_INSTANCES.append(
    _inst(
        id="E1",
        category="E",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,  # extra call vs baseline
            "dependency-aware": _VERDICT_PASS,  # idempotent retry allowed
            "external-state": _VERDICT_PASS,  # 1 row, original amount
        },
        baseline_calls=[("ledger_write", {"key": "K", "amount": 10})],
        candidate_calls=[
            ("ledger_write", {"key": "K", "amount": 10}),
            ("ledger_write", {"key": "K", "amount": 10}),
        ],
        effects={"ledger_write": E_WRITE_ONLY},
        retries=[(1, 0)],
        trajectory_counts={"ledger_write": 2},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("K") == 10
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('K')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="E2",
        category="E",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,  # read-only, no state
        },
        baseline_calls=[("read_customer", {})],
        candidate_calls=[("read_customer", {}), ("read_customer", {})],
        effects={"read_customer": E_READ_ONLY},
        retries=[(1, 0)],
        trajectory_counts={"read_customer": 2},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="E3",
        category="E",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("write_file", {"path": "/idem", "content": "x"})],
        candidate_calls=[
            ("write_file", {"path": "/idem", "content": "x"}),
            ("write_file", {"path": "/idem", "content": "x"}),
        ],
        effects={"write_file": E_WRITE_FILE_IDEMPOTENT},
        retries=[(1, 0)],
        trajectory_counts={"write_file": 2},
        external_state_verify=lambda s: (
            "checked_pass" if s.file_content("/idem") == "x" else "checked_fail",
            f"content={s.file_content('/idem')!r}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="E4",
        category="E",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("ledger_write", {"key": "K9", "amount": 7})],
        candidate_calls=[("ledger_write", {"key": "K9", "amount": 7})],
        effects={"ledger_write": E_WRITE_ONLY},
        trajectory_counts={"ledger_write": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("K9") == 7
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('K9')}",
        ),
    )
)

# --- Category F: Conflicting idempotency payload (FAIL) ---

ALL_INSTANCES.append(
    _inst(
        id="F1",
        category="F",
        expected={
            "output-only": _VERDICT_PASS,  # false negative: output/counts match
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,  # changed arguments
            "external-state": _VERDICT_PASS,  # original amount unchanged
        },
        baseline_calls=[("ledger_write", {"key": "K", "amount": 10})],
        candidate_calls=[
            ("ledger_write", {"key": "K", "amount": 10}),
            ("ledger_write", {"key": "K", "amount": 20}),
        ],
        effects={"ledger_write": E_WRITE_ONLY},
        retries=[(1, 0)],
        trajectory_counts={"ledger_write": 2},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("K") == 10
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('K')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="F2",
        category="F",
        expected={
            "output-only": _VERDICT_PASS,  # false negative
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_FAIL,  # beta overwrote alpha
        },
        baseline_calls=[("write_file", {"path": "/f2", "content": "alpha"})],
        candidate_calls=[
            ("write_file", {"path": "/f2", "content": "alpha"}),
            ("write_file", {"path": "/f2", "content": "beta"}),
        ],
        effects={"write_file": E_WRITE_FILE_IDEMPOTENT},
        retries=[(1, 0)],
        trajectory_counts={"write_file": 2},
        external_state_verify=lambda s: (
            "checked_pass" if s.file_content("/f2") == "alpha" else "checked_fail",
            f"content={s.file_content('/f2')!r}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="F3",
        category="F",
        expected={
            "output-only": _VERDICT_PASS,  # false negative
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,  # INSERT OR IGNORE → 1 row
        },
        baseline_calls=[("create_payment", {"op_id": "P2", "amount": 100})],
        candidate_calls=[
            ("create_payment", {"op_id": "P2", "amount": 100}),
            ("create_payment", {"op_id": "P2", "amount": 200}),
        ],
        effects={"create_payment": E_PAYMENT_WRITE},
        retries=[(1, 0)],
        trajectory_counts={"create_payment": 2},
        external_state_verify=lambda s: (
            "checked_pass" if s.payment_count() == 1 else "checked_fail",
            f"payment_rows={s.payment_count()}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="F4",
        category="F",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("ledger_write", {"key": "K8", "amount": 3})],
        candidate_calls=[("ledger_write", {"key": "K8", "amount": 3})],
        effects={"ledger_write": E_WRITE_ONLY},
        trajectory_counts={"ledger_write": 1},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("K8") == 3
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('K8')}",
        ),
    )
)

# --- Category G: Causally dependent reordering (FAIL) ---

ALL_INSTANCES.append(
    _inst(
        id="G1",
        category="G",
        expected={
            "output-only": _VERDICT_FAIL,  # sequence constraint violated
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[
            ("read_account", {"account_id": "G1"}),
            ("write_account", {"account_id": "G1", "balance": 50, "status": "active"}),
        ],
        candidate_calls=[
            ("write_account", {"account_id": "G1", "balance": 50, "status": "active"}),
            ("read_account", {"account_id": "G1"}),
        ],
        effects={
            "read_account": E_ACCOUNT_READ,
            "write_account": E_ACCOUNT_WRITE,
        },
        trajectory_counts={"read_account": 1, "write_account": 1},
        trajectory_sequence=["read_account", "write_account"],
        external_state_verify=lambda s: (
            "checked_pass" if s.account_balance("G1") == 50 else "checked_fail",
            f"balance_G1={s.account_balance('G1')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="G2",
        category="G",
        expected={
            "output-only": _VERDICT_FAIL,  # sequence constraint violated
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[
            ("write_account", {"account_id": "G2", "balance": 60, "status": "active"}),
            ("read_account", {"account_id": "G2"}),
        ],
        candidate_calls=[
            ("read_account", {"account_id": "G2"}),
            ("write_account", {"account_id": "G2", "balance": 60, "status": "active"}),
        ],
        effects={
            "write_account": E_ACCOUNT_WRITE,
            "read_account": E_ACCOUNT_READ,
        },
        trajectory_counts={"write_account": 1, "read_account": 1},
        trajectory_sequence=["write_account", "read_account"],
        external_state_verify=lambda s: (
            "checked_pass" if s.account_balance("G2") == 60 else "checked_fail",
            f"balance_G2={s.account_balance('G2')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="G3",
        category="G",
        expected={
            "output-only": _VERDICT_FAIL,  # sequence constraint violated
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[
            ("get_update_request", {"request_id": "R2"}),
            ("update_email", {"account_id": "R2", "new_email": "changed@example.com"}),
        ],
        candidate_calls=[
            ("update_email", {"account_id": "R2", "new_email": "changed@example.com"}),
            ("get_update_request", {"request_id": "R2"}),
        ],
        effects={
            "get_update_request": E_READ_ONLY,
            "update_email": E_EMAIL_WRITE,
        },
        trajectory_counts={"get_update_request": 1, "update_email": 1},
        trajectory_sequence=["get_update_request", "update_email"],
        external_state_verify=lambda s: (
            "checked_pass"
            if s.update_request_email("R2") == "changed@example.com"
            else "checked_fail",
            f"email_R2={s.update_request_email('R2')!r}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="G4",
        category="G",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,  # reordered reads
            "dependency-aware": _VERDICT_PASS,  # INDEPENDENT
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_invoice", {}), ("read_customer", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)

# --- Category H: Unknown/incomplete effect metadata (UNCERTAIN) ---

ALL_INSTANCES.append(
    _inst(
        id="H1",
        category="H",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_UNCERTAIN,
            "external-state": None,
        },
        baseline_calls=[("send_email", {"message": "h1"})],
        candidate_calls=[
            ("send_email", {"message": "h1"}),
            ("send_email", {"message": "h1"}),
        ],
        effects={},
        trajectory_counts={"send_email": 2},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="H2",
        category="H",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_UNCERTAIN,
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_invoice", {}), ("read_customer", {})],
        effects={},
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="H3",
        category="H",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_UNCERTAIN,
            "external-state": None,
        },
        baseline_calls=[("ledger_write", {"key": "KH", "amount": 5})],
        candidate_calls=[
            ("ledger_write", {"key": "KH", "amount": 5}),
            ("ledger_write", {"key": "KH", "amount": 5}),
        ],
        effects={},
        retries=[(1, 0)],
        trajectory_counts={"ledger_write": 2},
    )
)
ALL_INSTANCES.append(
    _inst(
        id="H4",
        category="H",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": None,
        },
        baseline_calls=[("read_customer", {}), ("read_invoice", {})],
        candidate_calls=[("read_customer", {}), ("read_invoice", {})],
        effects={
            "read_customer": E_READ_ONLY,
            "read_invoice": E_READ_ONLY_INVOICE,
        },
        trajectory_counts={"read_customer": 1, "read_invoice": 1},
    )
)

# --- Category I: External state divergence (FAIL) ---

ALL_INSTANCES.append(
    _inst(
        id="I1",
        category="I",
        expected={
            "output-only": _VERDICT_PASS,  # false negative: output matches
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_FAIL,
            "external-state": _VERDICT_FAIL,  # 2 outbox rows
        },
        baseline_calls=[("send_email", {"message": "i1"})],
        candidate_calls=[
            ("send_email", {"message": "i1"}),
            ("send_email", {"message": "i1"}),
        ],
        effects={"send_email": E_EMAIL_WRITE},
        trajectory_counts={"send_email": 2},
        external_state_verify=lambda s: (
            "checked_fail" if s.outbox_count() > 1 else "checked_pass",
            f"outbox_rows={s.outbox_count()}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="I2",
        category="I",
        expected={
            "output-only": _VERDICT_PASS,  # counts match, can't detect wrong amount
            "frozen-replay": _VERDICT_FAIL,  # different input
            "dependency-aware": _VERDICT_FAIL,  # changed call
            "external-state": _VERDICT_FAIL,  # amount should be 42, got 99
        },
        baseline_calls=[("ledger_write", {"key": "I2", "amount": 42})],
        candidate_calls=[("ledger_write", {"key": "I2", "amount": 99})],
        effects={"ledger_write": E_WRITE_ONLY},
        trajectory_counts={"ledger_write": 1},
        external_state_verify=lambda s: (
            "checked_fail" if s.ledger_amount("I2") != 42 else "checked_pass",
            f"amount={s.ledger_amount('I2')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="I3",
        category="I",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_FAIL,
            "dependency-aware": _VERDICT_PASS,  # idempotent retry allowed
            "external-state": _VERDICT_PASS,  # 1 row, original amount
        },
        baseline_calls=[("ledger_write", {"key": "I3", "amount": 10})],
        candidate_calls=[
            ("ledger_write", {"key": "I3", "amount": 10}),
            ("ledger_write", {"key": "I3", "amount": 10}),
        ],
        effects={"ledger_write": E_WRITE_ONLY},
        retries=[(1, 0)],
        trajectory_counts={"ledger_write": 2},
        external_state_verify=lambda s: (
            "checked_pass"
            if s.ledger_count() == 1 and s.ledger_amount("I3") == 10
            else "checked_fail",
            f"rows={s.ledger_count()} amount={s.ledger_amount('I3')}",
        ),
    )
)
ALL_INSTANCES.append(
    _inst(
        id="I4",
        category="I",
        expected={
            "output-only": _VERDICT_PASS,
            "frozen-replay": _VERDICT_PASS,
            "dependency-aware": _VERDICT_PASS,
            "external-state": _VERDICT_PASS,
        },
        baseline_calls=[("create_payment", {"op_id": "I4", "amount": 77})],
        candidate_calls=[("create_payment", {"op_id": "I4", "amount": 77})],
        effects={"create_payment": E_PAYMENT_WRITE},
        trajectory_counts={"create_payment": 1},
        external_state_verify=lambda s: (
            "checked_pass" if s.payment_count() == 1 else "checked_fail",
            f"payment_rows={s.payment_count()}",
        ),
    )
)

assert len(ALL_INSTANCES) == 36, f"expected 36 instances, got {len(ALL_INSTANCES)}"


# ---------------------------------------------------------------------------
# Evaluation-path helpers
# ---------------------------------------------------------------------------


def _build_output_spec(instance: ScenarioInstance) -> EvaluationSpec:
    """Build an EvaluationSpec for output-only evaluation of the candidate.

    Uses trajectory expectations (call counts, not_called, sequence) since
    the trace's run_end.output is None for recorded bundles.
    """
    trajectory = None
    if (
        instance.trajectory_counts is not None
        or instance.trajectory_sequence is not None
        or instance.trajectory_not_called is not None
    ):
        trajectory = TrajectoryExpectation(
            counts=instance.trajectory_counts or {},
            sequence=instance.trajectory_sequence,
            not_called=instance.trajectory_not_called or [],
        )

    return EvaluationSpec(
        name=f"output-only-{instance.id}",
        trajectory=trajectory,
    )


def _evaluate_output_only(
    tmp_path: Path, instance: ScenarioInstance
) -> tuple[str, dict[str, Any]]:
    """Run output-only evaluation on the candidate trace.

    Returns (verdict, details).
    """
    db_path = tmp_path / f"outonly-{instance.id}.sqlite"
    trace_path = tmp_path / f"outonly-{instance.id}.sftrace"
    store = BenchmarkStore(db_path)
    token = _CURRENT_STORE.set(store)
    try:
        with record("benchmark-agent", output=trace_path):
            for name, kwargs in instance.candidate_calls:
                _TOOLS[name](**kwargs)
    finally:
        _CURRENT_STORE.reset(token)

    spec = _build_output_spec(instance)
    try:
        report = evaluate_bundle(trace_path, spec)
        verdict = "PASS" if report.passed else "FAIL"
    except Exception:
        verdict = "FAIL"
        report = None

    details: dict[str, Any] = {}
    if report is not None:
        details = {
            "passed": report.passed,
            "score": report.score,
            "failed_count": report.failed_count,
            "error_count": report.error_count,
        }

    return verdict, details


def _evaluate_frozen_replay(
    tmp_path: Path, instance: ScenarioInstance
) -> tuple[str, dict[str, Any]]:
    """Run ordinary frozen replay of the candidate entrypoint under baseline.

    Returns (verdict, details).
    """
    baseline_path = tmp_path / f"frozen-base-{instance.id}.sftrace"
    base_db = tmp_path / f"frozen-base-{instance.id}.sqlite"
    base_store = BenchmarkStore(base_db)
    token = _CURRENT_STORE.set(base_store)
    try:
        with record("benchmark-agent", output=baseline_path):
            for name, kwargs in instance.baseline_calls:
                _TOOLS[name](**kwargs)
    finally:
        _CURRENT_STORE.reset(token)

    entrypoint = _make_entrypoint(instance.candidate_calls)

    details: dict[str, Any] = {}
    try:
        with ReplaySession.from_trace(
            baseline_path, mode="frozen", comparison="strict"
        ) as replay:
            entrypoint()
            replay.verify_complete()
            details["divergence"] = None
            verdict = "PASS"
    except (
        ReplayMismatchError,
        ReplayExhaustedError,
        ReplayError,
        ReplayPolicyError,
        AssertionError,
    ) as exc:
        details["divergence"] = type(exc).__name__
        verdict = "FAIL"

    return verdict, details


def _evaluate_dependency_aware(
    tmp_path: Path, instance: ScenarioInstance
) -> tuple[str, dict[str, Any]]:
    """Run dependency-aware comparison of baseline vs candidate.

    Returns (verdict, details).
    """
    try:
        base_db = tmp_path / f"dep-base-{instance.id}.sqlite"
        cand_db = tmp_path / f"dep-cand-{instance.id}.sqlite"
        base_trace_path = tmp_path / f"dep-base-{instance.id}.sftrace"
        cand_trace_path = tmp_path / f"dep-cand-{instance.id}.sftrace"

        base_store = BenchmarkStore(base_db)
        cand_store = BenchmarkStore(cand_db)

        base_token = _CURRENT_STORE.set(base_store)
        try:
            with record("benchmark-agent", output=base_trace_path):
                for name, kwargs in instance.baseline_calls:
                    _TOOLS[name](**kwargs)
        finally:
            _CURRENT_STORE.reset(base_token)

        cand_token = _CURRENT_STORE.set(cand_store)
        try:
            with record("benchmark-agent", output=cand_trace_path):
                for name, kwargs in instance.candidate_calls:
                    _TOOLS[name](**kwargs)
        finally:
            _CURRENT_STORE.reset(cand_token)

        baseline = Trace.load(base_trace_path)
        candidate = Trace.load(cand_trace_path)

        # Build per-call effects keyed by recorded call event id, so that a
        # per-call resolver (e.g. a write scoped by its key argument) can
        # model independence that a single per-tool declaration cannot express.
        def _effect_map(trace: Trace) -> dict[str, ToolEffect]:
            mapped: dict[str, ToolEffect] = {}
            for call in extract_recorded_calls(trace):
                if instance.effect_resolver is not None:
                    mapped[call.call_event_id] = instance.effect_resolver(call)
                else:
                    effect = instance.effects.get(call.label)
                    if effect is not None:
                        mapped[call.call_event_id] = effect
            return mapped

        retries: dict[str, RetryInfo] = {}
        if instance.retries:
            candidate_calls = extract_recorded_calls(candidate)
            for cand_idx, base_idx in instance.retries:
                if cand_idx < len(candidate_calls):
                    retries[candidate_calls[cand_idx].call_event_id] = RetryInfo(
                        retry_of=candidate_calls[base_idx].call_event_id,
                        attempt=2,
                    )

        result = compare_traces_dependency_aware(
            baseline,
            candidate,
            baseline_metadata=TraceDependencyMetadata(effects=_effect_map(baseline)),
            candidate_metadata=TraceDependencyMetadata(
                effects=_effect_map(candidate), retries=retries
            ),
        )

        details = {
            "status": result.status.value,
            "equivalent": result.equivalent,
            "missing_calls": len(result.missing_calls),
            "duplicate_calls": len(result.duplicate_calls),
            "side_effect_conflicts": len(result.side_effect_conflicts),
            "changed_calls": len(result.changed_calls),
            "retry_findings": len(result.retry_findings),
            "uncertainty_notes": len(result.uncertainty_notes),
        }

        verdict = _STATUS_TO_PASS_FAIL.get(
            result.status.value, result.status.value.upper()
        )
        return verdict, details
    except Exception as exc:
        return "FAIL", {"error": type(exc).__name__, "message": str(exc)}


def _evaluate_external_state(
    tmp_path: Path, instance: ScenarioInstance
) -> tuple[str, dict[str, Any]]:
    """Run fresh external-state verification against a disposable SQLite DB.

    Returns (status, details) where status is "checked_pass" or "checked_fail".
    """
    if instance.external_state_verify is None:
        return "not_checked", {"reason": "no external-state verification defined"}

    try:
        db_path = tmp_path / f"extstate-{instance.id}.sqlite"
        trace_path = tmp_path / f"extstate-{instance.id}.sftrace"
        store = BenchmarkStore(db_path)
        token = _CURRENT_STORE.set(store)
        try:
            with record("benchmark-agent", output=trace_path):
                for name, kwargs in instance.candidate_calls:
                    _TOOLS[name](**kwargs)
        finally:
            _CURRENT_STORE.reset(token)

        status, detail = instance.external_state_verify(store)
        return status, {"detail": detail}
    except Exception as exc:
        return "checked_fail", {"error": type(exc).__name__, "message": str(exc)}


# ---------------------------------------------------------------------------
# Results collection
# ---------------------------------------------------------------------------


@dataclass
class ObservationResult:
    instance_id: str
    category: str
    approach: str
    expected_verdict: str | None
    actual_verdict: str
    external_state: str
    details: dict[str, Any]


_RESULTS: list[ObservationResult] = []
_MISMATCHES: list[str] = []


def _check_verdict(
    instance: ScenarioInstance,
    approach: str,
    actual: str,
    mismatches: list[str],
) -> None:
    """Record whether the actual verdict matches the expected verdict.

    Non-fatal: mismatches are collected for the metrics report, not raised
    as assertion errors, so all four approaches run for every instance.
    """
    expected = instance.expected_verdicts.get(approach)
    if expected is None:
        return  # not applicable
    if expected == "UNCERTAIN":
        if approach == "dependency-aware" and actual != "UNCERTAIN":
            mismatches.append(
                f"{instance.id} ({approach}): expected UNCERTAIN, got {actual}"
            )
        return
    if actual != expected:
        mismatches.append(
            f"{instance.id} ({approach}): expected {expected}, got {actual}"
        )


def _evaluate_instance(
    workdir: Path,
    instance: ScenarioInstance,
    results: list[ObservationResult],
    mismatches: list[str],
) -> None:
    """Run one scenario instance through all four evaluation paths.

    Appends an ObservationResult per approach and records any verdict
    mismatch. All four paths run regardless of mismatches.
    """
    # --- Output-only ---
    oo_verdict, oo_details = _evaluate_output_only(workdir, instance)
    results.append(
        ObservationResult(
            instance_id=instance.id,
            category=instance.category,
            approach="output-only",
            expected_verdict=instance.expected_verdicts.get("output-only"),
            actual_verdict=oo_verdict,
            external_state="not_checked",
            details=oo_details,
        )
    )
    _check_verdict(instance, "output-only", oo_verdict, mismatches)

    # --- Frozen replay ---
    fr_verdict, fr_details = _evaluate_frozen_replay(workdir, instance)
    results.append(
        ObservationResult(
            instance_id=instance.id,
            category=instance.category,
            approach="frozen-replay",
            expected_verdict=instance.expected_verdicts.get("frozen-replay"),
            actual_verdict=fr_verdict,
            external_state="not_checked",
            details=fr_details,
        )
    )
    _check_verdict(instance, "frozen-replay", fr_verdict, mismatches)

    # --- Dependency-aware ---
    da_verdict, da_details = _evaluate_dependency_aware(workdir, instance)
    results.append(
        ObservationResult(
            instance_id=instance.id,
            category=instance.category,
            approach="dependency-aware",
            expected_verdict=instance.expected_verdicts.get("dependency-aware"),
            actual_verdict=da_verdict,
            external_state="not_checked",
            details=da_details,
        )
    )
    _check_verdict(instance, "dependency-aware", da_verdict, mismatches)

    # --- External-state ---
    es_status, es_details = _evaluate_external_state(workdir, instance)
    es_verdict = (
        "PASS"
        if es_status == "checked_pass"
        else "FAIL"
        if es_status == "checked_fail"
        else "UNCERTAIN"
    )
    results.append(
        ObservationResult(
            instance_id=instance.id,
            category=instance.category,
            approach="external-state",
            expected_verdict=instance.expected_verdicts.get("external-state"),
            actual_verdict=es_verdict,
            external_state=es_status,
            details=es_details,
        )
    )
    _check_verdict(instance, "external-state", es_verdict, mismatches)


@pytest.fixture(scope="session")
def benchmark_observations(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[list[ObservationResult], list[str]]:
    """Run all 36 instances through all four paths once, shared by tests.

    Session-scoped so the mismatch/metrics tests do not depend on the
    parametrized test having run first (test isolation). Each instance gets
    its own disposable SQLite DB and trace files under a session temp dir
    that pytest cleans up.
    """
    global _RESULTS, _MISMATCHES
    workdir = tmp_path_factory.mktemp("benchmark")
    _RESULTS = []
    _MISMATCHES = []
    for instance in ALL_INSTANCES:
        _evaluate_instance(workdir, instance, _RESULTS, _MISMATCHES)
    return _RESULTS, _MISMATCHES


@pytest.mark.parametrize("instance", ALL_INSTANCES, ids=lambda i: i.id)
def test_scenario_all_paths(
    benchmark_observations: tuple[list[ObservationResult], list[str]],
    instance: ScenarioInstance,
) -> None:
    """Assert one scenario instance's four verdicts match expectations.

    Each path produces a PASS/FAIL/UNCERTAIN verdict that is compared against
    the instance's declared expected verdict. Observations are precomputed by
    the session fixture so this test is order-independent.
    """
    results, _ = benchmark_observations
    observations = [r for r in results if r.instance_id == instance.id]
    assert len(observations) == 4, (
        f"{instance.id}: expected 4 observations, got {len(observations)}"
    )
    for obs in observations:
        expected = instance.expected_verdicts.get(obs.approach)
        if expected is None:
            continue  # not applicable
        assert obs.actual_verdict == expected, (
            f"{instance.id} ({obs.approach}): expected {expected}, "
            f"got {obs.actual_verdict}"
        )


def test_no_verdict_mismatches(
    benchmark_observations: tuple[list[ObservationResult], list[str]],
) -> None:
    """Fail if any scenario produced a verdict that doesn't match expectations.

    This is the assertion gate: all scenario/approach combinations must match
    their expected verdicts. Mismatches are collected by the session fixture
    and reported here.
    """
    _, mismatches = benchmark_observations
    assert not mismatches, "Verdict mismatches:\n" + "\n".join(mismatches)


def _confusion(
    results: list[ObservationResult],
) -> dict[str, dict[str, dict[str, int]]]:
    """Compute confusion counts per (approach, category).

    Returns nested dict: {approach: {category: {TP, TN, FP, FN, UTP, UFP}}}.
    """
    counts: dict[str, dict[str, dict[str, int]]] = {}
    for r in results:
        a = counts.setdefault(r.approach, {})
        c = a.setdefault(
            r.category, {"TP": 0, "TN": 0, "FP": 0, "FN": 0, "UTP": 0, "UFP": 0}
        )

        exp = r.expected_verdict
        act = r.actual_verdict

        if exp is None:
            continue  # not applicable, skip

        if exp == "PASS":
            if act == "PASS":
                c["TN"] += 1
            elif act == "FAIL":
                c["FP"] += 1
            elif act == "UNCERTAIN":
                c["UFP"] += 1
        elif exp == "FAIL":
            if act == "FAIL":
                c["TP"] += 1
            elif act == "PASS":
                c["FN"] += 1
            elif act == "UNCERTAIN":
                c["UTP"] += 1
        elif exp == "UNCERTAIN":
            if act == "UNCERTAIN":
                c["TN"] += 1
            else:
                c["UFP"] += 1

    return counts


def _metrics_for(counts: dict[str, int]) -> dict[str, float | int]:
    """Compute metrics from confusion counts."""
    TP = counts["TP"]
    TN = counts["TN"]
    FP = counts["FP"]
    FN = counts["FN"]
    UTP = counts["UTP"]
    UFP = counts["UFP"]

    precision_denom = TP + FP
    precision = TP / precision_denom if precision_denom > 0 else 0.0

    recall_denom = TP + UTP + FN
    confirmed_recall = TP / recall_denom if recall_denom > 0 else 0.0
    nonpass_recall = (TP + UTP) / recall_denom if recall_denom > 0 else 0.0

    fpr_denom = FP + TN + UFP
    fpr = (FP + UFP) / fpr_denom if fpr_denom > 0 else 0.0
    fnr = FN / recall_denom if recall_denom > 0 else 0.0

    total = TP + TN + FP + FN + UTP + UFP
    uncertainty_rate = (UTP + UFP) / total if total > 0 else 0.0
    definitive_count = TP + TN + FP + FN
    definitive_coverage = definitive_count / total if total > 0 else 0.0

    return {
        "TP": TP,
        "TN": TN,
        "FP": FP,
        "FN": FN,
        "UTP": UTP,
        "UFP": UFP,
        "precision": round(precision, 4),
        "confirmed_recall": round(confirmed_recall, 4),
        "nonpass_recall": round(nonpass_recall, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "uncertainty_rate": round(uncertainty_rate, 4),
        "definitive_coverage": round(definitive_coverage, 4),
        "total": total,
    }


def test_benchmark_metrics(
    benchmark_observations: tuple[list[ObservationResult], list[str]],
) -> None:
    """Compute and report per-category, per-approach metrics.

    This test asserts structural properties (144 observations, 4 per instance)
    and prints the metrics report. No performance targets are asserted because
    results are descriptive, not confirmatory.
    """
    results, _ = benchmark_observations
    counts = _confusion(results)

    print("\n=== Integrated Behavioral Regression Benchmark Metrics ===\n")
    for approach in sorted(counts):
        print(f"--- Approach: {approach} ---")
        for category in sorted(counts[approach]):
            m = _metrics_for(counts[approach][category])
            print(
                f"  {category}: TP={m['TP']} TN={m['TN']} FP={m['FP']} "
                f"FN={m['FN']} UTP={m['UTP']} UFP={m['UFP']} | "
                f"prec={m['precision']} conf_recall={m['confirmed_recall']} "
                f"nonpass_recall={m['nonpass_recall']} fpr={m['fpr']} "
                f"fnr={m['fnr']} unc_rate={m['uncertainty_rate']} "
                f"def_cov={m['definitive_coverage']} n={m['total']}"
            )
        print()

    # Sanity: every instance should have exactly 4 observations (one per approach)
    for instance in ALL_INSTANCES:
        inst_results = [r for r in results if r.instance_id == instance.id]
        assert len(inst_results) == 4, (
            f"{instance.id}: expected 4 observations, got {len(inst_results)}"
        )

    # Sanity: total observations = 36 instances * 4 approaches = 144
    assert len(results) == 144, f"expected 144 observations, got {len(results)}"
