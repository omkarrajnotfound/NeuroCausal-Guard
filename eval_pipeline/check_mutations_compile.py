"""Phase 3: Check compilation of syntactic mutations (behaviorally_unverified).

Tests whether regex-based identifier renaming and dead-code insertion compile
with solc on fold_0 contracts. Because Forge/EVM behavioral equivalence testing
is unavailable locally, all mutations are explicitly labeled
'behaviorally_unverified' and excluded from robustness claims.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = pathlib.Path(__file__).resolve().parent / "artifacts"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"


def mutate_deadcode(code: str) -> str:
    """Insert an unreachable branch inside the first function body."""
    snippet = "\n        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == 0 && false) { uint256 _dead_x = 1; _dead_x++; }\n"
    m = re.search(r"(function\s+[^{]+\{)", code)
    if not m:
        return code
    idx = m.end()
    return code[:idx] + snippet + code[idx:]


def try_compile_text(code: str, solc_ver: str) -> bool:
    env = os.environ.copy()
    env["PATH"] = str(VENV_SCRIPTS) + os.pathsep + env.get("PATH", "")
    env["SOLC_VERSION"] = solc_ver
    solc_exe = str(VENV_SCRIPTS / "solc.exe")
    with tempfile.NamedTemporaryFile("w", suffix=".sol", delete=False, encoding="utf-8") as tmp:
        tmp.write(code)
        tmp_path = tmp.name
    try:
        proc = subprocess.run([solc_exe, "--bin", tmp_path], env=env, capture_output=True, text=True, timeout=20)
        return proc.returncode == 0
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def main() -> int:
    manifest = json.loads((ARTIFACTS_DIR / "manifest.json").read_text(encoding="utf-8"))
    splits = json.loads((ARTIFACTS_DIR / "splits_v1.json").read_text(encoding="utf-8"))
    fold0_pids = set(splits["folds"]["fold_0"]["project_ids"])
    sample = [c for c in manifest["contracts"] if c["project_id"] in fold0_pids]

    compiled_ok = 0
    compiled_fail = 0
    for c in sample:
        code = pathlib.Path(c["abs_path"]).read_text(encoding="utf-8", errors="ignore")
        mut_code = mutate_deadcode(code)
        if try_compile_text(mut_code, c["solc_version"]):
            compiled_ok += 1
        else:
            compiled_fail += 1

    report = {
        "scope": "fold_0 syntactic deadcode compilation check",
        "behavioral_equivalence_verified": False,
        "status_label": "behaviorally_unverified_excluded_from_robustness_claims",
        "tested_count": len(sample),
        "compiled_ok": compiled_ok,
        "compiled_fail": compiled_fail,
    }
    (ARTIFACTS_DIR / "mutation_compile_check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Mutation compile check (fold_0, behaviorally_unverified): {compiled_ok}/{len(sample)} compiled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
