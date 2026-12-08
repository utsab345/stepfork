"""Run the offline order-agent demo in an isolated temporary workspace."""

from __future__ import annotations

import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from stepfork import record

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
QUICKSTART = REPOSITORY_ROOT / "examples" / "quickstart"
BUGGY_EXPECTATION = {
    "order_id": "ORD-1001",
    "should_notify": False,
    "carrier": "FedEx",
}
FIXED_EXPECTATION = {
    "order_id": "ORD-1001",
    "should_notify": True,
    "carrier": "FedEx",
}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="stepfork-terminal-demo-") as path:
        workspace = Path(path)
        agent_path = workspace / "agent.py"
        shutil.copy2(QUICKSTART / "agent.py", agent_path)
        shutil.copy2(QUICKSTART / "expected.json", workspace / "expected.json")
        agent = _load_agent(agent_path)
        environment = os.environ.copy()
        existing_pythonpath = environment.get("PYTHONPATH")
        pythonpath = [str(workspace), str(REPOSITORY_ROOT)]
        if existing_pythonpath:
            pythonpath.append(existing_pythonpath)
        environment["PYTHONPATH"] = os.pathsep.join(pythonpath)

        print("STEPFORK  |  FROM ORDER BUG TO PYTEST REGRESSION", flush=True)
        print("Offline fixture • fresh temporary workspace • no API keys", flush=True)
        print("\nThe bug: shipped orders are not notified.\n", flush=True)
        _show_bug(agent_path)
        _pause()

        failure_trace = workspace / "order-failure.sftrace"
        fixed_trace = workspace / "order-fixed.sftrace"
        buggy_result = _record_run(agent.run_agent, failure_trace, "buggy")
        fixed_result = _record_run(
            agent.run_agent_fixed,
            fixed_trace,
            "corrected",
        )
        if buggy_result != BUGGY_EXPECTATION or fixed_result != FIXED_EXPECTATION:
            raise RuntimeError("quickstart agent did not produce expected demo results")
        print(
            "\nRecorded two real runs. The only behavior change is should_notify.",
            flush=True,
        )
        _pause()

        print("\n[Inspect the recorded trace]", flush=True)
        _run_cli(
            ["inspect", "order-failure.sftrace"],
            cwd=workspace,
            environment=environment,
            expected=0,
        )
        _pause()

        print("\n[Frozen replay uses the recorded tool result]", flush=True)
        _run_cli(
            [
                "replay",
                "order-failure.sftrace",
                "--entrypoint",
                "agent:run_agent",
                "--mode",
                "frozen",
            ],
            cwd=workspace,
            environment=environment,
            expected=0,
        )
        _pause()

        print("\n[Compare buggy and corrected behavior]", flush=True)
        _run_cli(
            ["diff", "order-failure.sftrace", "order-fixed.sftrace"],
            cwd=workspace,
            environment=environment,
            expected=1,
        )
        _pause()

        print("\n[Export and run the regression test]", flush=True)
        _run_cli(
            [
                "export",
                "order-failure.sftrace",
                "--pytest",
                "--entrypoint",
                "agent:run_agent",
                "--expect-output",
                "expected.json",
                "--output",
                "test_order_regression.py",
            ],
            cwd=workspace,
            environment=environment,
            expected=0,
        )
        print("\nThe exported test uses the corrected expected output.", flush=True)
        _run_pytest(workspace, environment, expected=1)
        _pause()

        print("\n[Correct the bug in the temporary copy]", flush=True)
        _fix_temporary_agent(agent_path)
        _show_bug(agent_path, label="Corrected temporary agent")
        print("\nRun the SAME generated test again:", flush=True)
        _run_pytest(workspace, environment, expected=0)
        print("\nDEMO COMPLETE  |  buggy: FAIL  |  corrected: PASS", flush=True)
        print("The temporary workspace is removed when this script exits.", flush=True)
        _pause()
    return 0


def _load_agent(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("terminal_demo_agent", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load demo agent from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record_run(
    agent_function: Callable[[], dict[str, Any]],
    trace_path: Path,
    label: str,
) -> dict[str, Any]:
    with record("order-agent", output=trace_path) as session:
        result = agent_function()
        session.set_output(result)
    print(f"Recorded {label} run: {trace_path.name} -> {result}", flush=True)
    if not isinstance(result, dict):
        raise RuntimeError("order agent returned a non-object result")
    return result


def _show_bug(path: Path, *, label: str = "Buggy agent") -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(
        index for index, line in enumerate(lines) if line.startswith("def run_agent(")
    )
    end = next(
        index
        for index in range(start + 1, len(lines))
        if lines[index].startswith("def run_agent_fixed(")
    )
    print(f"{label} (`agent.py`):", flush=True)
    for line in lines[start:end]:
        print(line, flush=True)


def _fix_temporary_agent(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    buggy_line = 'should_notify = status["status"] == "delivered"'
    fixed_line = 'should_notify = status["status"] == "shipped"'
    buggy_doc = '"""Buggy implementation: notifies only once an order is delivered."""'
    fixed_doc = '"""Corrected implementation: notifies when the order ships."""'
    if source.count(buggy_line) != 1 or source.count(buggy_doc) != 1:
        raise RuntimeError("expected the quickstart bug in the temporary agent")
    corrected = source.replace(buggy_line, fixed_line).replace(buggy_doc, fixed_doc)
    path.write_text(corrected, encoding="utf-8")
    print("\nCorrected only the temporary copy: delivered -> shipped.", flush=True)


def _run_cli(
    arguments: list[str],
    *,
    cwd: Path,
    environment: dict[str, str],
    expected: int,
) -> None:
    command = [sys.executable, "-m", "stepfork", *arguments]
    print(f"$ python -m stepfork {shlex.join(arguments)}", flush=True)
    completed = subprocess.run(command, cwd=cwd, env=environment, check=False)
    if completed.returncode != expected:
        raise RuntimeError(
            f"stepfork {arguments[0]} returned {completed.returncode}; "
            f"expected {expected}"
        )


def _run_pytest(
    workspace: Path,
    environment: dict[str, str],
    *,
    expected: int,
) -> None:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--tb=short",
        "test_order_regression.py",
    ]
    print("$ python -m pytest -q --tb=short test_order_regression.py", flush=True)
    completed = subprocess.run(
        command,
        cwd=workspace,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
    )
    sys.stdout.write(completed.stdout)
    if completed.stderr:
        sys.stderr.write(completed.stderr)
    if completed.returncode != expected:
        raise RuntimeError(
            f"pytest returned {completed.returncode}; expected {expected}"
        )
    if expected == 1 and "behavior mismatch" not in completed.stdout:
        raise RuntimeError("buggy regression test failed for an unexpected reason")


def _pause() -> None:
    if sys.stdin.isatty():
        input("\nPress Enter to continue...")


if __name__ == "__main__":
    raise SystemExit(main())
