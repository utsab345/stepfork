from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from typer.testing import CliRunner

from stepfork import record, trace_tool
from stepfork.cli.main import app
from stepfork.dependency import (
    DependencyEdge,
    DependencyMetadataError,
    DependencyType,
    ToolEffect,
    TraceDependencyMetadata,
    write_dependency_metadata,
)
from stepfork.replay import (
    ReplayDependencyError,
    ReplayExhaustedError,
    ReplayMismatchError,
    ReplaySession,
)
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import Trace
from stepfork.trace.integrity import INTEGRITY_FILE

runner = CliRunner()


@trace_tool(name="alpha")
def alpha() -> dict[str, str]:
    return {"name": "alpha"}


@trace_tool(name="beta")
def beta() -> dict[str, str]:
    return {"name": "beta"}


@trace_tool(name="outer")
def outer() -> dict[str, str]:
    return alpha()


@trace_tool(name="update_account")
def update_account() -> dict[str, bool]:
    return {"updated": True}


@trace_tool(name="read_account")
def read_account() -> dict[str, int]:
    return {"balance": 10}


def _record(path: Path, action: object) -> None:
    with record("dependency-agent", output=path):
        action()  # type: ignore[operator]


def _write_metadata(path: Path, effects: dict[str, ToolEffect]) -> None:
    calls = extract_recorded_calls(Trace.load(path))
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={call.call_event_id: effects[call.label] for call in calls}
        ),
    )


def _independent_bundle(tmp_path: Path) -> Path:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (alpha(), beta()))
    _write_metadata(
        path,
        {
            "alpha": ToolEffect(reads=("a",), read_only=True),
            "beta": ToolEffect(reads=("b",), read_only=True),
        },
    )
    return path


def test_independent_reordering_is_allowed(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with ReplaySession.from_trace(path, comparison="dependency-aware") as replay:
        assert beta() == {"name": "beta"}
        assert alpha() == {"name": "alpha"}
        replay.verify_complete()

    assert [(call.index, call.label) for call in replay.matched] == [
        (1, "beta"),
        (0, "alpha"),
    ]
    assert replay.pending == 0
    assert replay.summary.remaining == ()


def test_strict_replay_rejects_reordering(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with (
        pytest.raises(ReplayMismatchError),
        ReplaySession.from_trace(path, mode="frozen"),
    ):
        beta()


def test_dependent_reordering_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (update_account(), read_account()))
    _write_metadata(
        path,
        {
            "update_account": ToolEffect(
                writes=("account",), idempotent=True, complete=True
            ),
            "read_account": ToolEffect(reads=("account",), read_only=True),
        },
    )

    with (
        pytest.raises(ReplayDependencyError, match=r"requires unconsumed|declared"),
        ReplaySession.from_trace(path, comparison="dependency-aware"),
    ):
        read_account()


def test_unknown_effects_block_reordering(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (alpha(), beta()))

    with (
        pytest.raises(ReplayDependencyError, match="cannot be proven independent"),
        ReplaySession.from_trace(path, comparison="dependency-aware"),
    ):
        beta()


def test_empty_effects_block_reordering(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (alpha(), beta()))
    _write_metadata(path, {"alpha": ToolEffect(), "beta": ToolEffect()})

    with (
        pytest.raises(ReplayDependencyError, match="cannot be proven independent"),
        ReplaySession.from_trace(path, comparison="dependency-aware"),
    ):
        beta()


def test_explicit_dependency_is_enforced(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (alpha(), beta()))
    calls = extract_recorded_calls(Trace.load(path))
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            dependencies=[
                DependencyEdge(
                    source_call_id=calls[0].call_event_id,
                    target_call_id=calls[1].call_event_id,
                    dependency_type=DependencyType.EXPLICIT,
                )
            ]
        ),
    )

    with (
        pytest.raises(ReplayDependencyError),
        ReplaySession.from_trace(path, comparison="dependency-aware"),
    ):
        beta()


def test_dependency_on_hidden_nested_call_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (outer(), beta()))
    calls = extract_recorded_calls(Trace.load(path))
    inner_call = next(call for call in calls if call.label == "alpha")
    beta_call = next(call for call in calls if call.label == "beta")
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            dependencies=[
                DependencyEdge(
                    source_call_id=inner_call.call_event_id,
                    target_call_id=beta_call.call_event_id,
                    dependency_type=DependencyType.EXPLICIT,
                )
            ]
        ),
    )

    with pytest.raises(DependencyMetadataError, match="call hidden"):
        ReplaySession.from_trace(path, comparison="dependency-aware")


def test_missing_calls_are_reported_at_completion(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with (
        pytest.raises(ReplayMismatchError, match="ended before consuming"),
        ReplaySession.from_trace(path, comparison="dependency-aware") as replay,
    ):
        alpha()
        replay.verify_complete()


def test_extra_calls_are_exhausted(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with (
        pytest.raises(ReplayExhaustedError, match="already consumed"),
        ReplaySession.from_trace(path, comparison="dependency-aware"),
    ):
        alpha()
        beta()
        beta()


def test_dependency_aware_requires_frozen_mode(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with pytest.raises(ValueError, match="requires mode='frozen'"):
        ReplaySession.from_trace(path, mode="live", comparison="dependency-aware")


def test_dependency_aware_rejects_unknown_comparison(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    with pytest.raises(ValueError, match="comparison must be"):
        ReplaySession.from_trace(path, comparison="fuzzy")


_TARGETS = """
from stepfork import trace_tool

@trace_tool(name="alpha")
def alpha():
    return {"name": "alpha"}

@trace_tool(name="beta")
def beta():
    return {"name": "beta"}

@trace_tool(name="update_account")
def update_account():
    return {"updated": True}

@trace_tool(name="read_account")
def read_account():
    return {"balance": 10}

def reversed_independent():
    beta()
    alpha()

def reversed_dependent():
    read_account()
    update_account()
"""


def _write_targets(directory: Path) -> None:
    package = directory / "dependency_targetpkg"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "targets.py").write_text(
        textwrap.dedent(_TARGETS), encoding="utf-8"
    )


def test_replay_cli_dependency_aware_allows_independent_reordering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _independent_bundle(tmp_path)
    _write_targets(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app,
        [
            "replay",
            str(path),
            "--entrypoint",
            "dependency_targetpkg.targets:reversed_independent",
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 0
    assert "COMPLETED" in result.stdout


def test_replay_cli_dependency_aware_rejects_dependent_reordering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "trace.sftrace"
    _record(path, lambda: (update_account(), read_account()))
    _write_metadata(
        path,
        {
            "update_account": ToolEffect(
                writes=("account",), idempotent=True, complete=True
            ),
            "read_account": ToolEffect(reads=("account",), read_only=True),
        },
    )
    _write_targets(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app,
        [
            "replay",
            str(path),
            "--entrypoint",
            "dependency_targetpkg.targets:reversed_dependent",
            "--comparison",
            "dependency-aware",
        ],
    )

    assert result.exit_code == 1
    assert "DIVERGED" in result.stdout


def test_replay_cli_rejects_invalid_comparison(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)

    result = runner.invoke(
        app,
        [
            "replay",
            str(path),
            "--entrypoint",
            "dependency_targetpkg.targets:reversed_independent",
            "--comparison",
            "fuzzy",
        ],
    )

    assert result.exit_code == 2
    assert "must be 'strict' or 'dependency-aware'" in result.stdout


def test_replay_rejects_unverified_sidecar_by_default(tmp_path: Path) -> None:
    path = _independent_bundle(tmp_path)
    (path / INTEGRITY_FILE).unlink()

    with pytest.raises(DependencyMetadataError, match="cannot be verified"):
        ReplaySession.from_trace(path, comparison="dependency-aware")

    with ReplaySession.from_trace(
        path,
        comparison="dependency-aware",
        allow_unverified_dependency_metadata=True,
    ) as replay:
        assert beta() == {"name": "beta"}
        assert alpha() == {"name": "alpha"}
        replay.verify_complete()
