"""Stage 3: Extract Stage-1 upgraded 20-dim SlithIR CPGs + Slither baseline on DAppSCAN.

Runs inside .venv_eval (slither-analyzer 0.11.6 + solc-select 1.2.0).
Reads eval_pipeline_v2/stage2_dappscan/dappscan_manifest.json (262 binary-labeled
contracts: 142 security-SWC + 120 info-only audited) and saves:
  - dappscan_graphs.json (full_cpg + sliced_tcpg with 20-dim features)
  - dappscan_slither_raw.json (18 Slither security detector outputs)
  - dappscan_slithir_index.json (extraction stats & failures)
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
STAGE2_DIR = pathlib.Path(__file__).resolve().parent / "stage2_dappscan"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

os.environ["PATH"] = str(VENV_SCRIPTS) + os.pathsep + os.environ.get("PATH", "")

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
EDGE_TYPE_MAP = {"CFG": 0, "DFG": 1, "STORAGE_DEP": 2}

TARGET_ARGUMENTS = {
    "reentrancy-eth", "reentrancy-no-eth", "reentrancy-balance",
    "unchecked-lowlevel", "unchecked-send", "suicidal", "arbitrary-send-eth",
    "tx-origin", "controlled-delegatecall", "weak-prng", "timestamp",
    "divide-before-multiply", "incorrect-equality", "uninitialized-state",
    "uninitialized-storage", "locked-ether", "shadowing-state", "protected-vars",
}

SECURITY_DETECTORS = [
    cls
    for cls in (getattr(all_detectors, name) for name in dir(all_detectors))
    if isinstance(cls, type)
    and issubclass(cls, AbstractDetector)
    and cls is not AbstractDetector
    and getattr(cls, "ARGUMENT", "") in TARGET_ARGUMENTS
]


def resolve_state_var(var) -> Optional[StateVariable]:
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


def compact_graph(node_feats: List[List[float]], edges: List[Tuple[int, int, int]], keep_ids: Set[int]) -> dict:
    id_list = sorted(keep_ids)
    remap = {old: new for new, old in enumerate(id_list)}
    return {
        "x": [node_feats[i] for i in id_list],
        "edges": [[remap[u], remap[v], et] for u, v, et in edges if u in remap and v in remap],
    }


def encode_20d(
    op_name: str, is_src: bool, is_snk: bool, is_sw: bool,
    uses_tx_origin: bool, uses_msg_sender: bool, is_req_assert: bool,
    is_delegate: bool, is_selfdest: bool, is_unchecked: bool,
    is_pub_ext: bool, is_ctor: bool, uses_blk: bool,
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


def analyze_dappscan_contract(abs_path: str, proj_root: str, solc_ver: str) -> Tuple[dict, dict, List[str]]:
    os.environ["SOLC_VERSION"] = solc_ver
    cli_file = abs_path[4:] if abs_path.startswith("\\\\?\\") and len(abs_path) < 255 else abs_path
    cli_root = proj_root[4:] if proj_root.startswith("\\\\?\\") and len(proj_root) < 255 else proj_root

    kwargs = {}
    if os.path.isdir(cli_root):
        os.chdir(cli_root)
        kwargs["solc_args"] = f"--allow-paths .,{cli_root}"
        nm = os.path.join(cli_root, "node_modules")
        if os.path.isdir(nm):
            kwargs["solc_remaps"] = f"@openzeppelin/={os.path.join(nm, '@openzeppelin')}/"

    sl = Slither(cli_file, **kwargs)
    for det in SECURITY_DETECTORS:
        sl.register_detector(det)
    det_res = sl.run_detectors()
    triggered = sorted({
        item["check"] for grp in det_res for item in grp
        if isinstance(item, dict) and "check" in item
    })

    node_feats: List[List[float]] = []
    edges: List[Tuple[int, int, int]] = []
    fwd_adj: Dict[int, Set[int]] = defaultdict(set)
    bwd_adj: Dict[int, Set[int]] = defaultdict(set)
    sources: Set[int] = set()
    sinks: Set[int] = set()

    def add_edge(u: int, v: int, etype: str) -> None:
        edges.append((u, v, EDGE_TYPE_MAP[etype]))
        fwd_adj[u].add(v)
        bwd_adj[v].add(u)

    for contract in sl.contracts:
        state_writers: Dict[str, List[int]] = defaultdict(list)
        state_readers: Dict[str, List[int]] = defaultdict(list)

        for fn in contract.functions_and_modifiers_declared:
            fn_param_objs = set(fn.parameters)
            is_pub_ext = getattr(fn, "visibility", "") in ("public", "external")
            is_ctor = bool(getattr(fn, "is_constructor", False))
            last_def: Dict[str, int] = {}
            cfg_first: Dict[int, int] = {}
            cfg_last: Dict[int, int] = {}
            fn_guard_gids: List[int] = []
            fn_sink_gids: List[int] = []

            checked_temps: Set[str] = set()
            for cfg_node in fn.nodes:
                for ir in cfg_node.irs_ssa:
                    if isinstance(ir, Condition) or is_solidity_call_named(ir, ("require(", "assert(")):
                        for r in getattr(ir, "read", []):
                            checked_temps.add(str(r))
                    if type(ir).__name__ == "Assignment":
                        for r in getattr(ir, "read", []):
                            if str(r).startswith("TMP_"):
                                checked_temps.add(str(r))

            first_ir = True
            for cfg_node in fn.nodes:
                prev_gid = None
                for ir in cfg_node.irs_ssa:
                    gid = len(node_feats)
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
                    is_unchecked = isinstance(ir, (LowLevelCall, Send)) and (lval is None or str(lval) not in checked_temps)

                    is_src = (
                        any(rs in SOURCE_KEYWORDS for rs in read_strs)
                        or any(is_param_read(r, fn_param_objs) for r in reads)
                        or uses_blk
                        or (is_pub_ext and first_ir)
                    )
                    is_snk = is_call_sink or is_sw or is_selfdest
                    first_ir = False

                    if is_src:
                        sources.add(gid)
                    if is_snk:
                        sinks.add(gid)
                        fn_sink_gids.append(gid)
                    if is_req_assert or isinstance(ir, Condition):
                        fn_guard_gids.append(gid)

                    node_feats.append(encode_20d(
                        op_name, is_src, is_snk, is_sw, uses_tx_origin, uses_msg_sender,
                        is_req_assert, is_delegate, is_selfdest, is_unchecked,
                        is_pub_ext, is_ctor, uses_blk,
                    ))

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

            for g_id in fn_guard_gids:
                for s_id in fn_sink_gids:
                    if g_id < s_id:
                        add_edge(g_id, s_id, "CFG")

        for svar_name, writers in state_writers.items():
            for w in writers:
                for r in state_readers.get(svar_name, []):
                    if w != r:
                        add_edge(w, r, "STORAGE_DEP")

    if not sources and node_feats:
        sources.add(0)
    fwd_reach = bfs_reach(fwd_adj, sources)
    bwd_reach = bfs_reach(bwd_adj, sinks)
    sliced_ids = fwd_reach & bwd_reach
    if not sliced_ids and bwd_reach:
        sliced_ids = bwd_reach
    if not sliced_ids and node_feats:
        sliced_ids = set(range(len(node_feats)))

    full_graph = {"x": node_feats, "edges": [[u, v, et] for u, v, et in edges]}
    sliced_graph = compact_graph(node_feats, edges, sliced_ids)
    stats = {
        "raw_nodes": len(full_graph["x"]),
        "raw_edges": len(full_graph["edges"]),
        "sliced_nodes": len(sliced_graph["x"]),
        "sliced_edges": len(sliced_graph["edges"]),
    }
    return stats, {"full_cpg": full_graph, "sliced_tcpg": sliced_graph}, triggered


def main() -> int:
    t0 = time.time()
    manifest = json.loads((STAGE2_DIR / "dappscan_manifest.json").read_text(encoding="utf-8"))
    contracts = [c for c in manifest["contracts"] if c["has_security_swc"] or c["is_info_only_audited"]]

    graphs_by_id = {}
    slither_preds = {}
    index_records = []
    failures = []

    for c in contracts:
        cid = c["contract_id"]
        try:
            stats, graphs, checks = analyze_dappscan_contract(c["abs_path"], c["proj_root"], c["solc_version"])
            graphs_by_id[cid] = graphs
            slither_preds[cid] = {
                "project_id": c["project_id"],
                "y_true": 1 if c["has_security_swc"] else 0,
                "triggered_checks": checks,
                "pred_vulnerable": 1 if checks else 0,
            }
            index_records.append({"contract_id": cid, "project_id": c["project_id"], **stats})
        except Exception as exc:
            failures.append({"contract_id": cid, "rel_path": c["rel_path"], "error": str(exc)})

    (STAGE2_DIR / "dappscan_graphs.json").write_text(json.dumps(graphs_by_id), encoding="utf-8")
    (STAGE2_DIR / "dappscan_slither_raw.json").write_text(json.dumps(slither_preds, indent=2), encoding="utf-8")
    (STAGE2_DIR / "dappscan_slithir_index.json").write_text(json.dumps({
        "succeeded": len(index_records),
        "failed": len(failures),
        "wall_clock_seconds": round(time.time() - t0, 2),
        "failures": failures,
    }, indent=2), encoding="utf-8")

    print(f"DAppSCAN SlithIR extraction: {len(index_records)}/{len(contracts)} succeeded, {len(failures)} failed in {time.time()-t0:.1f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
