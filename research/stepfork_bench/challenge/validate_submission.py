"""Validate challenge submission structure; does not adjudicate behavior."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

CASE_KINDS = {"behavioral_mutation", "benign_implementation_change"}
OUTCOMES = {"violates_specification", "satisfies_specification"}
ROLES = {
    "task_author",
    "mutation_author",
    "independent_reviewer",
    "challenge_custodian",
}
VISIBILITIES = {
    "task_contract_and_baseline_only",
    "task_contract_only",
    "full_evaluator_visibility",
    "unknown",
}
PATCH_OPERATIONS = {"add", "replace", "remove", "move"}


def validate(payload: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["submission must be a JSON object"]
    for key in ("submission_id", "task_id"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            errors.append(f"{key} must be a non-empty string")
    if payload.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    contributor = payload.get("contributor")
    if not isinstance(contributor, dict):
        errors.append("contributor must be an object")
    elif any(
        not isinstance(contributor.get(key), str) or not contributor[key].strip()
        for key in ("contributor_id", "role", "evaluator_visibility", "attestation")
    ):
        errors.append("contributor metadata fields must be non-empty strings")
    else:
        if contributor["role"] not in ROLES:
            errors.append("contributor.role is unsupported")
        if contributor["evaluator_visibility"] not in VISIBILITIES:
            errors.append("contributor.evaluator_visibility is unsupported")
        if (
            contributor["role"] in {"mutation_author", "independent_reviewer"}
            and contributor["evaluator_visibility"] == "full_evaluator_visibility"
        ):
            errors.append(
                "mutation_author and independent_reviewer cannot declare "
                "full_evaluator_visibility"
            )
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("cases must be a non-empty array")
        return errors
    case_ids: set[str] = set()
    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{prefix} must be an object")
            continue
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            errors.append(f"{prefix}.case_id must be a non-empty string")
        elif case_id in case_ids:
            errors.append(f"duplicate case_id: {case_id}")
        else:
            case_ids.add(case_id)
        if case.get("kind") not in CASE_KINDS:
            errors.append(f"{prefix}.kind is unsupported")
        if case.get("expected_outcome") not in OUTCOMES:
            errors.append(f"{prefix}.expected_outcome is unsupported")
        if not isinstance(case.get("claim_ids"), list) or not case["claim_ids"]:
            errors.append(f"{prefix}.claim_ids must be a non-empty array")
        for key in ("rationale", "validity_assertion"):
            if not isinstance(case.get(key), str) or not case[key].strip():
                errors.append(f"{prefix}.{key} must be a non-empty string")
        if case.get("change_form") == "fixture_patch":
            patch = case.get("patch")
            if not isinstance(patch, list) or not patch:
                errors.append(f"{prefix}.patch must be a non-empty array")
            elif any(
                not isinstance(operation, dict)
                or not isinstance(operation.get("operation"), str)
                or not isinstance(operation.get("path"), str)
                for operation in patch
            ):
                errors.append(f"{prefix}.patch entries require operation and path")
            elif any(
                operation.get("operation") not in PATCH_OPERATIONS
                for operation in patch
            ):
                errors.append(f"{prefix}.patch operation is unsupported")
        elif case.get("change_form") != "code_change_reference":
            errors.append(f"{prefix}.change_form is unsupported")
        reproduction = case.get("reproduction")
        if not isinstance(reproduction, dict) or not all(
            isinstance(reproduction.get(key), str) and reproduction[key].strip()
            for key in ("command", "fixture_sha256")
        ):
            errors.append(f"{prefix}.reproduction requires command and fixture_sha256")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("submission", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.submission.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"cannot read valid JSON: {exc}")
    errors = validate(payload)
    if errors:
        print("Submission structure invalid:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Submission structure valid; behavioral adjudication is still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
