from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path

from research.experiments.phase2_pilot.trajectory import validate_contract

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "research" / "benchmark"

REQUIRED = {
    "schema_version",
    "task_id",
    "domain",
    "title",
    "description",
    "specification",
    "implementation",
    "variants",
    "ground_truth",
    "provenance",
    "fixtures",
    "reproduction",
}


def validate() -> list[str]:
    errors = []
    manifest = json.loads((BENCH / "manifest.json").read_text())
    if manifest.get("status") not in {
        "maintainer_authored_pending_independent_review",
        "maintainer_authored_frozen_pending_independent_review",
    }:
        errors.append("manifest status unexpected")
    seen = set()
    for entry in manifest["tasks"]:
        path = ROOT / entry["path"]
        if not path.exists():
            errors.append(f"missing task file {path}")
            continue
        task = json.loads(path.read_text())
        missing = REQUIRED - set(task.keys())
        if missing:
            errors.append(f"{path.name}: missing {sorted(missing)}")
        if task["task_id"] in seen:
            errors.append(f"duplicate task_id {task['task_id']}")
        seen.add(task["task_id"])
        spec = task.get("specification", {})
        if spec.get("independent_of_trace") is not True:
            errors.append(
                f"{task['task_id']}: specification.independent_of_trace must be true"
            )
        if spec.get("source") == "derived_from_trace":
            errors.append(
                f"{task['task_id']}: spec source cannot be derived_from_trace"
            )
        prov = task.get("provenance", {})
        if prov.get("review_status") not in {
            "pending_independent_review",
            "excluded_post_hoc_tuning",
        }:
            errors.append(f"{task['task_id']}: unexpected review_status")
        if prov.get("reviewers"):
            errors.append(f"{task['task_id']}: pilot must not claim reviewers")
        # ground truth sanity
        buggy_ids = sorted([v["id"] for v in task.get("variants", {}).get("buggy", [])])
        benign_ids = sorted(
            [v["id"] for v in task.get("variants", {}).get("benign", [])]
        )
        gt = task.get("ground_truth", {})
        if sorted(gt.get("buggy_variants_violate_spec", [])) != buggy_ids:
            errors.append(f"{task['task_id']}: buggy_variants_violate_spec mismatch")
        if sorted(gt.get("benign_variants_preserve_spec", [])) != benign_ids:
            errors.append(f"{task['task_id']}: benign_variants_preserve_spec mismatch")
        # trajectory contract
        tc = spec.get("trajectory_contract")
        if tc is None:
            errors.append(f"{task['task_id']}: missing trajectory_contract")
        else:
            errors.extend([f"{task['task_id']}: {e}" for e in validate_contract(tc)])
        # fixtures
        for rel, expected in task.get("fixtures", {}).get("sha256", {}).items():
            p = ROOT / rel
            if not p.exists():
                errors.append(f"{task['task_id']}: missing fixture {rel}")
            else:
                actual = hashlib.sha256(p.read_bytes()).hexdigest()
                if actual != expected:
                    errors.append(f"{task['task_id']}: fixture hash mismatch {rel}")
        # callables
        mod_name = task["implementation"]["module"]
        try:
            mod = importlib.import_module(mod_name)
        except Exception as e:
            errors.append(f"{task['task_id']}: cannot import {mod_name}: {e}")
            continue
        for v in [
            task["variants"]["reference"],
            *task["variants"].get("buggy", []),
            *task["variants"].get("benign", []),
        ]:
            if not hasattr(mod, v["callable"]):
                errors.append(f"{task['task_id']}: missing callable {v['callable']}")
    if len(seen) != manifest.get("task_count"):
        errors.append("manifest task_count mismatch")
    return errors


if __name__ == "__main__":
    errs = validate()
    if errs:
        for e in errs:
            print(e)
        raise SystemExit(1)
    print("ok")
