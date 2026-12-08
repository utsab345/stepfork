"""Disposable SQLite scenario separating trace checks from state checks."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from stepfork import ReplaySession, record, trace_tool

OPERATION_ID = "payment-op-001"
AMOUNT_CENTS = 5000
EXPECTED_RESPONSE = "ok"
EXPECTED_TRAJECTORY = ("create_payment", "create_payment")
AGENT_NAME = "sqlite-idempotency"

VerificationStatus = Literal["passed", "failed", "not_checked"]


@dataclass(frozen=True)
class ToolInvocation:
    name: str
    operation_id: str
    amount_cents: int


@dataclass(frozen=True)
class AgentRun:
    response: str
    tool_calls: tuple[ToolInvocation, ...]


@dataclass(frozen=True)
class VerificationCheck:
    status: VerificationStatus
    detail: str


@dataclass(frozen=True)
class VerificationReport:
    response: VerificationCheck
    tool_call: VerificationCheck
    trajectory: VerificationCheck
    external_state: VerificationCheck

    @property
    def complete(self) -> bool:
        return all(
            check.status != "not_checked"
            for check in (
                self.response,
                self.tool_call,
                self.trajectory,
                self.external_state,
            )
        )

    @property
    def passed(self) -> bool:
        return self.complete and all(
            check.status == "passed"
            for check in (
                self.response,
                self.tool_call,
                self.trajectory,
                self.external_state,
            )
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "response_verification": {
                "status": self.response.status,
                "detail": self.response.detail,
            },
            "tool_call_verification": {
                "status": self.tool_call.status,
                "detail": self.tool_call.detail,
            },
            "trajectory_verification": {
                "status": self.trajectory.status,
                "detail": self.trajectory.detail,
            },
            "external_state_verification": {
                "status": self.external_state.status,
                "detail": self.external_state.detail,
            },
            "complete": self.complete,
            "passed": self.passed,
        }


class ExternalStateAssertionError(AssertionError):
    """Raised when an independent SQLite postcondition is not satisfied."""


class SQLitePaymentStore:
    """A local payment ledger with optional operation-ID deduplication."""

    def __init__(self, path: Path, *, deduplicate: bool) -> None:
        self.path = path
        self.deduplicate = deduplicate
        self.tool_body_calls = 0
        self.actual_calls: list[ToolInvocation] = []
        self.timeline: list[str] = []
        self.rows_visible_at_timeout: int | None = None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        unique_constraint = ", UNIQUE(operation_id)" if deduplicate else ""
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute(
                "CREATE TABLE payments ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "operation_id TEXT NOT NULL, "
                "amount_cents INTEGER NOT NULL CHECK(amount_cents > 0)"
                f"{unique_constraint})"
            )
            connection.commit()

    def create_payment(self, operation_id: str, amount_cents: int) -> dict[str, str]:
        self.tool_body_calls += 1
        attempt = self.tool_body_calls
        self.actual_calls.append(
            ToolInvocation(
                name="create_payment",
                operation_id=operation_id,
                amount_cents=amount_cents,
            )
        )
        statement = (
            "INSERT INTO payments (operation_id, amount_cents) VALUES (?, ?) "
            "ON CONFLICT(operation_id) DO NOTHING"
            if self.deduplicate
            else "INSERT INTO payments (operation_id, amount_cents) VALUES (?, ?)"
        )
        with closing(sqlite3.connect(self.path)) as connection:
            cursor = connection.execute(statement, (operation_id, amount_cents))
            inserted = cursor.rowcount > 0
            connection.commit()
        self.timeline.append(f"commit:{attempt}")

        if attempt == 1:
            self.rows_visible_at_timeout = inspect_payment_count(self.path)
            self.timeline.append("timeout_after_commit")
            return {"status": "timeout"}

        self.timeline.append("response_after_retry")
        status = "created" if inserted else "already_exists"
        return {"status": status}


_CURRENT_STORE: ContextVar[SQLitePaymentStore | None] = ContextVar(
    "sqlite_idempotency_store", default=None
)


@contextmanager
def use_payment_store(store: SQLitePaymentStore) -> Iterator[None]:
    token: Token[SQLitePaymentStore | None] = _CURRENT_STORE.set(store)
    try:
        yield
    finally:
        _CURRENT_STORE.reset(token)


@trace_tool(name="create_payment")
def create_payment(operation_id: str, amount_cents: int) -> dict[str, str]:
    """Write through the currently bound local ledger."""
    store = _CURRENT_STORE.get()
    if store is None:
        raise RuntimeError("no SQLite payment store is bound")
    return store.create_payment(operation_id, amount_cents)


def run_agent() -> AgentRun:
    calls: list[ToolInvocation] = []
    for _ in range(2):
        invocation = ToolInvocation(
            name="create_payment",
            operation_id=OPERATION_ID,
            amount_cents=AMOUNT_CENTS,
        )
        calls.append(invocation)
        result = create_payment(
            operation_id=invocation.operation_id,
            amount_cents=invocation.amount_cents,
        )
        if result["status"] == "timeout":
            continue
        if result["status"] in {"created", "already_exists"}:
            return AgentRun(response=EXPECTED_RESPONSE, tool_calls=tuple(calls))
        raise RuntimeError(f"unexpected create_payment result: {result!r}")
    raise TimeoutError("create_payment did not succeed after retry")


def inspect_payment_count(database_path: Path) -> int:
    """Read the ledger through a new connection, independently of the agent."""
    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute("SELECT COUNT(*) FROM payments").fetchone()
    if row is None:
        raise RuntimeError("SQLite count query returned no row")
    return int(row[0])


def assert_exactly_one_payment(database_path: Path) -> int:
    count = inspect_payment_count(database_path)
    if count != 1:
        raise ExternalStateAssertionError(
            f"expected exactly one payment row, found {count}"
        )
    return count


def build_verification_report(
    run: AgentRun, *, external_row_count: int | None
) -> VerificationReport:
    response_ok = run.response == EXPECTED_RESPONSE
    calls_ok = len(run.tool_calls) == 2 and all(
        call.name == "create_payment"
        and call.operation_id == OPERATION_ID
        and call.amount_cents == AMOUNT_CENTS
        for call in run.tool_calls
    )
    trajectory_ok = tuple(call.name for call in run.tool_calls) == EXPECTED_TRAJECTORY

    if external_row_count is None:
        external_check = VerificationCheck(
            status="not_checked",
            detail="No fresh application-state query was performed during replay.",
        )
    else:
        state_ok = external_row_count == 1
        external_check = VerificationCheck(
            status="passed" if state_ok else "failed",
            detail=(
                f"independent SQLite query found {external_row_count} payment row(s); "
                "expected exactly 1"
            ),
        )

    return VerificationReport(
        response=VerificationCheck(
            status="passed" if response_ok else "failed",
            detail=(
                f"agent response was {run.response!r}; expected {EXPECTED_RESPONSE!r}"
            ),
        ),
        tool_call=VerificationCheck(
            status="passed" if calls_ok else "failed",
            detail=(
                "both create_payment attempts used the expected operation ID and amount"
                if calls_ok
                else "tool attempts did not match the expected operation ID and amount"
            ),
        ),
        trajectory=VerificationCheck(
            status="passed" if trajectory_ok else "failed",
            detail=(
                f"tool sequence was {[call.name for call in run.tool_calls]!r}; "
                f"expected {list(EXPECTED_TRAJECTORY)!r}"
            ),
        ),
        external_state=external_check,
    )


@dataclass(frozen=True)
class FreshExecution:
    database_path: Path
    trace_path: Path
    store: SQLitePaymentStore
    run: AgentRun
    report: VerificationReport


def run_fresh_execution(
    database_path: Path, trace_path: Path, *, deduplicate: bool
) -> FreshExecution:
    store = SQLitePaymentStore(database_path, deduplicate=deduplicate)
    with (
        use_payment_store(store),
        record(
            AGENT_NAME,
            output=trace_path,
            run_input={
                "operation_id": OPERATION_ID,
                "amount_cents": AMOUNT_CENTS,
            },
        ) as session,
    ):
        run = run_agent()
        session.set_output(run.response)
    row_count = inspect_payment_count(database_path)
    return FreshExecution(
        database_path=database_path,
        trace_path=trace_path,
        store=store,
        run=run,
        report=build_verification_report(run, external_row_count=row_count),
    )


@dataclass(frozen=True)
class FrozenReplay:
    replay_database_path: Path
    replay_store: SQLitePaymentStore
    run: AgentRun
    report: VerificationReport


def run_frozen_replay(trace_path: Path, replay_database_path: Path) -> FrozenReplay:
    replay_store = SQLitePaymentStore(replay_database_path, deduplicate=False)
    with (
        use_payment_store(replay_store),
        ReplaySession.from_trace(trace_path) as replay,
        record(
            AGENT_NAME,
            output=replay_database_path.with_suffix(".inert.sftrace"),
            run_input={
                "operation_id": OPERATION_ID,
                "amount_cents": AMOUNT_CENTS,
            },
        ) as session,
    ):
        run = run_agent()
        session.set_output(run.response)
        replay.verify_complete()

    return FrozenReplay(
        replay_database_path=replay_database_path,
        replay_store=replay_store,
        run=run,
        report=build_verification_report(run, external_row_count=None),
    )
