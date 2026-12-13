"""Run the exploratory dependency-aware replay matrix and write results."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from research.benchmarks.dependency_aware_replay.scenario import evaluate


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        results = evaluate(Path(directory))
    output = Path(__file__).with_name("results.json")
    output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    for scenario in results["scenarios"]:
        print(
            f"{scenario['name']}: strict replay "
            f"{scenario['strict_replay_accepted']}/6, dependency replay "
            f"{scenario['dependency_replay_accepted']}/6, strict diff "
            f"{scenario['strict_diff_equivalent']}/6, dependency diff "
            f"{scenario['dependency_diff_passed']}/6"
        )


if __name__ == "__main__":
    main()
