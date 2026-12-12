"""Phase 1 (v2): Repair dataset identity, review SWC pairs, and build versioned manifest.

Writes ONLY to eval_pipeline_v2/artifacts/ (preserves all v1 and original files):
  - manifest_v2.json
  - exclusions_v2.json
  - uncertain_matches_v2.json
  - swc_pair_review_v2.json

Key fixes over v1:
  1. Ignores generic source URLs ('etherscan.io', etc.).
  2. Clusters exact duplicates (SHA-256, comment/whitespace-normalized SHA-256),
     SWC vulnerable/fixed pair_ids, AND near-duplicates with token Jaccard >= 0.70
     into intact project_ids so clones like simple_dao.sol and 0x... Etherscan
     templates cannot cross folds. Logs borderline pairs (0.55 <= J < 0.70).
  3. Reviews every SWC-registry vulnerable/fixed pair and labels *_fixed.sol ONLY
     as fixed for its specific target SWC (never globally safe).
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SB_ROOT = REPO_ROOT / "external_benchmarks" / "smartbugs-curated"
SWC_EXTRACTED = REPO_ROOT / "eval_pipeline" / "extracted_swc"
SLITHER_V1_RAW = REPO_ROOT / "eval_pipeline" / "artifacts" / "slither_baseline_raw.json"
ARTIFACTS_V2 = pathlib.Path(__file__).resolve().parent / "artifacts"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

INSTALLED_SOLC = ("0.4.24", "0.4.25", "0.5.17")
HARD_JACCARD_THRESHOLD = 0.70
UNCERTAIN_JACCARD_LOW = 0.55

CATEGORY_TO_SWC = {
    "reentrancy": "SWC-107",
    "access_control": "SWC-105/106/115",
    "unchecked_low_level_calls": "SWC-104",
    "arithmetic": "SWC-101",
    "bad_randomness": "SWC-120",
    "denial_of_service": "SWC-113/128",
    "front_running": "SWC-114",
    "time_manipulation": "SWC-116",
    "short_addresses": "SWC-129",
    "other": "OTHER",
}

# SWCs within core EVM security/exploit scope vs pragma/code-hygiene/other
SECURITY_SCOPE_SWCS = {
    "SWC-100", "SWC-101", "SWC-104", "SWC-105", "SWC-106", "SWC-107",
    "SWC-112", "SWC-113", "SWC-114", "SWC-115", "SWC-116", "SWC-118",
    "SWC-119", "SWC-120", "SWC-124", "SWC-128", "SWC-129",
}


def normalize_code(text: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    no_line = re.sub(r"//.*", " ", no_block)
    return re.sub(r"\s+", " ", no_line).strip()


def tokenize(norm_text: str) -> Set[str]:
    return set(re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", norm_text))


def extract_pragma(text: str) -> Optional[str]:
    m = re.search(r"pragma\s+solidity\s+([^;]+);", text)
    return m.group(1).strip() if m else None


def select_solc_version(pragma: Optional[str]) -> Optional[str]:
    if not pragma:
        return "0.4.25"
    if re.fullmatch(r"0\.4\.\d+", pragma):
        return pragma if pragma in INSTALLED_SOLC else None
    if re.fullmatch(r"0\.5\.\d+", pragma):
        return pragma if pragma in INSTALLED_SOLC else None
    if "0.5" in pragma:
        return "0.5.17"
    if "0.4" in pragma:
        return "0.4.25"
    return None


def try_compile(sol_path: pathlib.Path, solc_ver: str) -> Tuple[bool, str]:
    env = os.environ.copy()
    env["PATH"] = str(VENV_SCRIPTS) + os.pathsep + env.get("PATH", "")
    env["SOLC_VERSION"] = solc_ver
    solc_exe = str(VENV_SCRIPTS / "solc.exe")
    if not pathlib.Path(solc_exe).exists():
        solc_exe = "solc"
    try:
        proc = subprocess.run(
            [solc_exe, "--bin", str(sol_path)],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0:
            return True, ""
        err = (proc.stderr or proc.stdout).strip().splitlines()
        return False, " | ".join(err[:3])
    except Exception as exc:
        return False, str(exc)


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def main() -> int:
    ARTIFACTS_V2.mkdir(parents=True, exist_ok=True)
    vuln_path = SB_ROOT / "vulnerabilities.json"
    swc_idx_path = SWC_EXTRACTED / "swc_pairs_index.json"
    if not vuln_path.exists() or not swc_idx_path.exists():
        print("ERROR: Missing smartbugs-curated or extracted_swc.", file=sys.stderr)
        return 1

    slither_v1 = json.loads(SLITHER_V1_RAW.read_text(encoding="utf-8")) if SLITHER_V1_RAW.exists() else {}

    raw_items: List[dict] = []

    # 1. SmartBugs Curated (positive ground-truth categories + line numbers)
    for idx, entry in enumerate(json.loads(vuln_path.read_text(encoding="utf-8"))):
        sol_path = SB_ROOT / entry["path"]
        if not sol_path.exists():
            continue
        vulns = entry.get("vulnerabilities", [])
        cats = sorted({v["category"] for v in vulns})
        vuln_lines = sorted({ln for v in vulns for ln in v.get("lines", [])})
        raw_items.append({
            "source_dataset": "smartbugs-curated",
            "rel_path": entry["path"],
            "abs_path": sol_path,
            "pair_id": None,
            "positive_categories": cats,
            "primary_category": cats[0] if cats else "other",
            "positive_swcs": sorted({CATEGORY_TO_SWC.get(c, "OTHER") for c in cats}),
            "patched_swc": None,
            "vulnerable_lines": vuln_lines,
            "label_scope": "annotated_vulnerable_lines_only",
            "globally_safe_verified": False,
        })

    # 2. SWC-Registry vulnerable/fixed pairs (target-SWC-only patched labeling)
    for entry in json.loads(swc_idx_path.read_text(encoding="utf-8")):
        sol_path = SWC_EXTRACTED / entry["file"]
        if not sol_path.exists():
            continue
        swc_id = entry["swc_id"]
        is_vuln = entry["is_vulnerable"] == 1
        raw_items.append({
            "source_dataset": "swc-registry-pairs",
            "rel_path": f"extracted_swc/{entry['file']}",
            "abs_path": sol_path,
            "pair_id": entry["pair_id"],
            "positive_categories": [entry["category"]] if is_vuln else [],
            "primary_category": entry["category"],
            "positive_swcs": [swc_id] if is_vuln else [],
            "patched_swc": None if is_vuln else swc_id,
            "vulnerable_lines": [],
            "label_scope": "target_swc_vulnerable" if is_vuln else "target_swc_patched_only",
            "globally_safe_verified": False,  # Never assume global safety without full audit
        })

    n = len(raw_items)
    uf = UnionFind(n)
    sha_map: Dict[str, int] = {}
    norm_map: Dict[str, int] = {}
    pair_map: Dict[str, int] = {}
    token_sets: List[Set[str]] = []

    for i, item in enumerate(raw_items):
        raw_bytes = item["abs_path"].read_bytes()
        raw_sha = hashlib.sha256(raw_bytes).hexdigest()
        norm_text = normalize_code(raw_bytes.decode("utf-8", errors="ignore"))
        norm_sha = hashlib.sha256(norm_text.encode("utf-8")).hexdigest()
        item["sha256"] = raw_sha
        item["norm_sha256"] = norm_sha
        token_sets.append(tokenize(norm_text))

        if raw_sha in sha_map:
            uf.union(i, sha_map[raw_sha])
        else:
            sha_map[raw_sha] = i

        if norm_sha in norm_map:
            uf.union(i, norm_map[norm_sha])
        else:
            norm_map[norm_sha] = i

        if item["pair_id"]:
            if item["pair_id"] in pair_map:
                uf.union(i, pair_map[item["pair_id"]])
            else:
                pair_map[item["pair_id"]] = i

    # Near-duplicate clustering at Jaccard >= 0.70; uncertain matches logged (0.55 <= J < 0.70)
    merged_near_dups = []
    uncertain_matches = []
    for i in range(n):
        ti = token_sets[i]
        if len(ti) < 10:
            continue
        for j in range(i + 1, n):
            tj = token_sets[j]
            if len(tj) < 10:
                continue
            union_len = len(ti | tj)
            jaccard = len(ti & tj) / union_len if union_len else 0.0
            if jaccard >= HARD_JACCARD_THRESHOLD:
                if uf.find(i) != uf.find(j):
                    uf.union(i, j)
                    merged_near_dups.append({
                        "a": raw_items[i]["rel_path"],
                        "b": raw_items[j]["rel_path"],
                        "jaccard": round(jaccard, 4),
                    })
            elif jaccard >= UNCERTAIN_JACCARD_LOW and uf.find(i) != uf.find(j):
                uncertain_matches.append({
                    "a": raw_items[i]["rel_path"],
                    "b": raw_items[j]["rel_path"],
                    "jaccard": round(jaccard, 4),
                })

    root_to_pid: Dict[int, str] = {}
    pid_counter = 0
    compiled_records = []
    excluded_records = []

    for i, item in enumerate(raw_items):
        root = uf.find(i)
        if root not in root_to_pid:
            pid_counter += 1
            root_to_pid[root] = f"proj_v2_{pid_counter:03d}"
        project_id = root_to_pid[root]

        text = item["abs_path"].read_text(encoding="utf-8", errors="ignore")
        pragma = extract_pragma(text)
        solc_ver = select_solc_version(pragma)
        if solc_ver is None:
            excluded_records.append({
                "path": item["rel_path"],
                "source_dataset": item["source_dataset"],
                "project_id": project_id,
                "pragma": pragma,
                "reason": "unsupported_or_uninstalled_exact_pragma",
            })
            continue

        ok, err_msg = try_compile(item["abs_path"], solc_ver)
        if not ok:
            excluded_records.append({
                "path": item["rel_path"],
                "source_dataset": item["source_dataset"],
                "project_id": project_id,
                "pragma": pragma,
                "solc_version": solc_ver,
                "reason": "solc_compilation_failed",
                "detail": err_msg,
            })
            continue

        cid = f"{item['source_dataset']}:{item['abs_path'].stem}_{i}"
        compiled_records.append({
            "contract_id": cid,
            "source_dataset": item["source_dataset"],
            "project_id": project_id,
            "pair_id": item["pair_id"],
            "rel_path": item["rel_path"],
            "abs_path": str(item["abs_path"]),
            "sha256": item["sha256"],
            "norm_sha256": item["norm_sha256"],
            "pragma": pragma,
            "solc_version": solc_ver,
            "positive_categories": item["positive_categories"],
            "primary_category": item["primary_category"],
            "positive_swcs": item["positive_swcs"],
            "patched_swc": item["patched_swc"],
            "vulnerable_lines": item["vulnerable_lines"],
            "label_scope": item["label_scope"],
            "globally_safe_verified": item["globally_safe_verified"],
        })

    # Review every SWC pair and flag secondary Slither findings / scope
    slither_by_path = {}
    # Match by filename/path from v1 slither output if available
    v1_manifest_path = REPO_ROOT / "eval_pipeline" / "artifacts" / "manifest.json"
    if v1_manifest_path.exists():
        v1_m = json.loads(v1_manifest_path.read_text(encoding="utf-8"))
        for r in v1_m["contracts"]:
            if r["contract_id"] in slither_v1:
                slither_by_path[r["rel_path"]] = slither_v1[r["contract_id"]]["triggered_checks"]

    pair_groups: Dict[str, dict] = {}
    for r in compiled_records:
        if r["pair_id"]:
            pair_groups.setdefault(r["pair_id"], {})[r["label_scope"]] = r

    swc_review = []
    for pid, grp in sorted(pair_groups.items()):
        v = grp.get("target_swc_vulnerable")
        f = grp.get("target_swc_patched_only")
        if not v or not f:
            continue
        swc_id = v["positive_swcs"][0]
        f_checks = slither_by_path.get(f["rel_path"], [])
        v_checks = slither_by_path.get(v["rel_path"], [])
        swc_review.append({
            "pair_id": pid,
            "project_id": v["project_id"],
            "target_swc": swc_id,
            "in_security_scope": swc_id in SECURITY_SCOPE_SWCS,
            "vuln_path": v["rel_path"],
            "fixed_path": f["rel_path"],
            "vuln_slither_checks": v_checks,
            "fixed_slither_checks": f_checks,
            "fixed_has_secondary_slither_findings": len(f_checks) > 0,
            "recommended_negative_label": f"patched_for_{swc_id}_only",
        })

    manifest = {
        "version": "2.0.0",
        "similarity_rule": {
            "hard_merge_signals": [
                "exact_sha256",
                "comment_whitespace_normalized_sha256",
                "swc_pair_id",
                f"token_jaccard >= {HARD_JACCARD_THRESHOLD}",
            ],
            "uncertain_review_band": f"{UNCERTAIN_JACCARD_LOW} <= token_jaccard < {HARD_JACCARD_THRESHOLD}",
            "merged_near_duplicate_edges": len(merged_near_dups),
            "uncertain_borderline_pairs": len(uncertain_matches),
        },
        "total_candidates": len(raw_items),
        "compiled_count": len(compiled_records),
        "excluded_count": len(excluded_records),
        "unique_project_ids_compiled": len({r["project_id"] for r in compiled_records}),
        "swc_pairs_compiled": len(swc_review),
        "has_globally_audited_safe_negatives": False,
        "negative_label_note": (
            "No contract is labeled globally safe. SWC-registry *_fixed.sol contracts "
            "are labeled 'target_swc_patched_only' for their specific remediated SWC."
        ),
        "contracts": compiled_records,
    }

    (ARTIFACTS_V2 / "manifest_v2.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (ARTIFACTS_V2 / "exclusions_v2.json").write_text(json.dumps(excluded_records, indent=2), encoding="utf-8")
    (ARTIFACTS_V2 / "uncertain_matches_v2.json").write_text(json.dumps(uncertain_matches, indent=2), encoding="utf-8")
    (ARTIFACTS_V2 / "merged_near_dups_v2.json").write_text(json.dumps(merged_near_dups, indent=2), encoding="utf-8")
    (ARTIFACTS_V2 / "swc_pair_review_v2.json").write_text(json.dumps(swc_review, indent=2), encoding="utf-8")

    print(
        f"v2 Manifest built: {len(compiled_records)} compiled, {len(excluded_records)} excluded, "
        f"{manifest['unique_project_ids_compiled']} unique project_ids, "
        f"{len(merged_near_dups)} near-dup edges merged (J>={HARD_JACCARD_THRESHOLD}), "
        f"{len(uncertain_matches)} uncertain pairs ({UNCERTAIN_JACCARD_LOW}<=J<{HARD_JACCARD_THRESHOLD}), "
        f"{len(swc_review)} SWC pairs reviewed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
