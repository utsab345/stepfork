"""Minimal reproducible Anki export verification example.

Demonstrates independent post-execution artifact verification for a
multilingual Anki export. Uses only the standard library plus Stepfork's
verification module.

Run:
    python verify_anki.py
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

# Make stepfork importable when run from a source checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from stepfork.verification import (
    ArtifactSpec,
    ExecutionContext,
    verify_artifacts,
)

# Independent expected fixture (never derived from the agent/trace).
EXPECTED_PAIRS = [
    ("What color is the synthetic moon?", "Violet."),
    ("Как зовут вымышленного робота? 🤖", "Écho — 雪"),
]


def build_apkg(pairs, output_path):
    """Write a minimal .apkg (ZIP + collection.anki2 SQLite)."""
    con = sqlite3.connect(":memory:")
    cur = con.cursor()
    cur.execute(
        "CREATE TABLE notes (id INTEGER PRIMARY KEY, flds TEXT)"
    )
    cur.execute(
        "CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER)"
    )
    for q, a in pairs:
        cur.execute("INSERT INTO notes (flds) VALUES (?)", (f"{q}\x1f{a}",))
        nid = cur.lastrowid
        cur.execute("INSERT INTO cards (nid) VALUES (?)", (nid,))
    con.commit()

    buf = io.BytesIO() if False else None
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # serialize via SQL dump
        dump = "\n".join(con.iterdump()).encode()
        zf.writestr("collection.anki2", dump)
    con.close()
    Path(output_path).write_bytes(buf.getvalue())


def parse_pairs(archive_path):
    with zipfile.ZipFile(archive_path) as zf:
        blob = zf.read("collection.anki2")
    con = sqlite3.connect(":memory:")
    con.executescript(blob.decode("utf-8"))
    rows = con.execute("SELECT flds FROM notes ORDER BY id").fetchall()
    con.close()
    return [tuple(r[0].split("\x1f")) for r in rows]


def main():
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        archive = ws / "deck.apkg"

        # 1. Valid archive
        build_apkg(EXPECTED_PAIRS, archive)
        report = verify_artifacts(
            (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=ExecutionContext(mode="normal", materialized=True),
            workspace=ws,
        )
        print("Valid archive:", report.overall, report.artifacts[0].detail)

        # 2. Missing archive
        archive.unlink()
        report = verify_artifacts(
            (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=ExecutionContext(mode="normal", materialized=True),
            workspace=ws,
        )
        print("Missing archive:", report.overall, report.artifacts[0].detail)

        # 3. Swapped answers
        swapped = [(EXPECTED_PAIRS[0][0], EXPECTED_PAIRS[1][1]),
                   (EXPECTED_PAIRS[1][0], EXPECTED_PAIRS[0][1])]
        build_apkg(swapped, archive)
        report = verify_artifacts(
            (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=ExecutionContext(mode="normal", materialized=True),
            workspace=ws,
        )
        print("Swapped answers:", report.overall)

        # 4. Duplicate cards
        build_apkg(EXPECTED_PAIRS * 2, archive)
        report = verify_artifacts(
            (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=ExecutionContext(mode="normal", materialized=True),
            workspace=ws,
        )
        print("Duplicate cards:", report.overall)

        # 5. Replay-only (not materialized) -> NOT_EVALUATED
        build_apkg(EXPECTED_PAIRS, archive)
        report = verify_artifacts(
            (ArtifactSpec(name="deck", path="deck.apkg", kind="apkg", required=True),),
            expected_by_name={"deck": EXPECTED_PAIRS},
            context=ExecutionContext(mode="replay", materialized=False),
            workspace=ws,
        )
        print("Replay-only:", report.overall)

        # Direct Counter comparison (byte-independent)
        actual = parse_pairs(archive)
        print("Counter match:", Counter(actual) == Counter(EXPECTED_PAIRS))


if __name__ == "__main__":
    main()
