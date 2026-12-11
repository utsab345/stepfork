from __future__ import annotations

from typing import Any

from research.experiments.phase2_pilot.harness import (
    evaluate_case,
    import_callable,
    load_tasks,
    normalize_result,
)

NEW = {
    "scheduling.conflict_detection.v1",
    "stateful_db.suspended_account_block.v1",
    "doc_extraction.invoice_fields.v1",
}


def _tasks() -> list[dict[str, Any]]:
    return [t for t in load_tasks() if t["task_id"] in NEW]


def test_new_tasks_present() -> None:
    ids = {t["task_id"] for t in _tasks()}
    assert ids == NEW


def test_reference_passes_all_oracles() -> None:
    for t in _tasks():
        mod = t["implementation"]["module"]
        ref = normalize_result(
            import_callable(mod, t["implementation"]["reference_callable"])()
        )
        rows = evaluate_case(t, t["variants"]["reference"], ref, ref)
        assert all(r.passed is True for r in rows), (t["task_id"], rows)


def test_buggy_detected_by_combined_spec() -> None:
    for t in _tasks():
        mod = t["implementation"]["module"]
        ref = normalize_result(
            import_callable(mod, t["implementation"]["reference_callable"])()
        )
        for v in t["variants"].get("buggy", []):
            obs = normalize_result(import_callable(mod, v["callable"])())
            rows = evaluate_case(t, v, ref, obs)
            by = {r.oracle: r.passed for r in rows}
            assert by["combined_stepfork_behavioral_spec"] is False, (
                t["task_id"],
                v["id"],
                by,
            )


def test_benign_passes_combined_spec() -> None:
    for t in _tasks():
        mod = t["implementation"]["module"]
        ref = normalize_result(
            import_callable(mod, t["implementation"]["reference_callable"])()
        )
        for v in t["variants"].get("benign", []):
            obs = normalize_result(import_callable(mod, v["callable"])())
            rows = evaluate_case(t, v, ref, obs)
            by = {r.oracle: r.passed for r in rows}
            assert by["combined_stepfork_behavioral_spec"] is True, (
                t["task_id"],
                v["id"],
                by,
            )
