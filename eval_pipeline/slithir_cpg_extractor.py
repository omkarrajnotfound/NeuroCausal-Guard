"""Phase 3: Real SlithIR SSA CPG extraction + Slither static detector baseline.

Runs inside .venv_eval (slither-analyzer 0.11.6 + solc-select 1.2.0).
Extracts:
  1. Real compiler-backed SlithIR SSA CPGs (CFG, SSA DFG, STORAGE_DEP) and
     source-to-sink causal slices (T-CPG) into artifacts/extracted_graphs.json.
  2. Real Slither static-analysis detector outputs into
     artifacts/slither_baseline_raw.json.
  3. Extraction summary/failures into artifacts/slithir_cpg_index.json.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
from collections import defaultdict, deque
from typing import Dict, List, Set, Tuple

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = pathlib.Path(__file__).resolve().parent / "artifacts"
VENV_SCRIPTS = REPO_ROOT / ".venv_eval" / "Scripts"

os.environ["PATH"] = str(VENV_SCRIPTS) + os.pathsep + os.environ.get("PATH", "")

from slither.slither import Slither  # noqa: E402
from slither.detectors import all_detectors  # noqa: E402
from slither.detectors.abstract_detector import AbstractDetector  # noqa: E402
from slither.slithir.operations import (  # noqa: E402
    Assignment,
    Binary,
    Condition,
    HighLevelCall,
    InternalCall,
    LowLevelCall,
    Return,
    Send,
    SolidityCall,
    Transfer,
)
from slither.core.variables.state_variable import StateVariable  # noqa: E402

SOURCE_KEYWORDS = {"msg.sender", "msg.value", "msg.data", "tx.origin", "block.timestamp", "now"}

EDGE_TYPE_MAP = {"CFG": 0, "DFG": 1, "STORAGE_DEP": 2}

# 8 opcode buckets + is_source + is_sink + is_state_write = 11 dims
def encode_node_features(op_name: str, is_src: bool, is_snk: bool, is_state_write: bool) -> List[float]:
    vec = [0.0] * 11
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
    vec[10] = 1.0 if is_state_write else 0.0
    return vec


def is_sink_ir(ir) -> bool:
    if isinstance(ir, (LowLevelCall, HighLevelCall, Send, Transfer)):
        return True
    lval = getattr(ir, "lvalue", None)
    if isinstance(lval, StateVariable):
        return True
    return False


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


def compact_graph(node_feats: List[List[float]], edges: List[Tuple[int, int, int]], keep_ids: Set[int]) -> dict:
    id_list = sorted(keep_ids)
    remap = {old: new for new, old in enumerate(id_list)}
    sub_feats = [node_feats[i] for i in id_list]
    sub_edges = [[remap[u], remap[v], et] for u, v, et in edges if u in remap and v in remap]
    return {"x": sub_feats, "edges": sub_edges}


# Security detectors from Slither relevant to SmartBugs / SWC categories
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


def analyze_contract(sol_path: pathlib.Path, solc_ver: str) -> Tuple[dict, dict, List[str]]:
    os.environ["SOLC_VERSION"] = solc_ver
    slither = Slither(str(sol_path))

    # 1. Run Slither static detectors
    for det in SECURITY_DETECTORS:
        slither.register_detector(det)
    det_results = slither.run_detectors()
    triggered_checks = sorted({
        item["check"]
        for group in det_results
        for item in group
        if isinstance(item, dict) and "check" in item
    })

    # 2. Build real SlithIR SSA CPG
    node_feats: List[List[float]] = []
    edges: List[Tuple[int, int, int]] = []
    fwd_adj: Dict[int, Set[int]] = defaultdict(set)
    bwd_adj: Dict[int, Set[int]] = defaultdict(set)
    sources: Set[int] = set()
    sinks: Set[int] = set()

    def add_edge(u: int, v: int, etype_name: str) -> None:
        et = EDGE_TYPE_MAP[etype_name]
        edges.append((u, v, et))
        fwd_adj[u].add(v)
        bwd_adj[v].add(u)

    for contract in slither.contracts:
        state_writers: Dict[str, List[int]] = defaultdict(list)
        state_readers: Dict[str, List[int]] = defaultdict(list)

        for fn in contract.functions_and_modifiers_declared:
            fn_params = {p.name for p in fn.parameters if p.name}
            last_def: Dict[str, int] = {}
            cfg_first: Dict[int, int] = {}
            cfg_last: Dict[int, int] = {}

            for cfg_node in fn.nodes:
                prev_gid = None
                for ir in cfg_node.irs_ssa:
                    gid = len(node_feats)
                    op_name = type(ir).__name__
                    src_flag = is_source_ir(ir, fn_params)
                    snk_flag = is_sink_ir(ir)
                    lval = getattr(ir, "lvalue", None)
                    sw_flag = isinstance(lval, StateVariable)

                    if src_flag:
                        sources.add(gid)
                    if snk_flag:
                        sinks.add(gid)

                    node_feats.append(encode_node_features(op_name, src_flag, snk_flag, sw_flag))

                    if cfg_node.node_id not in cfg_first:
                        cfg_first[cfg_node.node_id] = gid
                    cfg_last[cfg_node.node_id] = gid

                    if prev_gid is not None:
                        add_edge(prev_gid, gid, "CFG")
                    prev_gid = gid

                    for r in getattr(ir, "read", []):
                        r_name = str(r)
                        if r_name in last_def:
                            add_edge(last_def[r_name], gid, "DFG")
                        if isinstance(r, StateVariable):
                            state_readers[r.name].append(gid)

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
        "num_sources": len(sources),
        "num_sinks": len(sinks),
    }
    graphs = {"full_cpg": full_graph, "sliced_tcpg": sliced_graph}
    return stats, graphs, triggered_checks


def main() -> int:
    manifest_path = ARTIFACTS_DIR / "manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: Missing {manifest_path}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    index_records = []
    failures = []
    graphs_by_id = {}
    slither_preds = {}

    for rec in manifest["contracts"]:
        sol_path = pathlib.Path(rec["abs_path"])
        cid = rec["contract_id"]
        try:
            stats, graphs, checks = analyze_contract(sol_path, rec["solc_version"])
            index_records.append({
                "contract_id": cid,
                "project_id": rec["project_id"],
                "rel_path": rec["rel_path"],
                "solc_version": rec["solc_version"],
                **stats,
            })
            graphs_by_id[cid] = graphs
            slither_preds[cid] = {
                "project_id": rec["project_id"],
                "is_vulnerable_gt": rec["is_vulnerable"],
                "triggered_checks": checks,
                "pred_vulnerable": 1 if len(checks) > 0 else 0,
            }
        except Exception as exc:
            failures.append({
                "contract_id": cid,
                "rel_path": rec["rel_path"],
                "project_id": rec["project_id"],
                "error": str(exc),
            })

    (ARTIFACTS_DIR / "slithir_cpg_index.json").write_text(
        json.dumps({
            "slither_extractor": "real_slithir_ssa",
            "extracted_count": len(index_records),
            "failed_count": len(failures),
            "contracts": index_records,
            "failures": failures,
        }, indent=2),
        encoding="utf-8",
    )
    (ARTIFACTS_DIR / "extracted_graphs.json").write_text(
        json.dumps(graphs_by_id),
        encoding="utf-8",
    )
    (ARTIFACTS_DIR / "slither_baseline_raw.json").write_text(
        json.dumps(slither_preds, indent=2),
        encoding="utf-8",
    )
    print(f"SlithIR + Slither baseline complete: {len(index_records)} succeeded, {len(failures)} failed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
