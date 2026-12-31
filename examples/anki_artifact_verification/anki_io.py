"""Standalone Anki .apkg I/O for the Phase 2 experiment.

Self-contained: builds and parses .apkg archives (ZIP containing collection.anki2
SQLite) using only the standard library. No Anki package required. This mirrors
the collection.anki2 schema used in the AgentSpore #707 exercise:

- notes.id, notes.flds  (fields separated by \\x1f; field[0]=question, field[1]=answer)
- cards.id, cards.nid   (links card -> note)

Comparison uses Counter semantics over canonical (question, answer) pairs, never
archive bytes.
"""

from __future__ import annotations

import io
import sqlite3
import zipfile
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

FIELD_SEP = "\x1f"
ANKI_SQLITE_NAME = "collection.anki2"


def build_apkg(
    pairs: Iterable[tuple[str, str]],
    output_path: str | Path,
    *,
    duplicate_notes: bool = False,
    link_all_cards_to_first_note: bool = False,
) -> None:
    """Write a minimal .apkg archive.

    Args:
        pairs: (question, answer) pairs, one per note.
        output_path: destination .apkg path.
        duplicate_notes: if True, emit each pair twice (duplicate Q-A cards).
        link_all_cards_to_first_note: if True, all cards reference notes[0].id
            (duplicate card/note relationship fault from AgentSpore #707).
    """
    pair_list = list(pairs)
    if duplicate_notes:
        pair_list = [p for p in pair_list for _ in range(2)]

    con = sqlite3.connect(":memory:")
    cur = con.cursor()
    cur.execute(
        "CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER, mod INTEGER, "
        "usn INTEGER, tags TEXT, flds TEXT, sfld TEXT, csum INTEGER, flags INTEGER, data TEXT)"
    )
    cur.execute(
        "CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER, did INTEGER, ord INTEGER, "
        "mod INTEGER, usn INTEGER, type INTEGER, queue INTEGER, due INTEGER, ivl INTEGER, "
        "factor INTEGER, reps INTEGER, lapses INTEGER, left INTEGER, odue INTEGER, idata TEXT, "
        "flags INTEGER, data TEXT)"
    )

    note_ids: list[int] = []
    for position, (question, answer) in enumerate(pair_list):
        flds = FIELD_SEP.join([question, answer])
        cur.execute(
            "INSERT INTO notes (guid, mid, mod, usn, tags, flds, sfld, csum, flags, data) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"g{position}", 1, 0, 0, "", flds, question[:1], 0, 0, ""),
        )
        note_ids.append(cur.lastrowid)

    for position, nid in enumerate(note_ids):
        target_nid = note_ids[0] if link_all_cards_to_first_note else nid
        cur.execute(
            "INSERT INTO cards (nid, did, ord, mod, usn, type, queue, due, ivl, factor, "
            "reps, lapses, left, odue, idata, flags, data) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (target_nid, 1, position, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, "", 0, ""),
        )

    con.commit()

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(ANKI_SQLITE_NAME, _serialize_db(con))
    con.close()

    Path(output_path).write_bytes(buffer.getvalue())


def _serialize_db(con: sqlite3.Connection) -> bytes:
    backup = sqlite3.connect(":memory:")
    con.backup(backup)
    data = backup.iterdump()
    return "\n".join(data).encode("utf-8")


def parse_apkg(archive_path: str | Path) -> list[tuple[str, str]]:
    """Parse (question, answer) pairs from a .apkg archive.

    Returns pairs in note order. Raises ValueError if the archive is not a
    valid minimal .apkg (missing collection.anki2 or notes table).
    """
    archive_path = Path(archive_path)
    with zipfile.ZipFile(archive_path) as zf:
        if ANKI_SQLITE_NAME not in zf.namelist():
            raise ValueError(f"{archive_path}: missing {ANKI_SQLITE_NAME}")
        blob = zf.read(ANKI_SQLITE_NAME)

    con = sqlite3.connect(":memory:")
    con.executescript(blob.decode("utf-8"))
    try:
        rows = con.execute("SELECT flds FROM notes ORDER BY id").fetchall()
    except sqlite3.OperationalError as exc:
        con.close()
        raise ValueError(f"{archive_path}: no notes table") from exc
    con.close()

    pairs: list[tuple[str, str]] = []
    for (flds,) in rows:
        fields = flds.split(FIELD_SEP)
        if len(fields) >= 2:
            pairs.append((fields[0], fields[1]))
    return pairs


def cards_per_note(archive_path: str | Path) -> list[int]:
    """Return card counts per note, sorted by note id."""
    archive_path = Path(archive_path)
    with zipfile.ZipFile(archive_path) as zf:
        blob = zf.read(ANKI_SQLITE_NAME)
    con = sqlite3.connect(":memory:")
    con.executescript(blob.decode("utf-8"))
    try:
        rows = con.execute(
            "SELECT notes.id, COUNT(cards.id) "
            "FROM notes LEFT JOIN cards ON cards.nid = notes.id "
            "GROUP BY notes.id ORDER BY notes.id"
        ).fetchall()
    except sqlite3.OperationalError as exc:
        con.close()
        raise ValueError(f"{archive_path}: cannot query cards_per_note") from exc
    con.close()
    return [count for (_nid, count) in rows]


def compare_pairs(
    actual: Iterable[tuple[str, str]],
    expected: Iterable[tuple[str, str]],
) -> tuple[bool, dict]:
    """Counter-based comparison of (question, answer) pairs.

    Returns (passed, detail). Multiplicity matters: duplicate Q-A pairs are
    detected because Counter equality requires identical counts.
    """
    actual_counter = Counter(actual)
    expected_counter = Counter(expected)
    passed = actual_counter == expected_counter
    detail = {
        "expected": dict(expected_counter),
        "actual": dict(actual_counter),
        "missing": dict(expected_counter - actual_counter),
        "extra": dict(actual_counter - expected_counter),
    }
    return passed, detail
