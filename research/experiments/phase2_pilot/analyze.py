from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "research" / "experiments" / "phase2_pilot" / "raw"


def load_rows(path: Path) -> list[dict]:
    rows = []
    with path.open() as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def rate(num, den):
    return None if den == 0 else num / den


def bootstrap_ci(values, n=2000, seed=0):
    # deterministic simple bootstrap over task-level rates
    if len(values) < 10:
        return None
    import random

    rng = random.Random(seed)
    stats = []
    for _ in range(n):
        sample = [values[rng.randrange(len(values))] for _ in values]
        stats.append(sum(sample) / len(sample))
    stats.sort()
    lo = stats[int(0.025 * n)]
    hi = stats[int(0.975 * n)]
    return [lo, hi]


def compute(rows: list[dict]) -> dict:
    oracles = sorted({r["oracle"] for r in rows})
    report = {"oracles": {}, "per_task": {}, "agreement": {}}
    # per oracle
    for oracle in oracles:
        rs = [r for r in rows if r["oracle"] == oracle and not r["invalid"]]
        buggy = [r for r in rs if r["ground_truth_label"] == "buggy"]
        benign = [r for r in rs if r["ground_truth_label"] == "benign"]
        ref = [r for r in rs if r["ground_truth_label"] == "reference"]
        tp = sum(1 for r in buggy if r["passed"] is False)
        fn = sum(1 for r in buggy if r["passed"] is True)
        tn = sum(1 for r in benign if r["passed"] is True)
        fp = sum(1 for r in benign if r["passed"] is False)
        invalid = sum(1 for r in rows if r["oracle"] == oracle and r["invalid"])
        # per-task rates for bootstrap
        by_task = defaultdict(list)
        for r in rs:
            by_task[r["task_id"]].append(r)
        task_fault = []
        task_fp = []
        for _tid, trs in by_task.items():
            b = [x for x in trs if x["ground_truth_label"] == "buggy"]
            n = [x for x in trs if x["ground_truth_label"] == "benign"]
            if b:
                task_fault.append(sum(1 for x in b if x["passed"] is False) / len(b))
            if n:
                task_fp.append(sum(1 for x in n if x["passed"] is False) / len(n))
        report["oracles"][oracle] = {
            "valid_cases": len(rs),
            "invalid_cases": invalid,
            "tp": tp,
            "fn": fn,
            "tn": tn,
            "fp": fp,
            "fault_detection_rate": rate(tp, tp + fn),
            "false_negative_rate": rate(fn, tp + fn),
            "false_positive_rate": rate(fp, fp + tn),
            "benign_acceptance_rate": rate(tn, fp + tn),
            "precision": rate(tp, tp + fp),
            "recall": rate(tp, tp + fn),
            "reference_pass_rate": rate(
                sum(1 for r in ref if r["passed"] is True), len(ref)
            ),
            "task_level_fault_detection_ci95": bootstrap_ci(task_fault),
            "task_level_false_positive_ci95": bootstrap_ci(task_fp),
            "n_tasks_fault": len(task_fault),
            "n_tasks_benign": len(task_fp),
        }
    # per task per oracle
    tasks = sorted({r["task_id"] for r in rows})
    for task in tasks:
        report["per_task"][task] = {}
        for oracle in oracles:
            rs = [
                r
                for r in rows
                if r["task_id"] == task and r["oracle"] == oracle and not r["invalid"]
            ]
            buggy = [r for r in rs if r["ground_truth_label"] == "buggy"]
            benign = [r for r in rs if r["ground_truth_label"] == "benign"]
            report["per_task"][task][oracle] = {
                "buggy_total": len(buggy),
                "buggy_detected": sum(1 for r in buggy if r["passed"] is False),
                "benign_total": len(benign),
                "benign_false_positives": sum(
                    1 for r in benign if r["passed"] is False
                ),
                "reference_passed": all(
                    r["passed"] is True
                    for r in rs
                    if r["ground_truth_label"] == "reference"
                ),
            }
    # agreement
    for i, a in enumerate(oracles):
        for b in oracles[i + 1 :]:
            pairs = [
                (ra["passed"], rb["passed"])
                for ra in rows
                for rb in rows
                if ra["case_id"] == rb["case_id"]
                and ra["oracle"] == a
                and rb["oracle"] == b
                and not ra["invalid"]
                and not rb["invalid"]
            ]
            agree = sum(1 for x, y in pairs if x == y)
            report["agreement"][f"{a}__vs__{b}"] = {
                "n": len(pairs),
                "agree": agree,
                "agreement_rate": rate(agree, len(pairs)),
            }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default=str(RAW / "latest"))
    args = ap.parse_args()
    run_dir = Path(args.run_dir)
    if run_dir.is_symlink() or (
        run_dir.exists() and not (run_dir / "results.jsonl").exists()
    ):
        run_dir = run_dir.resolve()
    rows = load_rows(run_dir / "results.jsonl")
    report = compute(rows)
    out = run_dir / "analysis.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True))
    # flat csv
    csv_path = run_dir / "analysis_oracles.csv"
    with csv_path.open("w", newline="") as f:
        fields = [
            "oracle",
            "valid_cases",
            "invalid_cases",
            "tp",
            "fn",
            "tn",
            "fp",
            "fault_detection_rate",
            "false_negative_rate",
            "false_positive_rate",
            "benign_acceptance_rate",
            "precision",
            "recall",
            "reference_pass_rate",
            "task_level_fault_detection_ci95",
            "task_level_false_positive_ci95",
            "n_tasks_fault",
            "n_tasks_benign",
        ]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for oracle, data in report["oracles"].items():
            row = {"oracle": oracle, **data}
            row["task_level_fault_detection_ci95"] = json.dumps(
                row["task_level_fault_detection_ci95"]
            )
            row["task_level_false_positive_ci95"] = json.dumps(
                row["task_level_false_positive_ci95"]
            )
            w.writerow(row)
    print(out)


if __name__ == "__main__":
    main()
