"""Stage 1 Upgrade: SSA-aware SlithIR CPG, expanded sinks/guards, and 20-dim node features.

Fixes the root causes diagnosed in eval_pipeline_v2/results/:
  1. Tracks SSA function parameters via non_ssa_version + public/external entry nodes.
  2. Resolves StateIRVariable and ReferenceVariableSSA.points_to_origin for state
     writes/reads and cross-function STORAGE_DEP edges (using non-SSA names).
  3. Adds selfdestruct/suicide SolidityCalls as sinks and flags unchecked calls.
  4. Expands node features from 8 coarse opcode buckets to 20 security-aware dims
     (tx.origin, msg.sender, require/assert, delegatecall, selfdestruct,
     unchecked_call, visibility, is_constructor, block_env).
  5. Evaluates Stage 1 Exit Gates (RQ1 line recall & RQ2 SWC-pair separation)
     without overwriting prior results, saving to eval_pipeline_v2/results_stage1/.
"""

from __future__ import annotations

import json
import os
import pathlib
import platform
import random
import time
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_V2 = pathlib.Path(__file__).resolve().parent / "artifacts"
RESULTS_S1 = pathlib.Path(__file__).resolve().parent / "results_stage1"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

os.environ["PATH"] = str(VENV_SCRIPTS) + os.pathsep + os.environ.get("PATH", "")

import slither as slither_pkg  # noqa: E402
from slither.slither import Slither  # noqa: E402
from slither.detectors import all_detectors  # noqa: E402
from slither.detectors.abstract_detector import AbstractDetector  # noqa: E402
from slither.slithir.operations import (  # noqa: E402
    Condition,
    HighLevelCall,
    LowLevelCall,
    Send,
    SolidityCall,
    Transfer,
)
from slither.core.variables.state_variable import StateVariable  # noqa: E402

SOURCE_KEYWORDS = {
    "msg.sender", "msg.value", "msg.data", "tx.origin",
    "block.timestamp", "now", "block.number", "block.blockhash",
}
BLOCK_ENV_KEYWORDS = {"block.timestamp", "now", "block.number", "block.blockhash", "blockhash"}


def resolve_state_var(var) -> Optional[StateVariable]:
    """Unwrap SSA StateIRVariable or ReferenceVariableSSA to underlying StateVariable."""
    seen = set()
    curr = var
    while curr is not None and id(curr) not in seen:
        seen.add(id(curr))
        if isinstance(curr, StateVariable):
            return getattr(curr, "non_ssa_version", curr)
        origin = getattr(curr, "points_to_origin", None)
        if origin is not None:
            curr = origin
            continue
        pts = getattr(curr, "points_to", None)
        if pts is not None:
            curr = pts
            continue
        non_ssa = getattr(curr, "non_ssa_version", None)
        if non_ssa is not None and non_ssa is not curr:
            curr = non_ssa
            continue
        break
    return None


def is_param_read(r, fn_param_objs: Set[object]) -> bool:
    if r in fn_param_objs:
        return True
    non_ssa = getattr(r, "non_ssa_version", None)
    if non_ssa is not None and non_ssa in fn_param_objs:
        return True
    origin = getattr(r, "points_to_origin", None)
    if origin is not None:
        return is_param_read(origin, fn_param_objs)
    return False


def is_solidity_call_named(ir, prefixes: Tuple[str, ...]) -> bool:
    if not isinstance(ir, SolidityCall):
        return False
    fn = getattr(ir, "function", None)
    name = (getattr(fn, "name", "") or "").lower()
    return any(name.startswith(p) for p in prefixes)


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


def encode_20d(
    op_name: str,
    is_src: bool,
    is_snk: bool,
    is_sw: bool,
    uses_tx_origin: bool,
    uses_msg_sender: bool,
    is_req_assert: bool,
    is_delegate: bool,
    is_selfdest: bool,
    is_unchecked: bool,
    is_pub_ext: bool,
    is_ctor: bool,
    uses_blk: bool,
) -> List[float]:
    vec = [0.0] * 20
    bucket = 7
    if "LowLevelCall" in op_name or "Send" in op_name or "Transfer" in op_name:
        bucket = 0
    elif "HighLevelCall" in op_name or "SolidityCall" in op_name:
        bucket = 1
    elif "InternalCall" in op_name:
        bucket = 2
    elif "Assignment" in op_name:
        bucket = 3
    elif "Binary" in op_name or "Unary" in op_name:
        bucket = 4
    elif "Condition" in op_name:
        bucket = 5
    elif "Return" in op_name:
        bucket = 6
    vec[bucket] = 1.0
    vec[8] = 1.0 if is_src else 0.0
    vec[9] = 1.0 if is_snk else 0.0
    vec[10] = 1.0 if is_sw else 0.0
    vec[11] = 1.0 if uses_tx_origin else 0.0
    vec[12] = 1.0 if uses_msg_sender else 0.0
    vec[13] = 1.0 if is_req_assert else 0.0
    vec[14] = 1.0 if is_delegate else 0.0
    vec[15] = 1.0 if is_selfdest else 0.0
    vec[16] = 1.0 if is_unchecked else 0.0
    vec[17] = 1.0 if is_pub_ext else 0.0
    vec[18] = 1.0 if is_ctor else 0.0
    vec[19] = 1.0 if uses_blk else 0.0
    return vec


def extract_stage1(sol_path: pathlib.Path, solc_ver: str) -> dict:
    os.environ["SOLC_VERSION"] = solc_ver
    sl = Slither(str(sol_path))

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
            fn_param_objs = set(fn.parameters)
            is_pub_ext = getattr(fn, "visibility", "") in ("public", "external")
            is_ctor = bool(getattr(fn, "is_constructor", False))
            fn_header_lines = set(getattr(fn.source_mapping, "lines", []) or [])
            # First line of function signature
            sig_line = {min(fn_header_lines)} if fn_header_lines else set()

            last_def: Dict[str, int] = {}
            cfg_first: Dict[int, int] = {}
            cfg_last: Dict[int, int] = {}
            fn_ir_gids: List[int] = []
            fn_guard_gids: List[int] = []
            fn_sink_gids: List[int] = []

            # Pre-collect temporary lvalues checked by Condition or require/assert
            checked_temps: Set[str] = set()
            for cfg_node in fn.nodes:
                for ir in cfg_node.irs_ssa:
                    if isinstance(ir, Condition) or is_solidity_call_named(ir, ("require(", "assert(")):
                        for r in getattr(ir, "read", []):
                            checked_temps.add(str(r))
                    # Also handle bool res = x.call(); require(res);
                    if type(ir).__name__ == "Assignment":
                        for r in getattr(ir, "read", []):
                            if str(r).startswith("TMP_"):
                                checked_temps.add(str(r))

            first_ir_in_fn = True
            for cfg_node in fn.nodes:
                src_lines = set(getattr(cfg_node.source_mapping, "lines", []) or [])
                prev_gid = None
                for ir in cfg_node.irs_ssa:
                    gid = len(nodes)
                    fn_ir_gids.append(gid)
                    op_name = type(ir).__name__
                    reads = getattr(ir, "read", [])
                    read_strs = {str(r) for r in reads}

                    uses_tx_origin = "tx.origin" in read_strs
                    uses_msg_sender = "msg.sender" in read_strs
                    uses_blk = any(k in rs for rs in read_strs for k in BLOCK_ENV_KEYWORDS) or is_solidity_call_named(ir, ("blockhash(",))
                    is_req_assert = is_solidity_call_named(ir, ("require(", "assert(", "revert("))
                    is_selfdest = is_solidity_call_named(ir, ("selfdestruct(", "suicide("))
                    is_delegate = isinstance(ir, LowLevelCall) and getattr(ir, "function_name", "") == "delegatecall"

                    lval = getattr(ir, "lvalue", None)
                    sw_var = resolve_state_var(lval)
                    is_sw = sw_var is not None

                    is_call_sink = isinstance(ir, (LowLevelCall, HighLevelCall, Send, Transfer))
                    is_unchecked = False
                    if isinstance(ir, (LowLevelCall, Send)):
                        if lval is None or str(lval) not in checked_temps:
                            is_unchecked = True

                    is_src = (
                        any(rs in SOURCE_KEYWORDS for rs in read_strs)
                        or any(is_param_read(r, fn_param_objs) for r in reads)
                        or uses_blk
                        or (is_pub_ext and first_ir_in_fn)
                    )
                    is_snk = is_call_sink or is_sw or is_selfdest

                    if is_src:
                        sources.add(gid)
                    if is_snk:
                        sinks.add(gid)
                        fn_sink_gids.append(gid)
                    if is_req_assert or isinstance(ir, Condition):
                        fn_guard_gids.append(gid)

                    node_lines = set(src_lines)
                    header_lines = set(src_lines) | (sig_line if first_ir_in_fn else set())
                    first_ir_in_fn = False

                    vec = encode_20d(
                        op_name=op_name,
                        is_src=is_src,
                        is_snk=is_snk,
                        is_sw=is_sw,
                        uses_tx_origin=uses_tx_origin,
                        uses_msg_sender=uses_msg_sender,
                        is_req_assert=is_req_assert,
                        is_delegate=is_delegate,
                        is_selfdest=is_selfdest,
                        is_unchecked=is_unchecked,
                        is_pub_ext=is_pub_ext,
                        is_ctor=is_ctor,
                        uses_blk=uses_blk,
                    )
                    nodes.append({
                        "op": op_name,
                        "vec": vec,
                        "lines": sorted(node_lines),
                        "lines_with_header": sorted(header_lines),
                    })

                    if cfg_node.node_id not in cfg_first:
                        cfg_first[cfg_node.node_id] = gid
                    cfg_last[cfg_node.node_id] = gid

                    if prev_gid is not None:
                        add_edge(prev_gid, gid, "CFG")
                    prev_gid = gid

                    for r in reads:
                        rn = str(r)
                        if rn in last_def:
                            add_edge(last_def[rn], gid, "DFG")
                        sr = resolve_state_var(r)
                        if sr is not None:
                            state_readers[sr.name].append(gid)

                    if lval is not None:
                        last_def[str(lval)] = gid
                    if sw_var is not None:
                        state_writers[sw_var.name].append(gid)

            for cfg_node in fn.nodes:
                if cfg_node.node_id not in cfg_last:
                    continue
                u = cfg_last[cfg_node.node_id]
                for son in cfg_node.sons:
                    if son.node_id in cfg_first:
                        add_edge(u, cfg_first[son.node_id], "CFG")

            # Link function guards directly to sinks within the function (GUARD_DEP as CFG/control link)
            for g_id in fn_guard_gids:
                for s_id in fn_sink_gids:
                    if g_id < s_id:
                        add_edge(g_id, s_id, "CFG")

        # Cross-function storage dependency edges using non-SSA state variable name
        for svar_name, writers in state_writers.items():
            for w in writers:
                for r in state_readers.get(svar_name, []):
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
    raw_lines_hdr: Set[int] = set()
    for nd in nodes:
        raw_lines.update(nd["lines"])
        raw_lines_hdr.update(nd["lines_with_header"])

    sliced_lines: Set[int] = set()
    sliced_lines_hdr: Set[int] = set()
    sliced_sig = []
    for i in sorted(sliced_ids):
        sliced_lines.update(nodes[i]["lines"])
        sliced_lines_hdr.update(nodes[i]["lines_with_header"])
        sliced_sig.append(tuple(nodes[i]["vec"]))

    sliced_edges = [(u, v, et) for u, v, et in edges if u in sliced_ids and v in sliced_ids]

    return {
        "raw_nodes": len(nodes),
        "raw_edges": len(edges),
        "sliced_nodes": len(sliced_ids),
        "sliced_edges": len(sliced_edges),
        "fallback_mode": fallback_mode,
        "raw_lines": sorted(raw_lines),
        "sliced_lines": sorted(sliced_lines),
        "raw_lines_hdr": sorted(raw_lines_hdr),
        "sliced_lines_hdr": sorted(sliced_lines_hdr),
        "sliced_signature": sliced_sig,
    }


def cluster_bootstrap_ci(cluster_vals: List[float], n_boot: int = 1000, seed: int = 42) -> Tuple[float, float, float]:
    rng = random.Random(seed)
    k = len(cluster_vals)
    if k == 0:
        return 0.0, 0.0, 0.0
    mean_val = sum(cluster_vals) / k
    boots = [sum(cluster_vals[rng.randrange(k)] for _ in range(k)) / k for _ in range(n_boot)]
    boots.sort()
    return round(mean_val * 100, 2), round(boots[int(0.025 * n_boot)] * 100, 2), round(boots[int(0.975 * n_boot)] * 100, 2)


def main() -> int:
    RESULTS_S1.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    manifest = json.loads((ARTIFACTS_V2 / "manifest_v2.json").read_text(encoding="utf-8"))
    swc_review = json.loads((ARTIFACTS_V2 / "swc_pair_review_v2.json").read_text(encoding="utf-8"))

    extracted = {}
    failures = []
    for c in manifest["contracts"]:
        cid = c["contract_id"]
        try:
            extracted[cid] = extract_stage1(pathlib.Path(c["abs_path"]), c["solc_version"])
        except Exception as exc:
            failures.append({"contract_id": cid, "rel_path": c["rel_path"], "error": str(exc)})

    sb_contracts = [c for c in manifest["contracts"] if c["source_dataset"] == "smartbugs-curated" and c["contract_id"] in extracted]

    cat_stats = defaultdict(list)
    proj_line_ret = defaultdict(list)
    proj_line_ret_hdr = defaultdict(list)
    proj_node_red = defaultdict(list)
    rq1_rows = []

    for c in sb_contracts:
        cid = c["contract_id"]
        ex = extracted[cid]
        v_lines = set(c["vulnerable_lines"])
        ret_raw = len(v_lines & set(ex["raw_lines"])) / len(v_lines) if v_lines else 0.0
        ret_sl = len(v_lines & set(ex["sliced_lines"])) / len(v_lines) if v_lines else 0.0
        ret_sl_hdr = len(v_lines & set(ex["sliced_lines_hdr"])) / len(v_lines) if v_lines else 0.0
        node_red = 1.0 - (ex["sliced_nodes"] / ex["raw_nodes"]) if ex["raw_nodes"] > 0 else 0.0

        rq1_rows.append({
            "rel_path": c["rel_path"],
            "project_id": c["project_id"],
            "primary_category": c["primary_category"],
            "raw_ir_line_recall": round(ret_raw, 4),
            "sliced_line_recall": round(ret_sl, 4),
            "sliced_line_recall_with_header": round(ret_sl_hdr, 4),
            "raw_nodes": ex["raw_nodes"],
            "sliced_nodes": ex["sliced_nodes"],
            "fallback_mode": ex["fallback_mode"],
        })
        proj_line_ret[c["project_id"]].append(ret_sl)
        proj_line_ret_hdr[c["project_id"]].append(ret_sl_hdr)
        proj_node_red[c["project_id"]].append(node_red)
        for cat in c["positive_categories"]:
            cat_stats[cat].append((ret_raw, ret_sl, ret_sl_hdr, node_red, c["project_id"]))

    per_cat = {}
    for cat, items in sorted(cat_stats.items()):
        by_p = defaultdict(list)
        for rr, rs, rsh, nr, pid in items:
            by_p[pid].append((rs, rsh, nr))
        p_rs = [sum(x[0] for x in v) / len(v) for v in by_p.values()]
        p_rsh = [sum(x[1] for x in v) / len(v) for v in by_p.values()]
        p_nr = [sum(x[2] for x in v) / len(v) for v in by_p.values()]
        m_rs, lo_rs, hi_rs = cluster_bootstrap_ci(p_rs)
        m_rsh, lo_rsh, hi_rsh = cluster_bootstrap_ci(p_rsh)
        per_cat[cat] = {
            "contracts": len(items),
            "independent_projects": len(by_p),
            "per_contract_raw_line_recall_pct": round(100 * sum(x[0] for x in items) / len(items), 2),
            "per_contract_sliced_line_recall_pct": round(100 * sum(x[1] for x in items) / len(items), 2),
            "per_contract_sliced_line_recall_with_header_pct": round(100 * sum(x[2] for x in items) / len(items), 2),
            "per_project_sliced_line_recall_pct": {"mean": m_rs, "ci95": [lo_rs, hi_rs]},
            "per_project_sliced_line_recall_with_header_pct": {"mean": m_rsh, "ci95": [lo_rsh, hi_rsh]},
            "per_project_node_reduction_pct": round(100 * sum(p_nr) / len(p_nr), 2),
        }

    # RQ2: SWC pairs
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
        changed = (
            vex["sliced_nodes"] != fex["sliced_nodes"]
            or vex["sliced_edges"] != fex["sliced_edges"]
            or vex["sliced_signature"] != fex["sliced_signature"]
        )
        rq2_pairs.append({
            "pair_id": pid,
            "target_swc": vc["positive_swcs"][0],
            "in_security_scope": rev_map[pid]["in_security_scope"],
            "vuln_sliced_nodes": vex["sliced_nodes"],
            "fixed_sliced_nodes": fex["sliced_nodes"],
            "sliced_tcpg_changed": changed,
        })

    sec_pairs = [p for p in rq2_pairs if p["in_security_scope"]]
    nonsec_pairs = [p for p in rq2_pairs if not p["in_security_scope"]]

    all_p_rs = [sum(v) / len(v) for v in proj_line_ret.values()]
    all_p_rsh = [sum(v) / len(v) for v in proj_line_ret_hdr.values()]
    all_p_nr = [sum(v) / len(v) for v in proj_node_red.values()]

    summary = {
        "stage": "stage1_upgraded_slithir_slicer_20d",
        "environment": {"python": platform.python_version(), "slither": getattr(slither_pkg, "__version__", "0.11.6")},
        "extraction": {"compiled": len(manifest["contracts"]), "succeeded": len(extracted), "failed": len(failures)},
        "rq1_smartbugs_slice_preservation": {
            "contracts": len(sb_contracts),
            "independent_projects": len(proj_line_ret),
            "per_contract_raw_line_recall_pct": round(100 * sum(r["raw_ir_line_recall"] for r in rq1_rows) / len(rq1_rows), 2),
            "per_contract_sliced_line_recall_pct": round(100 * sum(r["sliced_line_recall"] for r in rq1_rows) / len(rq1_rows), 2),
            "per_contract_sliced_line_recall_with_header_pct": round(100 * sum(r["sliced_line_recall_with_header"] for r in rq1_rows) / len(rq1_rows), 2),
            "per_project_sliced_line_recall_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_p_rs))),
            "per_project_sliced_line_recall_with_header_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_p_rsh))),
            "per_project_node_reduction_pct": dict(zip(["mean", "ci95_lo", "ci95_hi"], cluster_bootstrap_ci(all_p_nr))),
            "per_contract_node_reduction_pct": round(100 * (1 - sum(r["sliced_nodes"] for r in rq1_rows) / sum(r["raw_nodes"] for r in rq1_rows)), 2),
            "per_category": per_cat,
        },
        "rq2_swc_pair_sensitivity": {
            "total_pairs": len(rq2_pairs),
            "security_scope_pairs": len(sec_pairs),
            "security_scope_slice_changed": sum(1 for p in sec_pairs if p["sliced_tcpg_changed"]),
            "security_scope_collapsed": [p["pair_id"] for p in sec_pairs if not p["sliced_tcpg_changed"]],
            "non_security_pairs": len(nonsec_pairs),
            "non_security_slice_changed": sum(1 for p in nonsec_pairs if p["sliced_tcpg_changed"]),
        },
        "wall_clock_seconds": round(time.time() - t0, 2),
    }

    (RESULTS_S1 / "stage1_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (RESULTS_S1 / "stage1_rq1_raw.json").write_text(json.dumps(rq1_rows, indent=2), encoding="utf-8")
    (RESULTS_S1 / "stage1_rq2_raw.json").write_text(json.dumps(rq2_pairs, indent=2), encoding="utf-8")

    print(json.dumps({
        "rq1_overall": {k: v for k, v in summary["rq1_smartbugs_slice_preservation"].items() if k != "per_category"},
        "access_control": per_cat.get("access_control"),
        "unchecked_low_level_calls": per_cat.get("unchecked_low_level_calls"),
        "rq2": summary["rq2_swc_pair_sensitivity"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
