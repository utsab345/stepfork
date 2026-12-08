from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from research.incident_to_ci.agent import (
    INCIDENT_CUSTOMER_ID,
    INCIDENT_EMAIL,
    record_incident,
    reset_tool_observations,
    run_fixed_agent,
    tool_body_call_count,
)
from research.incident_to_ci.sanitizer import (
    SanitizationError,
    SanitizationRules,
    sanitize_trace_bundle,
)
from research.incident_to_ci.workflow import (
    EXPECTED_OUTPUT,
    SANITIZATION_RULES,
    build_incident_artifacts,
    generate_regression_test,
)
from stepfork.export.receipt import bundle_digest
from stepfork.replay import ReplaySession
from stepfork.trace.integrity import IntegrityStatus, verify_bundle_integrity
from stepfork.trace.redaction import SanitizationMetadata
from stepfork.trace.storage import load_trace, save_trace


def _run_pytest(test_path: Path, *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            str(test_path),
        ],
        cwd=cwd,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )


def test_synthetic_incident_to_ci_workflow_is_reproducible_and_sanitized(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "workflow"
    artifacts = build_incident_artifacts(output_dir)
    original_digest = bundle_digest(artifacts.source_trace)
    original_trace = load_trace(artifacts.source_trace)
    sanitized_trace = load_trace(artifacts.sanitized_trace)
    sanitized_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in artifacts.sanitized_trace.rglob("*")
        if path.is_file()
    )

    assert original_trace.events[-1].model_dump(mode="json")["output"] == {
        "status": "payment_confirmed"
    }
    assert sanitized_trace.events[-1].model_dump(mode="json")["output"] == {
        "status": "payment_confirmed"
    }
    assert bundle_digest(artifacts.source_trace) == original_digest
    assert INCIDENT_EMAIL not in sanitized_text
    assert INCIDENT_CUSTOMER_ID not in sanitized_text
    generated_test_text = artifacts.generated_test.read_text(encoding="utf-8")
    report_text = artifacts.report.read_text(encoding="utf-8")
    assert INCIDENT_EMAIL not in generated_test_text
    assert INCIDENT_CUSTOMER_ID not in generated_test_text
    assert INCIDENT_EMAIL not in report_text
    assert INCIDENT_CUSTOMER_ID not in report_text
    assert "<EMAIL_1>" in sanitized_text
    assert "<ACCOUNT_1>" in sanitized_text
    assert verify_bundle_integrity(artifacts.sanitized_trace).status is (
        IntegrityStatus.VERIFIED
    )
    sanitized_metadata = json.loads(
        (artifacts.sanitized_trace / "redactions.json").read_text(encoding="utf-8")
    )["sanitization"]
    assert sanitized_metadata["source_bundle_sha256"] == bundle_digest(
        artifacts.source_trace
    )
    assert sanitized_metadata["placeholder_tokens"] == [
        "<ACCOUNT_1>",
        "<EMAIL_1>",
    ]
    report = json.loads(artifacts.report.read_text(encoding="utf-8"))
    assert report["external_state_verification"]["status"] == "not_checked"
    assert report["source_trace_sha256"] == artifacts.sanitization.source_bundle_sha256
    assert 'EXTERNAL_STATE_VERIFICATION = "not_checked"' in generated_test_text

    reset_tool_observations()
    with ReplaySession.from_trace(artifacts.sanitized_trace, mode="frozen") as replay:
        assert run_fixed_agent() == EXPECTED_OUTPUT
        replay.verify_complete()
    assert tool_body_call_count() == 0

    repeated_path = output_dir / "incident-sanitized-repeat.sftrace"
    sanitize_trace_bundle(artifacts.source_trace, repeated_path, SANITIZATION_RULES)
    for relative_path in (
        path.relative_to(artifacts.sanitized_trace)
        for path in artifacts.sanitized_trace.rglob("*")
        if path.is_file()
    ):
        assert (artifacts.sanitized_trace / relative_path).read_bytes() == (
            repeated_path / relative_path
        ).read_bytes()
    assert not list(output_dir.glob(".incident-sanitized.sftrace.sanitize-*"))


def test_sanitization_failure_keeps_source_and_cleans_staging_paths(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    source_digest = bundle_digest(source_path)
    trace = load_trace(source_path)

    with pytest.raises(SanitizationError, match="remain after sanitization"):
        sanitize_trace_bundle(
            source_path,
            output_path,
            SanitizationRules(
                sensitive_fields=frozenset(),
                value_replacements={trace.run_id: "<RUN_ID>"},
            ),
        )

    assert bundle_digest(source_path) == source_digest
    assert not output_path.exists()
    assert not list(tmp_path.glob(".sanitized.sftrace.sanitize-*"))


def test_final_source_digest_failure_does_not_publish_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    original_digest = bundle_digest(source_path)
    real_bundle_digest = bundle_digest
    source_digest_calls = 0

    def fail_final_source_digest(path: Path) -> str:
        nonlocal source_digest_calls
        digest = real_bundle_digest(path)
        if path == source_path:
            source_digest_calls += 1
            if source_digest_calls == 2:
                return "0" * 64
        return digest

    monkeypatch.setattr(
        "research.incident_to_ci.sanitizer.bundle_digest",
        fail_final_source_digest,
    )

    with pytest.raises(SanitizationError, match="source trace changed during"):
        sanitize_trace_bundle(
            source_path,
            output_path,
            SANITIZATION_RULES,
        )

    assert source_digest_calls == 2
    assert real_bundle_digest(source_path) == original_digest
    assert not output_path.exists()
    assert not list(tmp_path.glob(".sanitized.sftrace.sanitize-*"))


def test_existing_output_path_is_rejected_without_modification(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    original_digest = bundle_digest(source_path)
    output_path.mkdir()
    marker = output_path / "keep.txt"
    marker.write_text("existing output", encoding="utf-8")

    with pytest.raises(SanitizationError, match="output bundle already exists"):
        sanitize_trace_bundle(
            source_path,
            output_path,
            SANITIZATION_RULES,
        )

    assert marker.read_text(encoding="utf-8") == "existing output"
    assert bundle_digest(source_path) == original_digest
    assert not list(tmp_path.glob(".sanitized.sftrace.sanitize-*"))


def test_trusted_existing_placeholder_is_reserved_and_repeat_sanitization_is_safe(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    first_sanitized_path = tmp_path / "first-sanitized.sftrace"
    second_sanitized_path = tmp_path / "second-sanitized.sftrace"
    record_incident(source_path)
    original = load_trace(source_path)
    original_digest = bundle_digest(source_path)
    save_trace(
        original,
        source_path,
        overwrite=True,
        sanitization=SanitizationMetadata(
            source_bundle_sha256=original_digest,
            placeholder_tokens=["<EMAIL_1>"],
        ),
    )
    trusted_source_digest = bundle_digest(source_path)

    rules = SanitizationRules(frozenset({"email"}), {})
    sanitize_trace_bundle(source_path, first_sanitized_path, rules)
    first_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in first_sanitized_path.rglob("*")
        if path.is_file()
    )
    assert INCIDENT_EMAIL not in first_text
    assert "<EMAIL_1>" in first_text
    assert "<EMAIL_2>" in first_text
    first_metadata = json.loads(
        (first_sanitized_path / "redactions.json").read_text(encoding="utf-8")
    )["sanitization"]
    assert first_metadata["placeholder_tokens"] == ["<EMAIL_1>", "<EMAIL_2>"]
    assert first_metadata["source_bundle_sha256"] == trusted_source_digest

    sanitize_trace_bundle(first_sanitized_path, second_sanitized_path, rules)
    assert load_trace(second_sanitized_path) == load_trace(first_sanitized_path)
    second_metadata = json.loads(
        (second_sanitized_path / "redactions.json").read_text(encoding="utf-8")
    )["sanitization"]
    assert second_metadata["placeholder_tokens"] == ["<EMAIL_1>", "<EMAIL_2>"]
    assert second_metadata["source_bundle_sha256"] == bundle_digest(
        first_sanitized_path
    )
    assert bundle_digest(source_path) == trusted_source_digest


def test_raw_value_in_placeholder_metadata_is_not_trusted(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    original = load_trace(source_path)
    original_digest = bundle_digest(source_path)
    save_trace(
        original,
        source_path,
        overwrite=True,
        sanitization=SanitizationMetadata(
            source_bundle_sha256=original_digest,
            placeholder_tokens=[INCIDENT_EMAIL],
        ),
    )
    metadata_source_digest = bundle_digest(source_path)

    sanitize_trace_bundle(
        source_path,
        output_path,
        SanitizationRules(frozenset({"email"}), {}),
    )

    output_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_path.rglob("*")
        if path.is_file()
    )
    assert INCIDENT_EMAIL not in output_text
    assert "<EMAIL_1>" in output_text
    assert bundle_digest(source_path) == metadata_source_digest
    assert verify_bundle_integrity(output_path).status is IntegrityStatus.VERIFIED


def test_placeholder_collision_fails_before_output_and_preserves_source(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    original_digest = bundle_digest(source_path)

    with pytest.raises(SanitizationError, match="share a placeholder"):
        sanitize_trace_bundle(
            source_path,
            output_path,
            SanitizationRules(
                frozenset(),
                {
                    "first-secret": "<VALUE_1>",
                    "second-secret": "<VALUE_1>",
                },
            ),
        )

    assert bundle_digest(source_path) == original_digest
    assert not output_path.exists()
    assert not list(output_path.parent.glob(".sanitized.sftrace.sanitize-*"))


def test_sanitizer_refuses_to_drop_fork_provenance(tmp_path: Path) -> None:
    source_path = tmp_path / "source.sftrace"
    record_incident(source_path)
    (source_path / "fork.json").write_text("{}", encoding="utf-8")

    with pytest.raises(SanitizationError, match="fork and evidence sidecars"):
        sanitize_trace_bundle(
            source_path,
            tmp_path / "sanitized.sftrace",
            SANITIZATION_RULES,
        )


def test_sanitizer_rejects_sensitive_rules_for_protected_trace_fields(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.sftrace"
    output_path = tmp_path / "sanitized.sftrace"
    record_incident(source_path)
    trace = load_trace(source_path)
    trace = trace.model_copy(
        update={
            "run_id": INCIDENT_EMAIL,
            "events": [
                event.model_copy(update={"run_id": INCIDENT_EMAIL})
                for event in trace.events
            ],
        }
    )
    save_trace(trace, source_path, overwrite=True)
    source_digest = bundle_digest(source_path)

    with pytest.raises(SanitizationError, match="protected trace structure"):
        sanitize_trace_bundle(
            source_path,
            output_path,
            SanitizationRules(frozenset({"run_id"}), {}),
        )

    assert bundle_digest(source_path) == source_digest
    assert not output_path.exists()


def test_generated_pytest_runs_from_clean_directory_and_detects_regression(
    tmp_path: Path,
) -> None:
    artifacts = build_incident_artifacts(tmp_path / "generated")
    clean_dir = tmp_path / "clean"
    clean_dir.mkdir()
    clean_trace = clean_dir / "incident-sanitized.sftrace"
    shutil.copytree(artifacts.sanitized_trace, clean_trace)
    fixed_test = clean_dir / "test_incident_regression.py"
    shutil.copy2(artifacts.generated_test, fixed_test)

    fixed_result = _run_pytest(fixed_test, cwd=clean_dir)

    assert fixed_result.returncode == 0, fixed_result.stdout + fixed_result.stderr
    assert "1 passed" in fixed_result.stdout

    regression_test = clean_dir / "test_controlled_regression.py"
    generate_regression_test(
        clean_trace,
        regression_test,
        entrypoint="research.incident_to_ci.agent:run_regressed_agent",
    )
    regression_result = _run_pytest(regression_test, cwd=clean_dir)

    assert regression_result.returncode != 0
    assert "AssertionError" in regression_result.stdout
    assert "unable_to_confirm" in regression_result.stdout
