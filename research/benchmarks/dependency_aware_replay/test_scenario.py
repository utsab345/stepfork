from __future__ import annotations

from pathlib import Path

from research.benchmarks.dependency_aware_replay.scenario import (
    DEPENDENT_EFFECTS,
    DEPENDENT_TOOLS,
    INDEPENDENT_EFFECTS,
    INDEPENDENT_TOOLS,
    evaluate_scenario,
)


def test_v1_partial_effects_block_reordering_under_hardened_semantics(
    tmp_path: Path,
) -> None:
    result = evaluate_scenario(
        tmp_path,
        name="independent",
        baseline_order=("read_alpha", "read_beta", "read_gamma"),
        tools=INDEPENDENT_TOOLS,
        effects=INDEPENDENT_EFFECTS,
    )

    assert result.strict_replay_accepted == 1
    assert result.dependency_replay_accepted == 1
    assert result.strict_diff_equivalent == 1
    assert result.dependency_diff_passed == 1


def test_v1_partial_dependencies_do_not_prove_independence(
    tmp_path: Path,
) -> None:
    result = evaluate_scenario(
        tmp_path,
        name="dependent",
        baseline_order=("write_record", "read_record", "read_gamma"),
        tools=DEPENDENT_TOOLS,
        effects=DEPENDENT_EFFECTS,
        edge=("write_record", "read_record"),
    )

    assert result.strict_replay_accepted == 1
    assert result.dependency_replay_accepted == 1
    assert result.strict_diff_equivalent == 1
    assert result.dependency_diff_passed == 1

    accepted = {
        item.order for item in result.orders if item.dependency_replay == "passed"
    }
    assert accepted == {("write_record", "read_record", "read_gamma")}
