from __future__ import annotations

import csv
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from research.experiments.phase2_pilot.harness import MANIFEST, ROOT, run_all

OUT_ROOT = ROOT / "research" / "experiments" / "phase2_pilot" / "raw"


def summarize(rows: list[dict]) -> dict:
    summary = {}
    oracles = sorted({r["oracle"] for r in rows})
    for oracle in oracles:
        rs = [r for r in rows if r["oracle"] == oracle]
        valid = [r for r in rs if not r["invalid"]]
        buggy = [r for r in valid if r["ground_truth_label"] == "buggy"]
        benign = [r for r in valid if r["ground_truth_label"] == "benign"]
        ref = [r for r in valid if r["ground_truth_label"] == "reference"]
        tp = sum(1 for r in buggy if r["passed"] is False)
        fn = sum(1 for r in buggy if r["passed"] is True)
        tn = sum(1 for r in benign if r["passed"] is True)
        fp = sum(1 for r in benign if r["passed"] is False)
        ref_pass = sum(1 for r in ref if r["passed"] is True)
        summary[oracle] = {
            "total": len(rs),
            "valid": len(valid),
            "invalid": len(rs) - len(valid),
            "buggy_valid": len(buggy),
            "benign_valid": len(benign),
            "reference_valid": len(ref),
            "tp": tp,
            "fn": fn,
            "tn": tn,
            "fp": fp,
            "reference_pass": ref_pass,
            "fault_detection_rate": (tp / len(buggy)) if buggy else None,
            "false_positive_rate": (fp / len(benign)) if benign else None,
            "benign_acceptance_rate": (tn / len(benign)) if benign else None,
            "reference_pass_rate": (ref_pass / len(ref)) if ref else None,
        }
    return summary


def write_outputs(payload: dict) -> Path:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = OUT_ROOT / ts
    run_dir.mkdir(parents=True, exist_ok=False)
    rows = payload["rows"]
    (run_dir / "results.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    )
    fieldnames = list(rows[0].keys()) if rows else []
    with (run_dir / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            row = dict(r)
            row["details"] = json.dumps(row["details"], sort_keys=True)
            w.writerow(row)
    summary = summarize(rows)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
    metadata = {
        "run_id": ts,
        "created_at": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "benchmark_manifest": str(MANIFEST.relative_to(ROOT)),
        "task_count": len(payload["tasks"]),
        "case_record_count": len(payload["case_records"]),
        "row_count": len(rows),
        "notes": "Phase 2 pilot run. Maintainer-authored tasks pending independent review. No product code modified.",
    }
    (run_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True)
    )
    (run_dir / "case_records.json").write_text(
        json.dumps(payload["case_records"], indent=2, sort_keys=True)
    )
    latest = OUT_ROOT / "latest"
    if latest.exists() or latest.is_symlink():
        latest.unlink()
    latest.symlink_to(run_dir.name)
    return run_dir


def main() -> int:
    payload = run_all()
    run_dir = write_outputs(payload)
    print(run_dir)
    summary = summarize(payload["rows"])
    for oracle, s in summary.items():
        print(
            oracle,
            "buggy_detect=",
            s["tp"],
            "/",
            s["buggy_valid"],
            "benign_fp=",
            s["fp"],
            "/",
            s["benign_valid"],
            "invalid=",
            s["invalid"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
