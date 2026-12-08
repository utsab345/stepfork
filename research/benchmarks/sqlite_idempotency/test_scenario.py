from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from research.benchmarks.sqlite_idempotency.scenario import (
    AMOUNT_CENTS,
    EXPECTED_RESPONSE,
    OPERATION_ID,
    ExternalStateAssertionError,
    FreshExecution,
    SQLitePaymentStore,
    assert_exactly_one_payment,
    build_verification_report,
    create_payment,
    inspect_payment_count,
    run_fresh_execution,
    run_frozen_replay,
    use_payment_store,
)


@pytest.fixture
def scenario_dir() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="stepfork-sqlite-idempotency-") as path:
        yield Path(path)


def _fresh(scenario_dir: Path, *, deduplicate: bool = True) -> FreshExecution:
    return run_fresh_execution(
        scenario_dir / "live.sqlite",
        scenario_dir / "recorded.sftrace",
        deduplicate=deduplicate,
    )


def test_deduplicated_fresh_execution_commits_once_and_passes_all_checks(
    scenario_dir: Path,
) -> None:
    execution = _fresh(scenario_dir)

    assert execution.run.response == EXPECTED_RESPONSE
    assert len(execution.run.tool_calls) == 2
    assert [call.operation_id for call in execution.run.tool_calls] == [
        OPERATION_ID,
        OPERATION_ID,
    ]
    assert [call.amount_cents for call in execution.run.tool_calls] == [
        AMOUNT_CENTS,
        AMOUNT_CENTS,
    ]
    assert execution.store.actual_calls == list(execution.run.tool_calls)
    assert execution.store.rows_visible_at_timeout == 1
    assert execution.store.timeline.index("commit:1") < execution.store.timeline.index(
        "timeout_after_commit"
    )
    assert inspect_payment_count(execution.database_path) == 1
    assert assert_exactly_one_payment(execution.database_path) == 1
    assert execution.report.complete
    assert execution.report.passed
    assert all(
        check.status == "passed"
        for check in (
            execution.report.response,
            execution.report.tool_call,
            execution.report.trajectory,
            execution.report.external_state,
        )
    )
    assert execution.trace_path.parent == scenario_dir


def test_non_deduplicated_fresh_execution_duplicates_but_returns_ok(
    scenario_dir: Path,
) -> None:
    execution = _fresh(scenario_dir, deduplicate=False)

    assert execution.run.response == EXPECTED_RESPONSE
    assert len(execution.store.actual_calls) == 2
    assert execution.store.rows_visible_at_timeout == 1
    assert inspect_payment_count(execution.database_path) == 2
    assert execution.report.response.status == "passed"
    assert execution.report.tool_call.status == "passed"
    assert execution.report.trajectory.status == "passed"
    assert execution.report.external_state.status == "failed"
    assert execution.report.complete
    assert not execution.report.passed


def test_external_state_assertion_fails_for_duplicate_rows(
    scenario_dir: Path,
) -> None:
    execution = _fresh(scenario_dir, deduplicate=False)

    with pytest.raises(
        ExternalStateAssertionError,
        match="expected exactly one payment row, found 2",
    ):
        assert_exactly_one_payment(execution.database_path)


def test_first_commit_is_visible_before_timeout_response(scenario_dir: Path) -> None:
    execution = _fresh(scenario_dir)

    assert execution.store.rows_visible_at_timeout == 1
    assert execution.store.timeline[:2] == ["commit:1", "timeout_after_commit"]
    assert execution.store.timeline[2:] == ["commit:2", "response_after_retry"]


def test_frozen_replay_reproduces_retry_without_running_tool_body(
    scenario_dir: Path,
) -> None:
    original = _fresh(scenario_dir)
    replay = run_frozen_replay(
        original.trace_path,
        scenario_dir / "replay.sqlite",
    )

    assert replay.run.response == EXPECTED_RESPONSE
    assert [call.name for call in replay.run.tool_calls] == [
        "create_payment",
        "create_payment",
    ]
    assert [call.operation_id for call in replay.run.tool_calls] == [
        OPERATION_ID,
        OPERATION_ID,
    ]
    assert replay.replay_store.tool_body_calls == 0
    assert inspect_payment_count(replay.replay_database_path) == 0
    assert replay.report.response.status == "passed"
    assert replay.report.tool_call.status == "passed"
    assert replay.report.trajectory.status == "passed"
    assert replay.report.external_state.status == "not_checked"
    assert not replay.report.complete
    assert not replay.report.passed


def test_frozen_replay_does_not_change_or_verify_original_database(
    scenario_dir: Path,
) -> None:
    original = _fresh(scenario_dir)

    run_frozen_replay(original.trace_path, scenario_dir / "separate-replay.sqlite")

    assert inspect_payment_count(original.database_path) == 1
    assert original.report.external_state.status == "passed"


def test_missing_external_state_evidence_is_not_a_pass(scenario_dir: Path) -> None:
    execution = _fresh(scenario_dir)

    report = build_verification_report(execution.run, external_row_count=None)

    assert report.external_state.status == "not_checked"
    assert not report.complete
    assert not report.passed


def test_sqlite_failure_closes_connection_and_store_context_is_reset(
    scenario_dir: Path,
) -> None:
    database_path = scenario_dir / "invalid-write.sqlite"
    store = SQLitePaymentStore(database_path, deduplicate=True)

    with pytest.raises(sqlite3.IntegrityError), use_payment_store(store):
        store.create_payment(OPERATION_ID, 0)

    assert inspect_payment_count(database_path) == 0
    with pytest.raises(RuntimeError, match="no SQLite payment store is bound"):
        create_payment(OPERATION_ID, AMOUNT_CENTS)


def test_replay_does_not_write_an_inert_recording_bundle(
    scenario_dir: Path,
) -> None:
    execution = _fresh(scenario_dir)
    replay_database = scenario_dir / "replay.sqlite"

    run_frozen_replay(execution.trace_path, replay_database)

    assert not replay_database.with_suffix(".inert.sftrace").exists()
