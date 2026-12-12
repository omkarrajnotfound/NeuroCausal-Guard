"""Phase 1 (v2): Rebuild leakage-resistant project-level splits from manifest_v2.json.

Groups strictly by intact project_id (after Jaccard >= 0.70 near-duplicate
clustering) without ever splitting duplicate families or SWC pairs.
Verifies zero project_id, zero norm_sha256, and zero Jaccard >= 0.70 leakage
across folds, and writes eval_pipeline_v2/artifacts/splits_v2.json.
"""

from __future__ import annotations

import json
import pathlib
import random
import re
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Set

ARTIFACTS_V2 = pathlib.Path(__file__).resolve().parent / "artifacts"
NUM_FOLDS = 5
SEED = 42


def norm_tokens(path_str: str) -> Set[str]:
    t = pathlib.Path(path_str).read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"//.*", " ", re.sub(r"/\*.*?\*/", " ", t, flags=re.S))
    return set(re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", t))


def main() -> int:
    manifest_path = ARTIFACTS_V2 / "manifest_v2.json"
    if not manifest_path.exists():
        print(f"ERROR: Missing {manifest_path}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    contracts = manifest["contracts"]

    proj_contracts: Dict[str, List[dict]] = defaultdict(list)
    for c in contracts:
        proj_contracts[c["project_id"]].append(c)

    rng = random.Random(SEED)
    projs = list(proj_contracts.items())
    rng.shuffle(projs)
    # Place largest intact project clusters first across folds without splitting
    projs.sort(key=lambda kv: (-len(kv[1]), kv[1][0]["primary_category"]))

    fold_contract_counts = [0] * NUM_FOLDS
    fold_patched_counts = [0] * NUM_FOLDS
    fold_projects: Dict[int, List[str]] = {f: [] for f in range(NUM_FOLDS)}
    project_to_fold: Dict[str, int] = {}

    for pid, clist in projs:
        has_patched = any(c["patched_swc"] is not None for c in clist)
        if has_patched:
            best_fold = min(range(NUM_FOLDS), key=lambda f: (fold_patched_counts[f], fold_contract_counts[f]))
        else:
            best_fold = min(range(NUM_FOLDS), key=lambda f: fold_contract_counts[f])

        fold_projects[best_fold].append(pid)
        project_to_fold[pid] = best_fold
        fold_contract_counts[best_fold] += len(clist)
        fold_patched_counts[best_fold] += sum(1 for c in clist if c["patched_swc"] is not None)

    # Leakage checks:
    # 1) Zero project_id overlap
    for f1 in range(NUM_FOLDS):
        s1 = set(fold_projects[f1])
        for f2 in range(f1 + 1, NUM_FOLDS):
            assert s1.isdisjoint(set(fold_projects[f2])), f"project_id leakage between {f1} and {f2}"

    # 2) Zero norm_sha256 overlap
    for f1 in range(NUM_FOLDS):
        h1 = {c["norm_sha256"] for c in contracts if project_to_fold[c["project_id"]] == f1}
        for f2 in range(f1 + 1, NUM_FOLDS):
            h2 = {c["norm_sha256"] for c in contracts if project_to_fold[c["project_id"]] == f2}
            assert h1.isdisjoint(h2), f"norm_sha256 leakage between {f1} and {f2}"

    # 3) Zero token Jaccard >= 0.70 cross-fold pairs
    toks_by_cid = {c["contract_id"]: norm_tokens(c["abs_path"]) for c in contracts}
    cross_jaccard_70 = []
    for i in range(len(contracts)):
        ci = contracts[i]
        ti = toks_by_cid[ci["contract_id"]]
        if len(ti) < 10:
            continue
        fi = project_to_fold[ci["project_id"]]
        for j in range(i + 1, len(contracts)):
            cj = contracts[j]
            if fi == project_to_fold[cj["project_id"]]:
                continue
            tj = toks_by_cid[cj["contract_id"]]
            if len(tj) < 10:
                continue
            jac = len(ti & tj) / len(ti | tj)
            if jac >= 0.70:
                cross_jaccard_70.append((ci["rel_path"], cj["rel_path"], round(jac, 4)))
    assert len(cross_jaccard_70) == 0, f"Cross-fold J>=0.70 leakage found: {cross_jaccard_70}"

    fold_summary = {}
    for f in range(NUM_FOLDS):
        pids = set(fold_projects[f])
        f_contracts = [c for c in contracts if c["project_id"] in pids]
        cats = Counter(c["primary_category"] for c in f_contracts)
        fold_summary[f"fold_{f}"] = {
            "num_projects": len(pids),
            "num_contracts": len(f_contracts),
            "num_positive_tagged": sum(1 for c in f_contracts if len(c["positive_swcs"]) > 0),
            "num_target_swc_patched": sum(1 for c in f_contracts if c["patched_swc"] is not None),
            "primary_categories": dict(sorted(cats.items())),
            "project_ids": sorted(pids),
        }

    splits = {
        "version": "2.0.0",
        "seed": SEED,
        "num_folds": NUM_FOLDS,
        "grouping_key": "project_id (after SHA-256 + SWC pair_id + Jaccard >= 0.70 clustering)",
        "leakage_checks": {
            "cross_fold_project_ids": 0,
            "cross_fold_norm_sha256": 0,
            "cross_fold_jaccard_ge_0_70": len(cross_jaccard_70),
        },
        "total_projects": len(project_to_fold),
        "total_contracts": len(contracts),
        "project_to_fold": project_to_fold,
        "folds": fold_summary,
    }
    (ARTIFACTS_V2 / "splits_v2.json").write_text(json.dumps(splits, indent=2), encoding="utf-8")
    print(
        "v2 Splits rebuilt (0 cross-fold J>=0.70 leakage):",
        {k: (v["num_projects"], v["num_contracts"], v["num_positive_tagged"], v["num_target_swc_patched"]) for k, v in fold_summary.items()},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
