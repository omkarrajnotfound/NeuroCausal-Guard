"""Extract verified vulnerable/fixed Solidity pairs from SWC-registry docs.

Reads external_benchmarks/SWC-registry/entries/docs/SWC-*.md (MIT License),
extracts paired <name>.sol and <name>_fixed.sol code blocks, and writes them to
eval_pipeline/extracted_swc/ along with swc_pairs_index.json.
"""

from __future__ import annotations

import json
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SWC_DOCS = REPO_ROOT / "external_benchmarks" / "SWC-registry" / "entries" / "docs"
OUT_DIR = pathlib.Path(__file__).resolve().parent / "extracted_swc"

SWC_TO_CATEGORY = {
    "SWC-100": "access_control",
    "SWC-101": "arithmetic",
    "SWC-104": "unchecked_low_level_calls",
    "SWC-105": "access_control",
    "SWC-106": "access_control",
    "SWC-107": "reentrancy",
    "SWC-112": "access_control",
    "SWC-113": "denial_of_service",
    "SWC-114": "front_running",
    "SWC-115": "access_control",
    "SWC-116": "time_manipulation",
    "SWC-118": "access_control",
    "SWC-120": "bad_randomness",
    "SWC-124": "access_control",
    "SWC-128": "denial_of_service",
    "SWC-129": "short_addresses",
}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []

    for md_path in sorted(SWC_DOCS.glob("SWC-*.md")):
        swc_id = md_path.stem
        txt = md_path.read_text(encoding="utf-8", errors="ignore")
        sections = re.split(r"^###\s+", txt, flags=re.M)[1:]

        blocks = {}
        for sec in sections:
            lines = sec.splitlines()
            if not lines:
                continue
            fname = lines[0].strip()
            if not fname.endswith(".sol"):
                continue
            m = re.search(r"```solidity\r?\n(.*?)```", sec, re.S)
            if m:
                blocks[fname] = m.group(1)

        # Keep only matched <name>.sol + <name>_fixed.sol pairs
        for fname, code in blocks.items():
            if not fname.endswith("_fixed.sol"):
                continue
            vuln_name = fname[:-10] + ".sol"
            if vuln_name not in blocks:
                continue

            pair_id = f"swc_{swc_id}_{vuln_name[:-4]}"
            cat = SWC_TO_CATEGORY.get(swc_id, "other")

            for label, sol_name, sol_code in [
                (1, vuln_name, blocks[vuln_name]),
                (0, fname, code),
            ]:
                rel_out = pathlib.Path(swc_id) / sol_name
                dest = OUT_DIR / rel_out
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(sol_code, encoding="utf-8")
                records.append({
                    "pair_id": pair_id,
                    "swc_id": swc_id,
                    "category": cat,
                    "is_vulnerable": label,
                    "file": str(rel_out).replace("\\", "/"),
                })

    (OUT_DIR / "swc_pairs_index.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Extracted {len(records)} SWC-registry contracts ({len(records)//2} vulnerable/fixed pairs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
