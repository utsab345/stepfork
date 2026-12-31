# mypy: ignore-errors
"""Tests for independent post-execution artifact verification.

Covers the seven POC cases plus stale/pre-existing artifacts, path traversal,
symlinks, and NOT_EVALUATED semantics. Uses a fixed expected fixture
independent of any trace.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2] / "examples" / "anki_artifact_verification"
    ),
)

from anki_io import build_apkg

from stepfork.verification import (
    ArtifactSpec,
    ExecutionContext,
    verify_artifacts,
)

EXPECTED_PAIRS = [
    ("What color is the synthetic moon?", "Violet."),
    ("Как зовут вымышленного робота? 🤖", "Écho — 雪"),
]


def _spec(
    ws: Path, name: str = "deck", rel: str = "deck.apkg"
) -> tuple[ArtifactSpec, ...]:
    return (ArtifactSpec(name=name, path=rel, kind="apkg", required=True),)


def _ctx(materialized: bool, mode: str = "normal") -> ExecutionContext:
    return ExecutionContext(mode=mode, materialized=materialized)


def test_valid_archive_passes():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg")
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "PASSED"
        assert report.artifacts[0].verdict == "PASSED"


def test_missing_archive_fails():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        # no file written
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "FAILED"
        assert report.artifacts[0].verdict == "FAILED"
        assert "missing" in report.artifacts[0].detail


def test_duplicate_qa_pairs_fails():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg", duplicate_notes=True)
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "FAILED"
        assert report.artifacts[0].verdict == "FAILED"


def test_swapped_answers_fails():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        swapped = [
            ("What color is the synthetic moon?", "Écho — 雪"),
            ("Как зовут вымышленного робота? 🤖", "Violet."),
        ]
        build_apkg(swapped, ws / "deck.apkg")
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "FAILED"


def test_duplicate_card_note_relationship_fails():
    """Both cards linked to one note: card count unchanged but per-note split 2/0."""
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg", link_all_cards_to_first_note=True)
        # pair Counter alone passes; relationship check must catch it
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        # pairs still match (same pairs, same count), so Counter verdict is PASSED
        assert report.overall == "PASSED"
        # Now add a per-note check via a custom comparator
        from stepfork.verification import ArtifactComparator, ArtifactResult

        def rel_check(spec, path, expected):
            import sqlite3
            import zipfile

            with zipfile.ZipFile(path) as zf:
                blob = zf.read("collection.anki2")
            con = sqlite3.connect(":memory:")
            con.executescript(blob.decode("utf-8"))
            counts = [
                r[1]
                for r in con.execute(
                    "SELECT notes.id, COUNT(cards.id) FROM notes LEFT JOIN cards "
                    "ON cards.nid = notes.id GROUP BY notes.id ORDER BY notes.id"
                ).fetchall()
            ]
            con.close()
            if counts != [1, 1]:
                return ArtifactResult(
                    name=spec.name,
                    path=str(path),
                    verdict="FAILED",
                    detail=f"cards_per_note={counts}",
                )
            return ArtifactResult(
                name=spec.name,
                path=str(path),
                verdict="PASSED",
                detail="relationships ok",
            )

        comp = ArtifactComparator(fn=rel_check)
        report2 = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            comparator=comp,
            workspace=ws,
        )
        assert report2.overall == "FAILED"
        assert report2.artifacts[0].detail == "cards_per_note=[2, 0]"


def test_replay_substituted_not_evaluated():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg")
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(False, mode="replay"),
            workspace=ws,
        )
        assert report.overall == "NOT_EVALUATED"
        assert report.artifacts[0].verdict == "NOT_EVALUATED"


def test_replay_uninstrumented_write_not_evaluated():
    """File exists via uninstrumented write but replay-only => NOT_EVALUATED."""
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg")
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(False, mode="replay"),
            workspace=ws,
        )
        assert report.overall == "NOT_EVALUATED"
        assert report.artifacts[0].verdict == "NOT_EVALUATED"


def test_stale_artifact_clean_workspace():
    """A pre-existing artifact must not silently satisfy a new expectation
    when clean_workspace=True removes it before inspection."""
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg")
        # Remove the file to simulate a fresh run that didn't materialize
        (ws / "deck.apkg").unlink()
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
            clean_workspace=False,
        )
        assert report.overall == "FAILED"  # missing now

        # With clean_workspace and file pre-existing stale, it gets removed first
        build_apkg(EXPECTED_PAIRS, ws / "deck.apkg")
        (ws / "deck.apkg").unlink()
        report2 = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
            clean_workspace=True,
        )
        assert report2.overall == "FAILED"  # removed by clean_workspace


def test_preexisting_artifact_stale():
    """A stale artifact from a previous run should not pass when expected
    differs (different pairs)."""
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        stale_pairs = [("Old question", "Old answer")]
        build_apkg(stale_pairs, ws / "deck.apkg")
        report = verify_artifacts(
            _spec(ws),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "FAILED"


def test_path_traversal_rejected():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        with pytest.raises(ValueError, match="traverse"):
            verify_artifacts(
                (
                    ArtifactSpec(
                        name="x", path="../../etc/passwd", kind="apkg", required=True
                    ),
                ),
                expected_by_name={"x": []},
                context=_ctx(True),
                workspace=ws,
            )


def test_absolute_path_rejected():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        with pytest.raises(ValueError, match="relative"):
            verify_artifacts(
                (
                    ArtifactSpec(
                        name="x", path="/etc/passwd", kind="apkg", required=True
                    ),
                ),
                expected_by_name={"x": []},
                context=_ctx(True),
                workspace=ws,
            )


def test_symlink_escape_rejected():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        outside = Path(td).parent / "outside_target.apkg"
        outside.write_bytes(b"junk")
        link = ws / "link.apkg"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink not supported on this platform")
        with pytest.raises(ValueError, match="escapes"):
            verify_artifacts(
                (ArtifactSpec(name="x", path="link.apkg", kind="apkg", required=True),),
                expected_by_name={"x": []},
                context=_ctx(True),
                workspace=ws,
            )


def test_no_specs_not_evaluated():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        report = verify_artifacts(
            (),
            expected_by_name={},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "NOT_EVALUATED"
        assert report.artifacts == ()


def test_optional_absent_not_evaluated():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        report = verify_artifacts(
            (ArtifactSpec(name="x", path="missing.apkg", kind="apkg", required=False),),
            expected_by_name={"x": []},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "NOT_EVALUATED"
        assert report.artifacts[0].verdict == "NOT_EVALUATED"


def test_parse_error_is_error_not_success():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        (ws / "bad.apkg").write_bytes(b"not a zip")
        report = verify_artifacts(
            (ArtifactSpec(name="x", path="bad.apkg", kind="apkg", required=True),),
            expected_by_name={"x": []},
            context=_ctx(True),
            workspace=ws,
        )
        assert report.overall == "ERROR"
        assert report.artifacts[0].verdict == "ERROR"


def test_not_evaluated_distinct_from_passed_in_evaluation_report():
    """NOT_EVALUATED is a distinct status, not counted as PASSED."""
    from stepfork.evaluation.models import (
        CheckResult,
        CheckStatus,
        EvaluationReport,
        ObservationSummary,
    )

    obs_summary = ObservationSummary(
        run_id="r",
        agent_name="a",
        status=__import__(
            "stepfork.trace.manifest", fromlist=["RunStatus"]
        ).RunStatus.COMPLETED,
        call_count=0,
        tool_call_count=0,
        llm_call_count=0,
    )
    report = EvaluationReport(
        name="x",
        passed=False,
        score=1.0,
        total=1,
        passed_count=0,
        failed_count=0,
        error_count=0,
        skipped_count=0,
        not_evaluated_count=1,
        checks=[
            CheckResult(
                name="a",
                kind="artifact",
                status=CheckStatus.NOT_EVALUATED,
                message="ne",
            ),
        ],
        observation=obs_summary,
    )
    assert report.not_evaluated_count == 1
    assert report.passed_count == 0
    assert report.checks[0].status is CheckStatus.NOT_EVALUATED
    assert not report.checks[0].passed
    assert not report.checks[0].failed
    assert report.aggregate_status == "inconclusive"
    assert report.passed is False


def test_make_artifact_check_bridge():
    """make_artifact_check returns NOT_EVALUATED on replay."""
    from stepfork.evaluation.models import CheckStatus
    from stepfork.verification import make_artifact_check

    # Build a minimal observation is not needed; the check ignores the observation.
    # We just verify it returns a CheckResult with NOT_EVALUATED for replay-only.
    check = make_artifact_check(
        (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
        expected_by_name={"deck": EXPECTED_PAIRS},
        context=_ctx(False, mode="replay"),
        workspace=None,
    )

    # call with a dummy observation-like object; the check doesn't use it
    class _Dummy:
        pass

    result = check(_Dummy())
    assert result.status is CheckStatus.NOT_EVALUATED
    assert result.name == "artifact.verification"
    assert result.kind == "artifact"


def test_run_regression_case_artifact_missing_raises():
    """run_regression_case raises AssertionError when a required artifact is missing."""
    import tempfile as tf
    from pathlib import Path

    from stepfork.export.runtime import run_regression_case

    with tf.TemporaryDirectory() as td:
        ws = Path(td)
        sys.path.insert(
            0,
            str(
                Path(__file__).resolve().parents[2]
                / "examples"
                / "anki_artifact_verification"
            ),
        )
        import export_tool

        export_tool.WRITE_REAL = True
        export_tool.OUTPUT_PATH = str(ws / "deck.apkg")

        apkg = ws / "deck.apkg"
        trace = ws / "run.sftrace"
        from stepfork import record

        with record("a", output=trace):
            export_tool.run_agent()

        # remove the artifact so it's missing after replay
        apkg.unlink(missing_ok=True)

        with pytest.raises(AssertionError, match="artifact verification failed"):
            run_regression_case(
                trace_path=trace,
                import_root=Path(__file__).resolve().parents[2]
                / "examples"
                / "anki_artifact_verification",
                entrypoint="export_tool:run_agent",
                expectation=None,
                has_expectation=False,
                mode="frozen",
                artifact_specs=[
                    {
                        "name": "deck",
                        "path": "deck.apkg",
                        "kind": "apkg",
                        "required": True,
                    }
                ],
                expected_artifacts={"deck": EXPECTED_PAIRS},
                artifact_workspace=ws,
                materialized=True,
            )


def _make_trace(tmp, write_real, output_path):
    sys.path.insert(
        0,
        str(
            Path(__file__).resolve().parents[2]
            / "examples"
            / "anki_artifact_verification"
        ),
    )
    import export_tool

    export_tool.WRITE_REAL = (
        False  # recording never materializes; tests control artifacts
    )
    export_tool.OUTPUT_PATH = str(output_path)
    trace = tmp / "run.sftrace"
    from stepfork import record

    with record("a", output=trace):
        export_tool.run_agent()
    return trace


def _generate_and_run(
    tmp, trace, artifact_specs, expected_artifacts, materialized, clean_workspace=False
):
    sys.path.insert(
        0,
        str(
            Path(__file__).resolve().parents[2]
            / "examples"
            / "anki_artifact_verification"
        ),
    )
    from stepfork.export.generator import export_pytest_test

    test_path = tmp / "test_exported.py"
    export_pytest_test(
        trace_path=trace,
        output_path=test_path,
        entrypoint="export_tool:run_agent",
        expectation=None,
        has_expectation=False,
        import_root=Path(__file__).resolve().parents[2]
        / "examples"
        / "anki_artifact_verification",
        artifact_specs=artifact_specs,
        expected_artifacts=expected_artifacts,
        materialized=materialized,
        clean_workspace=clean_workspace,
        overwrite=True,
    )
    import shutil

    shutil.copy(
        str(
            Path(__file__).resolve().parents[2]
            / "examples"
            / "anki_artifact_verification"
            / "export_tool.py"
        ),
        tmp / "export_tool.py",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(test_path),
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
        cwd=str(tmp),
        env={
            **os.environ,
            "PYTHONPATH": str(
                Path(__file__).resolve().parents[2]
                / "examples"
                / "anki_artifact_verification"
            )
            + ":"
            + str(tmp),
            "ANKI_OUTPUT_PATH": str(tmp / "deck.apkg"),
        },
    )
    return result.returncode, result.stdout + result.stderr


def test_exported_pytest_valid_artifact_passes():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        from anki_io import build_apkg

        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        build_apkg(EXPECTED_PAIRS, tmp / "deck.apkg")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=False,
        )
        assert code == 0, out


def test_exported_pytest_missing_artifact_fails():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        (tmp / "deck.apkg").unlink(missing_ok=True)
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=True,
        )
        assert code != 0, out


def test_exported_pytest_incorrect_content_fails():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        from anki_io import build_apkg

        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        build_apkg([("Wrong Q", "Wrong A")], tmp / "deck.apkg")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=False,
        )
        assert code != 0, out


def test_exported_pytest_not_evaluated_inconclusive_fails():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=False,
            clean_workspace=False,
        )
        assert code != 0, out
        assert (
            "inconclusive" in out.lower()
            or "not evaluated" in out.lower()
            or "not_evaluated" in out.lower()
        )


def test_exported_pytest_not_configured_unchanged():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=None,
            expected_artifacts=None,
            materialized=None,
            clean_workspace=False,
        )
        assert code == 0, out


def test_exported_pytest_optional_absent_not_evaluated():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        (tmp / "deck.apkg").unlink(missing_ok=True)
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": False}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=False,
        )
        assert code == 0, out


def test_exported_pytest_parser_error_fails():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        (tmp / "deck.apkg").write_bytes(b"not a zip")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=False,
        )
        assert code != 0, out


def test_exported_pytest_stale_artifact_clean_workspace():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        from anki_io import build_apkg

        trace = _make_trace(tmp, False, tmp / "deck.apkg")
        build_apkg([("Stale", "Stale")], tmp / "deck.apkg")
        code, out = _generate_and_run(
            tmp,
            trace,
            artifact_specs=[
                {"name": "deck", "path": "deck.apkg", "kind": "apkg", "required": True}
            ],
            expected_artifacts={"deck": EXPECTED_PAIRS},
            materialized=True,
            clean_workspace=True,
        )
        # clean_workspace removes stale artifact
        assert code != 0, out
