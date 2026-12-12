"""Stage 2: Build 5-fold project-level splits for DAppSCAN (262 security vs info-only)."""

from __future__ import annotations

import json
import pathlib
import random
import re
from collections import defaultdict
from typing import Dict, List, Set

OUT_DIR = pathlib.Path(__file__).resolve().parent / "stage2_dappscan"
NUM_FOLDS = 5
SEED = 42


def norm_tokens(path_str: str) -> Set[str]:
    t = open(path_str, encoding="utf-8", errors="ignore").read()
    t = re.sub(r"//.*", " ", re.sub(r"/\*.*?\*/", " ", t, flags=re.S))
    return set(re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", t))


def main() -> int:
    manifest = json.loads((OUT_DIR / "dappscan_manifest.json").read_text(encoding="utf-8"))
    # Filter to binary task: has_security_swc (1) vs is_info_only_audited (0)
    contracts = [
        c for c in manifest["contracts"]
        if c["has_security_swc"] or c["is_info_only_audited"]
    ]

    by_proj: Dict[str, List[dict]] = defaultdict(list)
    for c in contracts:
        by_proj[c["project_id"]].append(c)

    rng = random.Random(SEED)
    projs = list(by_proj.items())
    rng.shuffle(projs)
    projs.sort(key=lambda kv: (-len(kv[1]), sum(1 for c in kv[1] if c["has_security_swc"])))

    fold_sec = [0] * NUM_FOLDS
    fold_info = [0] * NUM_FOLDS
    fold_projs: Dict[int, List[str]] = {f: [] for f in range(NUM_FOLDS)}
    proj_to_fold: Dict[str, int] = {}

    for pid, clist in projs:
        n_s = sum(1 for c in clist if c["has_security_swc"])
        n_i = sum(1 for c in clist if c["is_info_only_audited"])
        if n_s >= n_i:
            best = min(range(NUM_FOLDS), key=lambda f: (fold_sec[f], fold_sec[f] + fold_info[f]))
        else:
            best = min(range(NUM_FOLDS), key=lambda f: (fold_info[f], fold_sec[f] + fold_info[f]))
        fold_projs[best].append(pid)
        proj_to_fold[pid] = best
        fold_sec[best] += n_s
        fold_info[best] += n_i

    # Verify zero project_id, norm_sha256, and Jaccard >= 0.70 cross-fold leakage
    for f1 in range(NUM_FOLDS):
        s1 = set(fold_projs[f1])
        h1 = {c["norm_sha256"] for c in contracts if proj_to_fold[c["project_id"]] == f1}
        for f2 in range(f1 + 1, NUM_FOLDS):
            assert s1.isdisjoint(set(fold_projs[f2]))
            h2 = {c["norm_sha256"] for c in contracts if proj_to_fold[c["project_id"]] == f2}
            assert h1.isdisjoint(h2)

    toks = {c["contract_id"]: norm_tokens(c["abs_path"]) for c in contracts}
    for i in range(len(contracts)):
        ci = contracts[i]
        ti = toks[ci["contract_id"]]
        if len(ti) < 15:
            continue
        fi = proj_to_fold[ci["project_id"]]
        for j in range(i + 1, len(contracts)):
            cj = contracts[j]
            if fi == proj_to_fold[cj["project_id"]]:
                continue
            tj = toks[cj["contract_id"]]
            if len(tj) < 15:
                continue
            jac = len(ti & tj) / len(ti | tj)
            assert jac < 0.70, f"Cross-fold J={jac:.3f}: {ci['rel_path']} vs {cj['rel_path']}"

    folds = {}
    for f in range(NUM_FOLDS):
        pids = set(fold_projs[f])
        fc = [c for c in contracts if c["project_id"] in pids]
        folds[f"fold_{f}"] = {
            "num_projects": len(pids),
            "num_contracts": len(fc),
            "num_security_swc": sum(1 for c in fc if c["has_security_swc"]),
            "num_info_only": sum(1 for c in fc if c["is_info_only_audited"]),
            "project_ids": sorted(pids),
        }

    out = {
        "seed": SEED,
        "num_folds": NUM_FOLDS,
        "total_contracts": len(contracts),
        "total_projects": len(proj_to_fold),
        "zero_leakage_verified": True,
        "project_to_fold": proj_to_fold,
        "folds": folds,
    }
    (OUT_DIR / "dappscan_splits.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("DAppSCAN 5-fold splits (0 leakage):", {k: (v["num_projects"], v["num_contracts"], v["num_security_swc"], v["num_info_only"]) for k, v in folds.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
