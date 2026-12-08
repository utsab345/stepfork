"""Reproducible incident-to-CI artifact generation."""

from __future__ import annotations

import argparse
import ast
import json
from dataclasses import dataclass
from pathlib import Path

from research.incident_to_ci.agent import (
    INCIDENT_CUSTOMER_ID,
    record_incident,
)
from research.incident_to_ci.sanitizer import (
    SanitizationResult,
    SanitizationRules,
    sanitize_trace_bundle,
)
from stepfork.export.generator import generate_pytest_source
from stepfork.export.receipt import bundle_digest

EXPECTED_OUTPUT = {"status": "unable_to_confirm"}
EXPECTED_TRAJECTORY = {
    "sequence": ["lookup_customer", "lookup_customer"],
    "strict_sequence": True,
}
EXTERNAL_STATE_NOTE = (
    "Frozen replay substitutes the recorded tool outcomes and does not check "
    "external application state."
)
SANITIZATION_RULES = SanitizationRules(
    sensitive_fields=frozenset({"email", "customer_id"}),
    value_replacements={INCIDENT_CUSTOMER_ID: "<ACCOUNT_1>"},
)


@dataclass(frozen=True)
class IncidentArtifacts:
    """Paths and provenance for one generated synthetic incident."""

    source_trace: Path
    sanitized_trace: Path
    generated_test: Path
    report: Path
    sanitization: SanitizationResult


def generate_regression_test(
    trace_path: Path,
    test_path: Path,
    *,
    entrypoint: str = "research.incident_to_ci.agent:run_fixed_agent",
) -> Path:
    """Generate an offline pytest test using the existing Stepfork exporter."""
    project_root = Path(__file__).resolve().parents[2]
    source = generate_pytest_source(
        trace_path=trace_path,
        output_path=test_path,
        entrypoint=entrypoint,
        expectation=EXPECTED_OUTPUT,
        has_expectation=True,
        trajectory_expectation=EXPECTED_TRAJECTORY,
        mode="frozen",
        import_root=project_root,
    )
    source += (
        "\n\n"
        "# Frozen replay does not execute tools; this is not an external-state check.\n"
        'EXTERNAL_STATE_VERIFICATION = "not_checked"\n'
    )
    ast.parse(source, filename=str(test_path))
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(source, encoding="utf-8", newline="")
    return test_path


def build_incident_artifacts(output_dir: Path) -> IncidentArtifacts:
    """Record, sanitize, and export a complete synthetic incident workflow."""
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    source_trace = output_dir / "incident-source.sftrace"
    sanitized_trace = output_dir / "incident-sanitized.sftrace"
    generated_test = output_dir / "test_incident_regression.py"
    report_path = output_dir / "incident-report.json"

    record_incident(source_trace)
    source_digest_before = bundle_digest(source_trace)
    sanitization = sanitize_trace_bundle(
        source_trace,
        sanitized_trace,
        SANITIZATION_RULES,
    )
    if bundle_digest(source_trace) != source_digest_before:
        raise RuntimeError("source incident trace changed during workflow")
    generate_regression_test(sanitized_trace, generated_test)
    report = {
        "external_state_verification": {
            "status": "not_checked",
            "reason": EXTERNAL_STATE_NOTE,
        },
        "replay_mode": "frozen",
        "sanitized_trace": sanitized_trace.name,
        "source_trace_sha256": sanitization.source_bundle_sha256,
    }
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="",
    )
    return IncidentArtifacts(
        source_trace=source_trace,
        sanitized_trace=sanitized_trace,
        generated_test=generated_test,
        report=report_path,
        sanitization=sanitization,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Record and export a synthetic incident regression test."
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New or empty directory for generated trace and pytest artifacts.",
    )
    args = parser.parse_args()
    artifacts = build_incident_artifacts(args.output)
    print(f"Source trace:    {artifacts.source_trace}")
    print(f"Sanitized trace: {artifacts.sanitized_trace}")
    print(f"pytest test:     {artifacts.generated_test}")
    print(f"report:          {artifacts.report}")


if __name__ == "__main__":
    main()
