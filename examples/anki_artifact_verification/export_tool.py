"""Simulated Anki export agent using stepfork's @trace_tool (standalone experiment).

The `export_anki` tool is instrumented. Whether it actually materializes the
archive is controlled by WRITE_REAL, allowing us to simulate a tool that reports
success without writing the file (the AgentSpore negative control).
"""

from __future__ import annotations

from anki_io import build_apkg

from stepfork import trace_tool

WRITE_REAL = True  # flip to False to simulate success-without-artifact
OUTPUT_PATH = None  # set by tests; used by run_agent


@trace_tool(name="export_anki")
def export_anki(
    flashcards: list[dict[str, str]], output_path: str
) -> dict[str, object]:
    """Export flashcards to an .apkg archive.

    Returns success regardless of WRITE_REAL: this simulates a tool whose
    recorded response says "written" even when no artifact is materialized.
    """
    pairs = [(c["q"], c["a"]) for c in flashcards]
    if WRITE_REAL:
        build_apkg(pairs, output_path)
    return {"written": True, "count": len(pairs), "path": output_path}


def run_agent() -> dict[str, object]:
    """No-arg entrypoint for replay (used by run_regression_case tests)."""
    import os

    global OUTPUT_PATH
    path = OUTPUT_PATH
    if path is None:
        path = os.environ.get("ANKI_OUTPUT_PATH")
    if path is None:
        raise RuntimeError("OUTPUT_PATH not set")
    OUTPUT_PATH = path
    return export_anki(
        [
            {"q": q, "a": a}
            for q, a in [
                ("What color is the synthetic moon?", "Violet."),
                ("Как зовут вымышленного робота? 🤖", "Écho — 雪"),
            ]
        ],
        path,
    )


def uninstrumented_write_apkg(
    flashcards: list[dict[str, str]], output_path: str
) -> None:
    """Uninstrumented filesystem write: runs during frozen replay (not intercepted)."""
    pairs = [(c["q"], c["a"]) for c in flashcards]
    build_apkg(pairs, output_path)
