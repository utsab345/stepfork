"""Run the shared offline scorer cases through three external frameworks."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9_:./\\>-])"
    r"(?:[A-Za-z]:[\\/]|/)"
    r"(?:[^\s\"'<>|,;()\[\]{}]+[\\/])*"
    r"[^\s\"'<>|,;()\[\]{}]*"
)


def sanitize_text(value: str) -> str:
    value = value.replace(str(ROOT), "<repo>")
    value = value.replace("<repo>/stepfork/", "<repo>/")
    value = re.sub(r"/tmp/stepfork-[A-Za-z0-9_.-]+", "<temp>", value)
    value = re.sub(
        r"\beval-[A-Za-z0-9_-]+-\d{4}-\d{2}-\d{2}T[\d:.+-]+\b", "eval-sanitized", value
    )
    value = re.sub(r"\beval-[A-Za-z0-9_-]+\b", "eval-sanitized", value)
    value = _ABSOLUTE_PATH.sub("<absolute-path>", value)
    return value


def sanitize_json(value: Any) -> Any:
    if isinstance(value, dict):
        sanitized = {}
        for key, item in value.items():
            if key in {"evalId", "eval_id"}:
                sanitized[key] = "eval-sanitized"
            elif key in {"timestamp", "createdAt", "updatedAt"}:
                sanitized[key] = "<sanitized-timestamp>"
            elif key in {"basePath", "outputPath"}:
                sanitized[key] = "<sanitized-output-path>"
            else:
                sanitized[key] = sanitize_json(item)
        return sanitized
    if isinstance(value, list):
        return [sanitize_json(item) for item in value]
    if isinstance(value, str):
        return sanitize_text(value)
    return value


def run_process(
    command: list[str], *, env: dict[str, str]
) -> tuple[dict[str, Any], int]:
    started = time.perf_counter_ns()
    proc = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
    elapsed = time.perf_counter_ns() - started
    return (
        {
            "command": sanitize_text(shlex.join(command)),
            "exit_code": proc.returncode,
            "wall_runtime_ns": elapsed,
            "stdout": sanitize_text(proc.stdout),
            "stderr": sanitize_text(proc.stderr),
        },
        proc.returncode,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "comparison_results.json")
    parser.add_argument("--raw-dir", type=Path, default=HERE / "raw")
    args = parser.parse_args()
    py = os.environ.get("STEPFORK_BASELINE_PYTHON", sys.executable)
    promptfoo = shlex.split(os.environ.get("PROMPTFOO_COMMAND", "promptfoo"))
    args.raw_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PROMPTFOO_DISABLE_UPDATE_CHECK"] = "1"

    runs: dict[str, Any] = {}
    failed = False
    for name, adapter in (
        ("deepeval", "deepeval_adapter.py"),
        ("inspect_ai", "inspect_adapter.py"),
    ):
        raw_path = args.raw_dir / f"{name}.json"
        process, code = run_process(
            [py, str(HERE / adapter), "--output", str(raw_path)], env=env
        )
        process["adapter_result"] = (
            sanitize_json(json.loads(raw_path.read_text(encoding="utf-8")))
            if raw_path.exists()
            else None
        )
        runs[name] = process
        failed |= code != 0 or process["adapter_result"] is None

    promptfoo_path = args.raw_dir / "promptfoo.json"
    promptfoo_cmd = [
        *promptfoo,
        "eval",
        "-c",
        str(HERE / "promptfooconfig.yaml"),
        "--no-share",
        "--no-cache",
        "--no-write",
        "--no-progress-bar",
        "--output",
        str(promptfoo_path),
    ]
    process, code = run_process(promptfoo_cmd, env=env)
    prompt_result = (
        sanitize_json(json.loads(promptfoo_path.read_text(encoding="utf-8")))
        if promptfoo_path.exists()
        else None
    )
    if prompt_result is not None:
        promptfoo_path.write_text(
            json.dumps(prompt_result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    process["adapter_result"] = prompt_result
    # Promptfoo exits nonzero when an expected-to-fail assertion fails. That is
    # the correct test decision; correctness is checked case by case below.
    if prompt_result is not None:
        prompt_cases = []
        for result in prompt_result["results"]["results"]:
            test = result["testCase"]
            prompt_cases.append(
                {
                    "case_id": test["description"],
                    "decision": bool(result["success"]),
                }
            )
        process["case_decisions"] = prompt_cases
        prompt_expected = {
            case["case_id"]: case["expected_decision"]
            for case in json.loads((HERE / "cases.json").read_text(encoding="utf-8"))[
                "cases"
            ]
        }
        process["case_decisions_match_expected"] = all(
            row["decision"] == prompt_expected[row["case_id"]] for row in prompt_cases
        )
        failed |= not process["case_decisions_match_expected"]
    else:
        failed = True
    # Exit 100 is Promptfoo's expected signal for one failed test assertion;
    # other nonzero exit codes are treated as execution errors.
    process["exit_code_is_expected_test_failure"] = code == 100
    failed |= code not in (0, 100)
    runs["promptfoo"] = process

    version_process, version_code = run_process([*promptfoo, "--version"], env=env)
    promptfoo_version = None
    if version_code == 0:
        version_lines = [
            line.strip()
            for line in version_process["stdout"].splitlines()
            if re.fullmatch(r"\d+\.\d+\.\d+", line.strip())
        ]
        promptfoo_version = version_lines[-1] if version_lines else None

    case_file = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    summary = {
        "experiment": "offline deterministic JSON subset scorer comparison",
        "configuration_version": "1.0",
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "promptfoo_version": promptfoo_version,
        },
        "task_id": case_file["task_id"],
        "oracle": case_file["oracle"],
        "cases": [
            {"case_id": item["case_id"], "expected_decision": item["expected_decision"]}
            for item in case_file["cases"]
        ],
        "method_limits": [
            "This compares scorer behavior on precomputed outputs only.",
            (
                "It does not compare agent execution, tracing, trajectory checks, "
                "or mutation generation."
            ),
            (
                "The oracle and expected labels are maintainer-authored; this is "
                "not independent ground truth."
            ),
            (
                "Runtime includes framework process startup and must not be read "
                "as evaluator-only performance."
            ),
        ],
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(sanitize_json(summary), indent=2) + "\n",
        encoding="utf-8",
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
