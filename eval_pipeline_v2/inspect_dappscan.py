"""Inspect DAppSCAN SWCsource-mapped Solidity files (pragmas, SPDX, imports, paths)."""

import collections
import json
import os
import re

BASE = r"\\?\d:\bc research paper\external_benchmarks\DAppSCAN"
SWC_ROOT = BASE + r"\DAppSCAN-source\SWCsource"

INFO_SWCS = {"SWC-102", "SWC-103", "SWC-108", "SWC-131", "SWC-135"}

jsons = [
    os.path.join(dp, f)
    for dp, _, fs in os.walk(SWC_ROOT)
    for f in fs
    if f.endswith(".json")
]

found = 0
missing = 0
pragmas = collections.Counter()
spdx = collections.Counter()
imp_types = collections.Counter()
info_no_npm = 0
sec_no_npm = 0
len_gt_260 = 0

for j in jsons:
    d = json.loads(open(j, encoding="utf-8", errors="ignore").read())
    fp = d.get("filePath", "").replace("/", os.sep)
    full = os.path.join(BASE, fp)
    if not os.path.exists(full):
        missing += 1
        continue
    found += 1
    if len(full) >= 260:
        len_gt_260 += 1
    txt = open(full, encoding="utf-8", errors="ignore").read()
    mp = re.search(r"pragma\s+solidity\s+([^;]+);", txt)
    if mp:
        p = mp.group(1).strip()
        mver = re.search(r"0\.(\d+)", p)
        pragmas["0." + mver.group(1) if mver else p] += 1
    else:
        pragmas["none"] += 1
    ms = re.search(r"SPDX-License-Identifier:\s*([^\r\n*/]+)", txt)
    spdx[ms.group(1).strip() if ms else "unspecified"] += 1
    imps = re.findall(r"""import\s+[^;]*["']([^"']+)["']\s*;""", txt)
    if not imps:
        imp_types["no_imports"] += 1
        has_npm = False
    elif any(i.startswith("@") or (not i.startswith(".")) for i in imps):
        imp_types["has_external_pkg_import"] += 1
        has_npm = True
    else:
        imp_types["relative_imports_only"] += 1
        has_npm = False

    swcs = {"-".join(s["category"].split("-")[:2]) for s in d.get("SWCs", [])}
    is_info = swcs <= INFO_SWCS
    if not has_npm:
        if is_info:
            info_no_npm += 1
        else:
            sec_no_npm += 1

print("Found:", found, "Missing:", missing, "Path>=260:", len_gt_260)
print("Pragma minor versions:", dict(sorted(pragmas.items())))
print("Imports:", dict(imp_types))
print("Non-npm files -> info_only:", info_no_npm, "has_security_swc:", sec_no_npm)
print("Top SPDX:", spdx.most_common(10))
