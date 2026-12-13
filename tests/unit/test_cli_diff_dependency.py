from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from stepfork import record, trace_tool
from stepfork.cli.main import app
from stepfork.dependency import (
    ToolEffect,
    TraceDependencyMetadata,
    write_dependency_metadata,
)
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import Trace
from stepfork.trace.integrity import INTEGRITY_FILE
from stepfork.trace.storage import DEPENDENCIES_FILE

runner = CliRunner()


@trace_tool(name="alpha")
def alpha() -> dict[str, str]:
    return {"name": "alpha"}


@trace_tool(name="beta")
def beta() -> dict[str, str]:
    return {"name": "beta"}


@trace_tool(name="update_account")
def update_account() -> dict[str, bool]:
    return {"updated": True}


@trace_tool(name="read_account")
def read_account() -> dict[str, int]:
    return {"balance": 10}


def _record(path: Path, action: object) -> None:
    with record("cli-dependency-agent", output=path):
        action()  # type: ignore[operator]


def _write_metadata(path: Path, effects: dict[str, ToolEffect]) -> None:
    calls = extract_recorded_calls(Trace.load(path))
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={call.call_event_id: effects[call.label] for call in calls}
        ),
    )


def _independent_pair(tmp_path: Path) -> tuple[Path, Path]:
    baseline = tmp_path / "baseline.sftrace"
    candidate = tmp_path / "candidate.sftrace"
    _record(baseline, lambda: (alpha(), beta()))
    _record(candidate, lambda: (beta(), alpha()))
    for path in (baseline, candidate):
        _write_metadata(
            path,
            {
                "alpha": ToolEffect(reads=("a",), read_only=True),
                "beta": ToolEffect(reads=("b",), read_only=True),
            },
        )
    return baseline, candidate


def test_dependency_aware_cli_allows_independent_reordering(
    tmp_path: Path,
) -> None:
    baseline, candidate = _independent_pair(tmp_path)

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 0
    assert "Dependency-Aware" in result.stdout
    assert "PASSED" in result.stdout


def test_dependency_aware_cli_json_is_machine_readable(tmp_path: Path) -> None:
    baseline, candidate = _independent_pair(tmp_path)

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
            "--json",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["mode"] == "dependency-aware"
    assert payload["status"] == "passed"
    assert payload["equivalent"] is True
    assert payload["reordered"]
    assert all(call["allowed"] for call in payload["reordered"])


def test_strict_comparison_remains_the_default(tmp_path: Path) -> None:
    baseline, candidate = _independent_pair(tmp_path)

    result = runner.invoke(app, ["diff", str(baseline), str(candidate)])

    assert result.exit_code == 1
    assert "BEHAVIOR CHANGED" in result.stdout


def test_dependency_aware_cli_rejects_dependent_reordering(
    tmp_path: Path,
) -> None:
    baseline = tmp_path / "baseline.sftrace"
    candidate = tmp_path / "candidate.sftrace"
    _record(baseline, lambda: (update_account(), read_account()))
    _record(candidate, lambda: (read_account(), update_account()))
    for path in (baseline, candidate):
        _write_metadata(
            path,
            {
                "update_account": ToolEffect(
                    writes=("account",), idempotent=True, complete=True
                ),
                "read_account": ToolEffect(reads=("account",), read_only=True),
            },
        )

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 1
    assert "FAILED" in result.stdout
    assert "Dependency edge" in result.stdout or "FAIL" in result.stdout


def test_dependency_aware_cli_uncertain_exits_one(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.sftrace"
    candidate = tmp_path / "candidate.sftrace"
    _record(baseline, lambda: (alpha(), beta()))
    _record(candidate, lambda: (beta(), alpha()))

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 1
    assert "UNCERTAIN" in result.stdout


def test_dependency_aware_cli_invalid_sidecar_exits_two(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.sftrace"
    candidate = tmp_path / "candidate.sftrace"
    _record(baseline, lambda: (alpha(), beta()))
    _record(candidate, lambda: (beta(), alpha()))
    (baseline / DEPENDENCIES_FILE).write_text("{", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 2
    assert "Unable to run dependency-aware comparison" in result.stdout


def test_dependency_aware_cli_rejects_tampered_sidecar(tmp_path: Path) -> None:
    baseline, candidate = _independent_pair(tmp_path)
    sidecar = baseline / DEPENDENCIES_FILE
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    first_effect = next(iter(payload["effects"].values()))
    first_effect["read_only"] = False
    sidecar.write_text(json.dumps(payload), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 2
    assert "failed integrity" in result.stdout


def test_dependency_aware_cli_legacy_flag(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.sftrace"
    candidate = tmp_path / "candidate.sftrace"
    _record(baseline, lambda: (alpha(), beta()))
    _record(candidate, lambda: (alpha(), beta()))
    for path in (baseline, candidate):
        calls = extract_recorded_calls(Trace.load(path))
        payload = TraceDependencyMetadata(
            effects={
                calls[0].call_event_id: ToolEffect(
                    reads=("a",), read_only=True
                ),
                calls[1].call_event_id: ToolEffect(
                    reads=("b",), read_only=True
                ),
            }
        ).model_dump(mode="json", exclude_none=True)
        (path / DEPENDENCIES_FILE).write_text(
            json.dumps(payload), encoding="utf-8"
        )
        (path / INTEGRITY_FILE).unlink()

    blocked = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
        ],
    )
    allowed = runner.invoke(
        app,
        [
            "diff",
            str(baseline),
            str(candidate),
            "--comparison",
            "dependency-aware",
            "--allow-unverified-dependency-metadata",
        ],
    )

    assert blocked.exit_code == 2
    assert "cannot be verified" in blocked.stdout
    assert allowed.exit_code == 0
