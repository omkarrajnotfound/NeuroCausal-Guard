"""Stage 2: Build audited, leakage-resistant DAppSCAN manifest (0.4.x - 0.8.x).

Reads all 948 SWCsource-mapped Solidity files from external_benchmarks/DAppSCAN,
respects SPDX licenses (excludes UNLICENSED/Unlicensed), matches pragma to
installed solc versions (via solc-select), compiles with solc (resolving
project-local imports), deduplicates across projects by SHA-256 / normalized
hash / Jaccard >= 0.70, and saves artifacts to eval_pipeline_v2/stage2_dappscan/.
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
DAPPSCAN_BASE = r"\\?\d:\bc research paper\external_benchmarks\DAppSCAN"
SWC_ROOT = DAPPSCAN_BASE + r"\DAppSCAN-source\SWCsource"
OUT_DIR = pathlib.Path(__file__).resolve().parent / "stage2_dappscan"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

INFO_SWCS = {"SWC-102", "SWC-103", "SWC-108", "SWC-131", "SWC-135"}
SECURITY_SWCS = {
    "SWC-100", "SWC-101", "SWC-104", "SWC-105", "SWC-106", "SWC-107",
    "SWC-112", "SWC-113", "SWC-114", "SWC-115", "SWC-116", "SWC-118",
    "SWC-119", "SWC-120", "SWC-124", "SWC-128", "SWC-129",
}
HARD_JACCARD_THRESHOLD = 0.70


def get_installed_solc_versions() -> List[str]:
    exe = str(VENV_SCRIPTS / "solc-select.exe")
    out = subprocess.check_output([exe, "versions"], text=True)
    vers = []
    for line in out.splitlines():
        m = re.match(r"^(\d+\.\d+\.\d+)", line.strip())
        if m:
            vers.append(m.group(1))
    return sorted(vers, key=lambda s: tuple(int(p) for p in s.split(".")))


def parse_ver(v: str) -> Tuple[int, int, int]:
    a, b, c = v.split(".")
    return int(a), int(b), int(c)


def satisfies_pragma(ver: str, pragma: str) -> bool:
    v = parse_ver(ver)
    p = pragma.strip()
    # Exact version e.g. 0.6.12
    if re.fullmatch(r"\d+\.\d+\.\d+", p):
        return v == parse_ver(p)
    # Caret ^0.x.y
    m = re.fullmatch(r"\^(\d+)\.(\d+)\.(\d+)", p)
    if m:
        maj, min_, pat = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if maj == 0:
            return v[0] == 0 and v[1] == min_ and v[2] >= pat
        return v[0] == maj and v >= (maj, min_, pat)
    # Compound comparators e.g. >=0.6.0 <0.8.0
    comps = re.findall(r"(<=|>=|<|>|=)\s*(\d+\.\d+\.\d+)", p)
    if comps:
        for op, rhs in comps:
            rv = parse_ver(rhs)
            if op == ">=" and not (v >= rv):
                return False
            if op == "<=" and not (v <= rv):
                return False
            if op == ">" and not (v > rv):
                return False
            if op == "<" and not (v < rv):
                return False
            if op == "=" and not (v == rv):
                return False
        return True
    return False


def select_solc(pragma: Optional[str], installed: List[str]) -> Optional[str]:
    if not pragma:
        return "0.5.17" if "0.5.17" in installed else (installed[-1] if installed else None)
    matches = [v for v in installed if satisfies_pragma(v, pragma)]
    if matches:
        return matches[-1]
    return None


def normalize_code(text: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    no_line = re.sub(r"//.*", " ", no_block)
    return re.sub(r"\s+", " ", no_line).strip()


def tokenize(norm_text: str) -> Set[str]:
    return set(re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", norm_text))


def find_project_root(rel_fp: str) -> str:
    # DAppSCAN-source/contracts/<AuditDir>/<RepoDir>/...
    parts = rel_fp.replace("\\", "/").split("/")
    if len(parts) >= 4:
        return os.path.join(DAPPSCAN_BASE, *parts[:4])
    return os.path.dirname(os.path.join(DAPPSCAN_BASE, rel_fp))


def try_compile(full_path: str, proj_root: str, solc_ver: str) -> Tuple[bool, str]:
    env = os.environ.copy()
    env["PATH"] = str(VENV_SCRIPTS) + os.pathsep + env.get("PATH", "")
    env["SOLC_VERSION"] = solc_ver
    solc_exe = str(VENV_SCRIPTS / "solc.exe")

    # Strip \\?\ for solc CLI when length < 255
    cli_file = full_path[4:] if full_path.startswith("\\\\?\\") and len(full_path) < 255 else full_path
    cli_root = proj_root[4:] if proj_root.startswith("\\\\?\\") and len(proj_root) < 255 else proj_root

    cmd = [solc_exe, "--bin", "--allow-paths", f".,{cli_root}", cli_file]
    # Add OZ remapping if node_modules/@openzeppelin exists in proj_root
    nm = os.path.join(cli_root, "node_modules")
    if os.path.isdir(nm):
        cmd.insert(2, f"@openzeppelin/={os.path.join(nm, '@openzeppelin')}/")

    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30, cwd=cli_root if os.path.isdir(cli_root) else None)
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
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    installed = get_installed_solc_versions()
    print("Installed solc versions:", installed, flush=True)

    jsons = sorted(
        os.path.join(dp, f)
        for dp, _, fs in os.walk(SWC_ROOT)
        for f in fs
        if f.endswith(".json")
    )

    candidates = []
    excluded = []

    for j in jsons:
        d = json.loads(open(j, encoding="utf-8", errors="ignore").read())
        rel_fp = d.get("filePath", "")
        full = os.path.join(DAPPSCAN_BASE, rel_fp.replace("/", os.sep))
        audit_dir = os.path.relpath(j, SWC_ROOT).split(os.sep)[0]

        if not os.path.exists(full):
            excluded.append({"filePath": rel_fp, "audit_dir": audit_dir, "reason": "missing_file"})
            continue

        raw_bytes = open(full, "rb").read()
        txt = raw_bytes.decode("utf-8", errors="ignore")
        ms = re.search(r"SPDX-License-Identifier:\s*([^\r\n*/]+)", txt)
        spdx = ms.group(1).strip() if ms else "unspecified"
        if spdx.upper() == "UNLICENSED":
            excluded.append({"filePath": rel_fp, "audit_dir": audit_dir, "spdx": spdx, "reason": "unlicensed_spdx"})
            continue

        mp = re.search(r"pragma\s+solidity\s+([^;]+);", txt)
        pragma = mp.group(1).strip() if mp else None
        solc_ver = select_solc(pragma, installed)
        if not solc_ver:
            excluded.append({"filePath": rel_fp, "audit_dir": audit_dir, "pragma": pragma, "reason": "no_matching_installed_solc"})
            continue

        proj_root = find_project_root(rel_fp)
        ok, err = try_compile(full, proj_root, solc_ver)
        if not ok:
            excluded.append({"filePath": rel_fp, "audit_dir": audit_dir, "pragma": pragma, "solc_version": solc_ver, "reason": "solc_compile_failed", "detail": err})
            continue

        swcs = sorted({"-".join(s["category"].split("-")[:2]) for s in d.get("SWCs", [])})
        sec_swcs = sorted(s for s in swcs if s in SECURITY_SWCS)
        is_info_only = set(swcs) <= INFO_SWCS

        norm_txt = normalize_code(txt)
        candidates.append({
            "rel_path": rel_fp,
            "abs_path": full,
            "proj_root": proj_root,
            "audit_dir": audit_dir,
            "spdx": spdx,
            "pragma": pragma,
            "solc_version": solc_ver,
            "all_swcs": swcs,
            "security_swcs": sec_swcs,
            "is_info_only_audited": is_info_only,
            "has_security_swc": len(sec_swcs) > 0,
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "norm_sha256": hashlib.sha256(norm_txt.encode("utf-8")).hexdigest(),
            "_toks": tokenize(norm_txt),
        })

    # Group into leakage-resistant project_ids (audit_dir + SHA-256 + norm_sha256 + Jaccard >= 0.70)
    n = len(candidates)
    uf = UnionFind(n)
    audit_map: Dict[str, int] = {}
    sha_map: Dict[str, int] = {}
    norm_map: Dict[str, int] = {}

    for i, c in enumerate(candidates):
        for key, mp in [(c["audit_dir"], audit_map), (c["sha256"], sha_map), (c["norm_sha256"], norm_map)]:
            if key in mp:
                uf.union(i, mp[key])
            else:
                mp[key] = i

    near_dups = []
    for i in range(n):
        ti = candidates[i]["_toks"]
        if len(ti) < 15:
            continue
        for j in range(i + 1, n):
            if uf.find(i) == uf.find(j):
                continue
            tj = candidates[j]["_toks"]
            if len(tj) < 15:
                continue
            jac = len(ti & tj) / len(ti | tj)
            if jac >= HARD_JACCARD_THRESHOLD:
                uf.union(i, j)
                near_dups.append({"a": candidates[i]["rel_path"], "b": candidates[j]["rel_path"], "jaccard": round(jac, 4)})

    root_to_pid: Dict[int, str] = {}
    pid_cnt = 0
    final_records = []
    for i, c in enumerate(candidates):
        rt = uf.find(i)
        if rt not in root_to_pid:
            pid_cnt += 1
            root_to_pid[rt] = f"dapp_proj_{pid_cnt:03d}"
        rec = {k: v for k, v in c.items() if k != "_toks"}
        rec["contract_id"] = f"dappscan_{i:04d}"
        rec["project_id"] = root_to_pid[rt]
        final_records.append(rec)

    info_cnt = sum(1 for r in final_records if r["is_info_only_audited"])
    sec_cnt = sum(1 for r in final_records if r["has_security_swc"])
    info_projs = len({r["project_id"] for r in final_records if r["is_info_only_audited"]})
    sec_projs = len({r["project_id"] for r in final_records if r["has_security_swc"]})

    manifest = {
        "benchmark": "InPlusLab/DAppSCAN (DAppSCAN-source)",
        "license_note": "No root LICENSE file in InPlusLab/DAppSCAN; underlying repos retain upstream SPDX licenses. UNLICENSED contracts excluded.",
        "total_swcsource_entries": len(jsons),
        "compiled_count": len(final_records),
        "excluded_count": len(excluded),
        "unique_project_ids": len(root_to_pid),
        "info_only_audited_count": info_cnt,
        "info_only_projects": info_projs,
        "has_security_swc_count": sec_cnt,
        "security_swc_projects": sec_projs,
        "cross_project_near_dups_merged": len(near_dups),
        "contracts": final_records,
    }

    (OUT_DIR / "dappscan_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (OUT_DIR / "dappscan_exclusions.json").write_text(json.dumps(excluded, indent=2), encoding="utf-8")
    (OUT_DIR / "dappscan_near_dups.json").write_text(json.dumps(near_dups, indent=2), encoding="utf-8")

    print(
        f"DAppSCAN manifest: {len(final_records)} compiled ({sec_cnt} security-SWC across {sec_projs} projs; "
        f"{info_cnt} info-only across {info_projs} projs), {len(excluded)} excluded, "
        f"{len(root_to_pid)} unique project_ids."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
