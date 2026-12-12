"""Phase 1 & 2: Create leakage-resistant 5-fold project-level splits.

Groups contracts strictly by project_id (which keeps duplicate families and
SWC vulnerable/fixed pairs together). Uses greedy size- and stratum-aware
assignment across intact project groups—never splitting a project_id.
"""

from __future__ import annotations

import json
import pathlib
import random
import sys
from collections import Counter, defaultdict
from typing import Dict, List

ARTIFACTS_DIR = pathlib.Path(__file__).resolve().parent / "artifacts"
NUM_FOLDS = 5
SEED = 42


def main() -> int:
    manifest_path = ARTIFACTS_DIR / "manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: Missing {manifest_path}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    contracts = manifest["contracts"]

    proj_contracts: Dict[str, List[dict]] = defaultdict(list)
    for c in contracts:
        proj_contracts[c["project_id"]].append(c)

    # Sort projects deterministically (largest first within stratum for balanced assignment)
    rng = random.Random(SEED)
    projs = list(proj_contracts.items())
    rng.shuffle(projs)
    projs.sort(key=lambda kv: (-len(kv[1]), kv[1][0]["primary_category"]))

    fold_contract_counts = [0] * NUM_FOLDS
    fold_safe_counts = [0] * NUM_FOLDS
    fold_projects: Dict[int, List[str]] = {f: [] for f in range(NUM_FOLDS)}
    project_to_fold: Dict[str, int] = {}

    for pid, clist in projs:
        has_safe = any(c["is_vulnerable"] == 0 for c in clist)
        if has_safe:
            # Balance safe-containing pairs first, then total contract count
            best_fold = min(
                range(NUM_FOLDS),
                key=lambda f: (fold_safe_counts[f], fold_contract_counts[f]),
            )
        else:
            best_fold = min(range(NUM_FOLDS), key=lambda f: fold_contract_counts[f])

        fold_projects[best_fold].append(pid)
        project_to_fold[pid] = best_fold
        fold_contract_counts[best_fold] += len(clist)
        fold_safe_counts[best_fold] += sum(1 for c in clist if c["is_vulnerable"] == 0)

    # Zero-leakage assertions
    for f1 in range(NUM_FOLDS):
        s1 = set(fold_projects[f1])
        for f2 in range(f1 + 1, NUM_FOLDS):
            assert s1.isdisjoint(set(fold_projects[f2])), f"Project leakage between fold {f1} and {f2}!"

    # Also verify no sha256 or norm_sha256 crosses folds
    for f1 in range(NUM_FOLDS):
        h1 = {c["norm_sha256"] for c in contracts if project_to_fold[c["project_id"]] == f1}
        for f2 in range(f1 + 1, NUM_FOLDS):
            h2 = {c["norm_sha256"] for c in contracts if project_to_fold[c["project_id"]] == f2}
            assert h1.isdisjoint(h2), f"Duplicate code hash leakage between fold {f1} and {f2}!"

    fold_summary = {}
    for f in range(NUM_FOLDS):
        pids = set(fold_projects[f])
        f_contracts = [c for c in contracts if c["project_id"] in pids]
        cats = Counter(c["primary_category"] for c in f_contracts)
        fold_summary[f"fold_{f}"] = {
            "num_projects": len(pids),
            "num_contracts": len(f_contracts),
            "num_vulnerable": sum(1 for c in f_contracts if c["is_vulnerable"] == 1),
            "num_fixed_safe": sum(1 for c in f_contracts if c["is_vulnerable"] == 0),
            "primary_categories": dict(sorted(cats.items())),
            "project_ids": sorted(pids),
        }

    splits = {
        "seed": SEED,
        "num_folds": NUM_FOLDS,
        "grouping_key": "project_id",
        "zero_leakage_verified": True,
        "total_projects": len(project_to_fold),
        "total_contracts": len(contracts),
        "project_to_fold": project_to_fold,
        "folds": fold_summary,
    }
    (ARTIFACTS_DIR / "splits_v1.json").write_text(json.dumps(splits, indent=2), encoding="utf-8")
    print(
        "Splits rebuilt:",
        {k: (v["num_projects"], v["num_contracts"], v["num_vulnerable"], v["num_fixed_safe"]) for k, v in fold_summary.items()},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
