from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from research.stepfork_bench.challenge.validate_submission import validate
from research.stepfork_bench.external_baselines.run_comparison import (
    sanitize_json,
    sanitize_text,
)


def test_challenge_submission_template_is_structurally_valid() -> None:
    template_path = (
        Path(__file__).resolve().parents[2]
        / "research/stepfork_bench/challenge/submission_template.json"
    )
    template: Any = json.loads(template_path.read_text(encoding="utf-8"))
    assert validate(template) == []


def test_challenge_validator_rejects_duplicate_and_unlabeled_cases() -> None:
    payload: Any = {
        "schema_version": "1.0",
        "submission_id": "s-1",
        "task_id": "t-1",
        "contributor": {
            "contributor_id": "researcher-x",
            "role": "mutation_author",
            "evaluator_visibility": "task_contract_only",
            "attestation": "self-reported",
        },
        "cases": [
            {
                "case_id": "same",
                "kind": "behavioral_mutation",
                "change_form": "fixture_patch",
                "patch": [{"operation": "remove", "path": "events[1]"}],
                "expected_outcome": "violates_specification",
                "claim_ids": ["claim-a"],
                "rationale": "Breaks the required action.",
                "validity_assertion": "Still a valid fixture trace.",
                "reproduction": {"command": "python run.py", "fixture_sha256": "abc"},
            },
            {
                "case_id": "same",
                "kind": "behavioral_mutation",
                "change_form": "fixture_patch",
                "patch": [{"operation": "remove", "path": "events[1]"}],
                "expected_outcome": "unknown",
                "claim_ids": [],
                "rationale": "Duplicate fixture case.",
                "validity_assertion": "Validity not reviewed.",
                "reproduction": {"command": "python run.py", "fixture_sha256": "abc"},
            },
        ],
    }
    errors = validate(payload)
    assert any("duplicate case_id" in error for error in errors)
    assert any("expected_outcome" in error for error in errors)
    assert any("claim_ids" in error for error in errors)


def test_challenge_validator_rejects_role_visibility_mismatch() -> None:
    payload: Any = {
        "schema_version": "1.0",
        "submission_id": "s-unsupported",
        "task_id": "t-1",
        "contributor": {
            "contributor_id": "researcher-x",
            "role": "independent_reviewer",
            "evaluator_visibility": "full_evaluator_visibility",
            "attestation": "self-reported",
        },
        "cases": [
            {
                "case_id": "c-1",
                "kind": "benign_implementation_change",
                "change_form": "fixture_patch",
                "patch": [
                    {"operation": "replace", "path": "events[0].input", "value": {}}
                ],
                "expected_outcome": "satisfies_specification",
                "claim_ids": ["claim-a"],
                "rationale": "The behavior remains within the public contract.",
                "validity_assertion": "No task obligation is removed.",
                "reproduction": {"command": "python run.py", "fixture_sha256": "abc"},
            }
        ],
    }
    errors = validate(payload)
    assert any("cannot declare full_evaluator_visibility" in error for error in errors)


def test_external_evidence_sanitizes_host_paths_and_eval_ids() -> None:
    repo_path = Path(__file__).resolve().parents[2]
    text = (
        f"repo={repo_path}/research/stepfork_bench "
        "home=/home/reviewer/private/project "
        "worker=/mnt/runner/work/stepfork "
        r"windows=C:\Users\reviewer\stepfork "
        "temp=/tmp/stepfork-private-output "
        "eval-1vi-2026-12-06T16:44:25 "
        "https://example.test/docs/path"
    )
    sanitized = sanitize_text(text)
    assert "<repo>/research/stepfork_bench" in sanitized
    assert "stepfork-review-" not in sanitized
    assert "<absolute-path>" in sanitized
    assert "<temp>" in sanitized
    assert "eval-sanitized" in sanitized
    assert "https://example.test/docs/path" in sanitized
    for private_path in (
        str(repo_path),
        "/home/reviewer/private/project",
        "/mnt/runner/work/stepfork",
        r"C:\Users\reviewer\stepfork",
        "/tmp/stepfork-private-output",
    ):
        assert private_path not in sanitized
    assert sanitize_json(
        {
            "evalId": "eval-1vi-2026-12-06T16:44:25",
            "basePath": "/home/reviewer/research",
            "message": r"Windows path C:\Users\runner\output.json",
        }
    ) == {
        "evalId": "eval-sanitized",
        "basePath": "<sanitized-output-path>",
        "message": "Windows path <absolute-path>",
    }
