"""Phase 1 & 2: Build leakage-resistant manifest across SmartBugs Curated + SWC-Registry pairs.

Fixes the generic-URL grouping bug (e.g., 'etherscan.io') by grouping only on:
  1. Exact file SHA-256
  2. Comment/whitespace-normalized code SHA-256
  3. Token Jaccard similarity >= 0.85 (connected components), logging uncertain
     pairs (0.75 <= J < 0.85) to artifacts/uncertain_duplicates.json
  4. Explicit SWC-registry vulnerable/fixed pair_id

Compiles every contract with pragma-matched solc (0.4.24, 0.4.25, 0.5.17) and
outputs artifacts/manifest.json and artifacts/exclusions.json.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SB_ROOT = REPO_ROOT / "external_benchmarks" / "smartbugs-curated"
SWC_EXTRACTED = pathlib.Path(__file__).resolve().parent / "extracted_swc"
ARTIFACTS_DIR = pathlib.Path(__file__).resolve().parent / "artifacts"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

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

INSTALLED_SOLC = ("0.4.24", "0.4.25", "0.5.17")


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
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    vuln_path = SB_ROOT / "vulnerabilities.json"
    swc_idx_path = SWC_EXTRACTED / "swc_pairs_index.json"
    if not vuln_path.exists() or not swc_idx_path.exists():
        print("ERROR: Missing smartbugs-curated or extracted SWC pairs.", file=sys.stderr)
        return 1

    raw_items: List[dict] = []

    # 1. Load SmartBugs Curated (all vulnerable)
    for entry in json.loads(vuln_path.read_text(encoding="utf-8")):
        sol_path = SB_ROOT / entry["path"]
        if not sol_path.exists():
            continue
        cats = sorted({v["category"] for v in entry.get("vulnerabilities", [])})
        raw_items.append({
            "source_dataset": "smartbugs-curated",
            "rel_path": entry["path"],
            "abs_path": sol_path,
            "pair_id": None,
            "source_url": entry.get("source", ""),
            "categories": cats,
            "primary_category": cats[0] if cats else "other",
            "swc_ids": sorted({CATEGORY_TO_SWC.get(c, "OTHER") for c in cats}),
            "is_vulnerable": 1,
        })

    # 2. Load SWC-Registry matched vulnerable/fixed pairs
    for entry in json.loads(swc_idx_path.read_text(encoding="utf-8")):
        sol_path = SWC_EXTRACTED / entry["file"]
        if not sol_path.exists():
            continue
        raw_items.append({
            "source_dataset": "swc-registry-pairs",
            "rel_path": f"extracted_swc/{entry['file']}",
            "abs_path": sol_path,
            "pair_id": entry["pair_id"],
            "source_url": f"swc-registry:{entry['swc_id']}",
            "categories": [entry["category"]] if entry["is_vulnerable"] else [],
            "primary_category": entry["category"],
            "swc_ids": [entry["swc_id"]],
            "is_vulnerable": entry["is_vulnerable"],
        })

    # Compute hashes and token sets for duplicate/family detection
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

    # Token Jaccard similarity check (>=0.85 merged; 0.75-0.85 logged for review)
    uncertain_pairs = []
    for i in range(n):
        ti = token_sets[i]
        if len(ti) < 10:
            continue
        for j in range(i + 1, n):
            if uf.find(i) == uf.find(j):
                continue
            tj = token_sets[j]
            if len(tj) < 10:
                continue
            inter = len(ti & tj)
            union = len(ti | tj)
            jaccard = inter / union if union else 0.0
            if jaccard >= 0.85:
                uf.union(i, j)
            elif jaccard >= 0.75:
                uncertain_pairs.append({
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
            root_to_pid[root] = f"proj_{pid_counter:03d}"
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

        compiled_records.append({
            "contract_id": f"{item['source_dataset']}:{item['abs_path'].stem}_{i}",
            "source_dataset": item["source_dataset"],
            "project_id": project_id,
            "pair_id": item["pair_id"],
            "rel_path": item["rel_path"],
            "abs_path": str(item["abs_path"]),
            "sha256": item["sha256"],
            "norm_sha256": item["norm_sha256"],
            "pragma": pragma,
            "solc_version": solc_ver,
            "categories": item["categories"],
            "primary_category": item["primary_category"],
            "swc_ids": item["swc_ids"],
            "is_vulnerable": item["is_vulnerable"],
        })

    vuln_count = sum(1 for r in compiled_records if r["is_vulnerable"] == 1)
    safe_count = sum(1 for r in compiled_records if r["is_vulnerable"] == 0)

    manifest = {
        "benchmarks": ["smartbugs-curated (Apache-2.0)", "swc-registry-pairs (MIT)"],
        "has_reliable_safe_negatives": safe_count > 0,
        "negative_scope_note": (
            "Negative examples (is_vulnerable=0) come exclusively from SWC-registry "
            "*_fixed.sol counterparts, which are fixed with respect to their target SWC "
            "and represent small unit-level contracts."
        ),
        "total_candidates": len(raw_items),
        "compiled_count": len(compiled_records),
        "vulnerable_count": vuln_count,
        "fixed_safe_count": safe_count,
        "excluded_count": len(excluded_records),
        "unique_project_ids_compiled": len({r["project_id"] for r in compiled_records}),
        "uncertain_duplicate_pairs_count": len(uncertain_pairs),
        "contracts": compiled_records,
    }

    (ARTIFACTS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (ARTIFACTS_DIR / "exclusions.json").write_text(json.dumps(excluded_records, indent=2), encoding="utf-8")
    (ARTIFACTS_DIR / "uncertain_duplicates.json").write_text(json.dumps(uncertain_pairs, indent=2), encoding="utf-8")

    print(
        f"Manifest built: {len(compiled_records)} compiled "
        f"({vuln_count} vuln, {safe_count} fixed-safe), "
        f"{len(excluded_records)} excluded, "
        f"{manifest['unique_project_ids_compiled']} unique project_ids, "
        f"{len(uncertain_pairs)} uncertain duplicate pairs."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
