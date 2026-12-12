"""Phase 4 (v2): Run Phase 3-justified empirical analyses on manifest_v2.json.

Runs inside .venv_eval (slither-analyzer 0.11.6 + solc-select 1.2.0).
Does NOT train a supervised GNN classifier on inadequate negative labels.
Instead executes three leakage-free, assumption-verified analyses:
  RQ1: SlithIR Causal Taint Slicer ground-truth vulnerable-line retention &
       graph compression on SmartBugs Curated (per-contract & per-project-cluster).
  RQ2: Target-SWC structural sensitivity of SlithIR T-CPGs and Slither detectors
       across all 29 matched SWC-registry vulnerable/fixed pairs.
  RQ3: Per-category recall of Slither static detectors (per-contract and
       cluster-weighted across independent project_ids with bootstrap 95% CIs).

Saves all raw outputs, config, tool versions, and logs to eval_pipeline_v2/results/.
"""

from __future__ import annotations

import json
import os
import pathlib
import platform
import random
import time
from collections import defaultdict, deque
from typing import Dict, List, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_V2 = pathlib.Path(__file__).resolve().parent / "artifacts"
RESULTS_V2 = pathlib.Path(__file__).resolve().parent / "results"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

os.environ["PATH"] = str(VENV_SCRIPTS) + os.pathsep + os.environ.get("PATH", "")

import slither as slither_pkg  # noqa: E402
from slither.slither import Slither  # noqa: E402
from slither.detectors import all_detectors  # noqa: E402
from slither.detectors.abstract_detector import AbstractDetector  # noqa: E402
from slither.slithir.operations import (  # noqa: E402
    HighLevelCall,
    LowLevelCall,
    Send,
    Transfer,
)
from slither.core.variables.state_variable import StateVariable  # noqa: E402

SOURCE_KEYWORDS = {"msg.sender", "msg.value", "msg.data", "tx.origin", "block.timestamp", "now"}

TARGET_ARGUMENTS = {
    "reentrancy-eth",
    "reentrancy-no-eth",
    "reentrancy-balance",
    "unchecked-lowlevel",
    "unchecked-send",
    "suicidal",
    "arbitrary-send-eth",
    "tx-origin",
    "controlled-delegatecall",
    "weak-prng",
    "timestamp",
    "divide-before-multiply",
    "incorrect-equality",
    "uninitialized-state",
    "uninitialized-storage",
    "locked-ether",
    "shadowing-state",
    "protected-vars",
}

SECURITY_DETECTORS = [
    cls
    for cls in (getattr(all_detectors, name) for name in dir(all_detectors))
    if isinstance(cls, type)
    and issubclass(cls, AbstractDetector)
    and cls is not AbstractDetector
    and getattr(cls, "ARGUMENT", "") in TARGET_ARGUMENTS
]

# Mapping from SmartBugs categories to Slither detector arguments for category-aware recall
CATEGORY_TO_SLITHER = {
    "reentrancy": {"reentrancy-eth", "reentrancy-no-eth", "reentrancy-balance"},
    "access_control": {"suicidal", "arbitrary-send-eth", "tx-origin", "controlled-delegatecall", "protected-vars"},
    "unchecked_low_level_calls": {"unchecked-lowlevel", "unchecked-send"},
    "bad_randomness": {"weak-prng", "timestamp"},
    "time_manipulation": {"timestamp"},
    "arithmetic": {"divide-before-multiply"},
}


def is_sink_ir(ir) -> bool:
    if isinstance(ir, (LowLevelCall, HighLevelCall, Send, Transfer)):
        return True
    lval = getattr(ir, "lvalue", None)
    return isinstance(lval, StateVariable)


def is_source_ir(ir, fn_params: Set[str]) -> bool:
    for r in getattr(ir, "read", []):
        name = str(r)
        if name in SOURCE_KEYWORDS or name in fn_params:
            return True
    return False


def bfs_reach(adj: Dict[int, Set[int]], starts: Set[int]) -> Set[int]:
    visited = set(starts)
    q = deque(starts)
    while q:
        curr = q.popleft()
        for nxt in adj.get(curr, ()):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)
    return visited


def extract_with_lines(sol_path: pathlib.Path, solc_ver: str) -> dict:
    os.environ["SOLC_VERSION"] = solc_ver
    sl = Slither(str(sol_path))

    for det in SECURITY_DETECTORS:
        sl.register_detector(det)
    det_res = sl.run_detectors()
    triggered = sorted({
        item["check"]
        for grp in det_res
        for item in grp
        if isinstance(item, dict) and "check" in item
    })

    nodes: List[dict] = []
    edges: List[Tuple[int, int, str]] = []
    fwd_adj: Dict[int, Set[int]] = defaultdict(set)
    bwd_adj: Dict[int, Set[int]] = defaultdict(set)
    sources: Set[int] = set()
    sinks: Set[int] = set()

    def add_edge(u: int, v: int, etype: str) -> None:
        edges.append((u, v, etype))
        fwd_adj[u].add(v)
        bwd_adj[v].add(u)

    for contract in sl.contracts:
        state_writers: Dict[str, List[int]] = defaultdict(list)
        state_readers: Dict[str, List[int]] = defaultdict(list)

        for fn in contract.functions_and_modifiers_declared:
            fn_params = {p.name for p in fn.parameters if p.name}
            last_def: Dict[str, int] = {}
            cfg_first: Dict[int, int] = {}
            cfg_last: Dict[int, int] = {}

            for cfg_node in fn.nodes:
                src_lines = set(getattr(cfg_node.source_mapping, "lines", []) or [])
                prev_gid = None
                for ir in cfg_node.irs_ssa:
                    gid = len(nodes)
                    src_flag = is_source_ir(ir, fn_params)
                    snk_flag = is_sink_ir(ir)
                    if src_flag:
                        sources.add(gid)
                    if snk_flag:
                        sinks.add(gid)

                    nodes.append({
                        "op": type(ir).__name__,
                        "is_source": src_flag,
                        "is_sink": snk_flag,
                        "lines": sorted(src_lines),
                    })

                    if cfg_node.node_id not in cfg_first:
                        cfg_first[cfg_node.node_id] = gid
                    cfg_last[cfg_node.node_id] = gid

                    if prev_gid is not None:
                        add_edge(prev_gid, gid, "CFG")
                    prev_gid = gid

                    for r in getattr(ir, "read", []):
                        rn = str(r)
                        if rn in last_def:
                            add_edge(last_def[rn], gid, "DFG")
                        if isinstance(r, StateVariable):
                            state_readers[r.name].append(gid)

                    lval = getattr(ir, "lvalue", None)
                    if lval is not None:
                        last_def[str(lval)] = gid
                        if isinstance(lval, StateVariable):
                            state_writers[lval.name].append(gid)

            for cfg_node in fn.nodes:
                if cfg_node.node_id not in cfg_last:
                    continue
                u = cfg_last[cfg_node.node_id]
                for son in cfg_node.sons:
                    if son.node_id in cfg_first:
                        add_edge(u, cfg_first[son.node_id], "CFG")

        for svar, writers in state_writers.items():
            for w in writers:
                for r in state_readers.get(svar, []):
                    if w != r:
                        add_edge(w, r, "STORAGE_DEP")

    fallback_mode = "intersection"
    if not sources and nodes:
        sources.add(0)
        fallback_mode = "source0_intersection"

    fwd_reach = bfs_reach(fwd_adj, sources)
    bwd_reach = bfs_reach(bwd_adj, sinks)
    sliced_ids = fwd_reach & bwd_reach
    if not sliced_ids and bwd_reach:
        sliced_ids = bwd_reach
        fallback_mode = "backward_only_fallback"
    elif not sliced_ids and nodes:
        sliced_ids = set(range(len(nodes)))
        fallback_mode = "full_graph_fallback"

    raw_lines: Set[int] = set()
    for nd in nodes:
        raw_lines.update(nd["lines"])

    sliced_lines: Set[int] = set()
    sliced_sig = []
    for i in sorted(sliced_ids):
        sliced_lines.update(nodes[i]["lines"])
        sliced_sig.append((nodes[i]["op"], nodes[i]["is_source"], nodes[i]["is_sink"]))

    sliced_edges = [(u, v, et) for u, v, et in edges if u in sliced_ids and v in sliced_ids]

    return {
        "triggered_checks": triggered,
        "raw_nodes": len(nodes),
        "raw_edges": len(edges),
        "sliced_nodes": len(sliced_ids),
        "sliced_edges": len(sliced_edges),
        "fallback_mode": fallback_mode,
        "raw_lines": sorted(raw_lines),
        "sliced_lines": sorted(sliced_lines),
        "sliced_signature": sliced_sig,
    }


def cluster_bootstrap_ci(cluster_vals: List[float], n_boot: int = 1000, seed: int = 42) -> Tuple[float, float, float]:
    rng = random.Random(seed)
    k = len(cluster_vals)
    if k == 0:
        return 0.0, 0.0, 0.0
    mean_val = sum(cluster_vals) / k
    boots = []
    for _ in range(n_boot):
        sample = [cluster_vals[rng.randrange(k)] for _ in range(k)]
        boots.append(sum(sample) / k)
    boots.sort()
    lo = boots[int(0.025 * n_boot)]
    hi = boots[int(0.975 * n_boot)]
    return round(mean_val * 100, 2), round(lo * 100, 2), round(hi * 100, 2)


def main() -> int:
    RESULTS_V2.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    manifest = json.loads((ARTIFACTS_V2 / "manifest_v2.json").read_text(encoding="utf-8"))
    swc_review = json.loads((ARTIFACTS_V2 / "swc_pair_review_v2.json").read_text(encoding="utf-8"))

    extracted = {}
    failures = []
    for c in manifest["contracts"]:
        cid = c["contract_id"]
        try:
            res = extract_with_lines(pathlib.Path(c["abs_path"]), c["solc_version"])
            extracted[cid] = res
        except Exception as exc:
            failures.append({"contract_id": cid, "rel_path": c["rel_path"], "error": str(exc)})

    # RQ1 & RQ3: SmartBugs Curated vulnerable-line retention & Slither per-category recall
    sb_contracts = [c for c in manifest["contracts"] if c["source_dataset"] == "smartbugs-curated" and c["contract_id"] in extracted]

    rq1_rows = []
    cat_stats = defaultdict(list)
    proj_line_ret = defaultdict(list)
    proj_node_red = defaultdict(list)
    proj_slither_any = defaultdict(list)
    proj_slither_cat = defaultdict(lambda: defaultdict(list))

    for c in sb_contracts:
        cid = c["contract_id"]
        ex = extracted[cid]
        v_lines = set(c["vulnerable_lines"])
        raw_l = set(ex["raw_lines"])
        sl_l = set(ex["sliced_lines"])

        ret_raw = len(v_lines & raw_l) / len(v_lines) if v_lines else 0.0
        ret_sliced = len(v_lines & sl_l) / len(v_lines) if v_lines else 0.0
        node_red = 1.0 - (ex["sliced_nodes"] / ex["raw_nodes"]) if ex["raw_nodes"] > 0 else 0.0

        any_hit = 1.0 if len(ex["triggered_checks"]) > 0 else 0.0
        rq1_rows.append({
            "contract_id": cid,
            "project_id": c["project_id"],
            "rel_path": c["rel_path"],
            "primary_category": c["primary_category"],
            "vulnerable_lines_count": len(v_lines),
            "raw_ir_line_recall": round(ret_raw, 4),
            "sliced_line_recall": round(ret_sliced, 4),
            "raw_nodes": ex["raw_nodes"],
            "sliced_nodes": ex["sliced_nodes"],
            "raw_edges": ex["raw_edges"],
            "sliced_edges": ex["sliced_edges"],
            "fallback_mode": ex["fallback_mode"],
            "slither_checks": ex["triggered_checks"],
        })

        proj_line_ret[c["project_id"]].append(ret_sliced)
        proj_node_red[c["project_id"]].append(node_red)
        proj_slither_any[c["project_id"]].append(any_hit)

        for cat in c["positive_categories"]:
            cat_stats[cat].append((ret_raw, ret_sliced, node_red, any_hit, c["project_id"]))
            expected = CATEGORY_TO_SLITHER.get(cat)
            if expected is not None:
                cat_hit = 1.0 if bool(set(ex["triggered_checks"]) & expected) else 0.0
                proj_slither_cat[cat][c["project_id"]].append(cat_hit)

    per_category_summary = {}
    for cat, items in sorted(cat_stats.items()):
        by_p = defaultdict(list)
        for rr, rs, nr, ah, pid in items:
            by_p[pid].append((rr, rs, nr, ah))
        p_rs = [sum(x[1] for x in v) / len(v) for v in by_p.values()]
        p_nr = [sum(x[2] for x in v) / len(v) for v in by_p.values()]
        p_ah = [sum(x[3] for x in v) / len(v) for v in by_p.values()]
        rs_mean, rs_lo, rs_hi = cluster_bootstrap_ci(p_rs)
        ah_mean, ah_lo, ah_hi = cluster_bootstrap_ci(p_ah)

        cat_specific = None
        if cat in proj_slither_cat:
            p_ch = [sum(v) / len(v) for v in proj_slither_cat[cat].values()]
            cm, clo, chi = cluster_bootstrap_ci(p_ch)
            cat_specific = {"cluster_mean_pct": cm, "ci95_pct": [clo, chi]}

        per_category_summary[cat] = {
            "contracts": len(items),
            "independent_projects": len(by_p),
            "per_contract_raw_line_recall_pct": round(100 * sum(x[0] for x in items) / len(items), 2),
            "per_contract_sliced_line_recall_pct": round(100 * sum(x[1] for x in items) / len(items), 2),
            "per_project_sliced_line_recall_pct": {"mean": rs_mean, "ci95": [rs_lo, rs_hi]},
            "per_project_node_reduction_pct": round(100 * sum(p_nr) / len(p_nr), 2),
            "per_contract_slither_any_recall_pct": round(100 * sum(x[3] for x in items) / len(items), 2),
            "per_project_slither_any_recall_pct": {"mean": ah_mean, "ci95": [ah_lo, ah_hi]},
            "per_project_slither_category_matched_recall_pct": cat_specific,
        }

    # Overall SmartBugs cluster-weighted metrics
    all_proj_rs = [sum(v) / len(v) for v in proj_line_ret.values()]
    all_proj_nr = [sum(v) / len(v) for v in proj_node_red.values()]
    all_proj_ah = [sum(v) / len(v) for v in proj_slither_any.values()]

    # RQ2: SWC-registry pair structural sensitivity
    by_pair_id = defaultdict(dict)
    for c in manifest["contracts"]:
        if c["source_dataset"] == "swc-registry-pairs" and c["contract_id"] in extracted:
            by_pair_id[c["pair_id"]][c["label_scope"]] = (c, extracted[c["contract_id"]])

    rev_map = {r["pair_id"]: r for r in swc_review}
    rq2_pairs = []
    for pid, grp in sorted(by_pair_id.items()):
        if "target_swc_vulnerable" not in grp or "target_swc_patched_only" not in grp:
            continue
        vc, vex = grp["target_swc_vulnerable"]
        fc, fex = grp["target_swc_patched_only"]
        slice_changed = (
            vex["sliced_nodes"] != fex["sliced_nodes"]
            or vex["sliced_edges"] != fex["sliced_edges"]
            or vex["sliced_signature"] != fex["sliced_signature"]
        )
        slither_changed = vex["triggered_checks"] != fex["triggered_checks"]
        rq2_pairs.append({
            "pair_id": pid,
            "project_id": vc["project_id"],
            "target_swc": vc["positive_swcs"][0],
            "in_security_scope": rev_map[pid]["in_security_scope"],
            "vuln_raw_nodes": vex["raw_nodes"],
            "vuln_sliced_nodes": vex["sliced_nodes"],
            "fixed_raw_nodes": fex["raw_nodes"],
            "fixed_sliced_nodes": fex["sliced_nodes"],
            "sliced_tcpg_changed": slice_changed,
            "vuln_slither": vex["triggered_checks"],
            "fixed_slither": fex["triggered_checks"],
            "slither_changed": slither_changed,
        })

    sec_pairs = [p for p in rq2_pairs if p["in_security_scope"]]
    nonsec_pairs = [p for p in rq2_pairs if not p["in_security_scope"]]

    fallback_counts = defaultdict(int)
    for r in rq1_rows:
        fallback_counts[r["fallback_mode"]] += 1

    summary = {
        "version": "2.0.0",
        "environment": {
            "python": platform.python_version(),
            "slither": getattr(slither_pkg, "__version__", "0.11.6"),
            "solc_versions": ["0.4.24", "0.4.25", "0.5.17"],
            "seed": 42,
        },
        "extraction": {
            "compiled_contracts": len(manifest["contracts"]),
            "extracted_succeeded": len(extracted),
            "extracted_failed": len(failures),
            "failures": failures,
        },
        "rq1_smartbugs_slice_preservation": {
            "contracts_evaluated": len(sb_contracts),
            "independent_projects": len(proj_line_ret),
            "fallback_modes": dict(fallback_counts),
            "per_contract_raw_line_recall_pct": round(100 * sum(r["raw_ir_line_recall"] for r in rq1_rows) / len(rq1_rows), 2),
            "per_contract_sliced_line_recall_pct": round(100 * sum(r["sliced_line_recall"] for r in rq1_rows) / len(rq1_rows), 2),
            "per_project_sliced_line_recall_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_proj_rs))),
            "per_project_node_reduction_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_proj_nr))),
            "per_contract_node_reduction_pct": round(100 * (1 - sum(r["sliced_nodes"] for r in rq1_rows) / sum(r["raw_nodes"] for r in rq1_rows)), 2),
            "per_contract_edge_reduction_pct": round(100 * (1 - sum(r["sliced_edges"] for r in rq1_rows) / sum(r["raw_edges"] for r in rq1_rows)), 2),
            "per_category": per_category_summary,
        },
        "rq2_swc_pair_sensitivity": {
            "total_pairs": len(rq2_pairs),
            "security_scope_pairs": len(sec_pairs),
            "security_scope_slice_changed": sum(1 for p in sec_pairs if p["sliced_tcpg_changed"]),
            "security_scope_slither_changed": sum(1 for p in sec_pairs if p["slither_changed"]),
            "non_security_pairs": len(nonsec_pairs),
            "non_security_slice_changed": sum(1 for p in nonsec_pairs if p["sliced_tcpg_changed"]),
            "non_security_slither_changed": sum(1 for p in nonsec_pairs if p["slither_changed"]),
        },
        "rq3_slither_overall_recall": {
            "per_contract_any_recall_pct": round(100 * sum(1 for r in rq1_rows if r["slither_checks"]) / len(rq1_rows), 2),
            "per_project_any_recall_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_proj_ah))),
        },
        "wall_clock_seconds": round(time.time() - t0, 2),
    }

    (RESULTS_V2 / "v2_analysis_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (RESULTS_V2 / "rq1_smartbugs_raw.json").write_text(json.dumps(rq1_rows, indent=2), encoding="utf-8")
    (RESULTS_V2 / "rq2_swc_pairs_raw.json").write_text(json.dumps(rq2_pairs, indent=2), encoding="utf-8")

    print(json.dumps({
        "rq1": {k: v for k, v in summary["rq1_smartbugs_slice_preservation"].items() if k != "per_category"},
        "rq2": summary["rq2_swc_pair_sensitivity"],
        "rq3": summary["rq3_slither_overall_recall"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
