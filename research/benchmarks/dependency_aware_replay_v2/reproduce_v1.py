"""Safely rerun V1 fixtures without overwriting their historical results."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from research.benchmarks.dependency_aware_replay.scenario import evaluate


def _counts(results: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "name": item["name"],
            "strict_replay": item["strict_replay_accepted"],
            "dependency_replay": item["dependency_replay_accepted"],
            "strict_diff": item["strict_diff_equivalent"],
            "dependency_diff": item["dependency_diff_passed"],
        }
        for item in results["scenarios"]
    ]


def main() -> None:
    v1_dir = Path(__file__).parents[1] / "dependency_aware_replay"
    historical = json.loads((v1_dir / "results.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="stepfork-v1-rerun-") as directory:
        current = evaluate(Path(directory))

    print("Stored V1 historical results (unchanged):")
    print(json.dumps(_counts(historical), indent=2, sort_keys=True))
    print("V1 fixtures rerun under hardened effect semantics:")
    print(json.dumps(_counts(current), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
