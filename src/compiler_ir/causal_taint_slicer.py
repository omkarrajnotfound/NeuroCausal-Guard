"""
Causal Taint Slicer & Graph Exporter
Extracts the Taint-Preserved Code Property Graph (T-CPG) by computing the intersection
of forward reachable sets from Sources and backward reachable sets from Sinks,
pruning non-causal dead code and exporting numerical tensors for GNN training.
"""

import networkx as nx
import numpy as np
import json
from typing import Set, Dict, List, Tuple, Any
from compiler_ir.ir_normalizer import IROpcode


class CausalTaintSlicer:
    """Computes causal slices along dependency edges and prunes adversarial noise."""

    OPCODE_VOCAB = [
        "ASSIGN", "SLOAD", "SSTORE", "BINARY_OP", "CALL", "REQUIRE", "JUMPI", "RETURN", "NOP"
    ]
    OPCODE_TO_IDX = {op: i for i, op in enumerate(OPCODE_VOCAB)}

    @staticmethod
    def slice_cpg(cpg: nx.MultiDiGraph) -> Tuple[nx.MultiDiGraph, Set[str]]:
        # Identify sources and sinks
        sources = {n for n, d in cpg.nodes(data=True) if d.get("is_source", False)}
        sinks = {n for n, d in cpg.nodes(data=True) if d.get("is_sink", False)}

        # If no explicit source marked, treat the entry point instruction as root source
        if not sources and cpg.number_of_nodes() > 0:
            sources.add(list(cpg.nodes())[0])

        # Backward reachability from sinks along dependency edges
        backward_reachable = set()
        for snk in sinks:
            backward_reachable.add(snk)
            backward_reachable.update(nx.ancestors(cpg, snk))

        # Forward reachability from sources
        forward_reachable = set()
        for src in sources:
            forward_reachable.add(src)
            forward_reachable.update(nx.descendants(cpg, src))

        # Causal Core: Nodes that causally affect or guard the sinks
        # Plus any direct sink nodes
        if sinks:
            # Nodes connected to sinks via dependency paths
            causal_nodes = backward_reachable.union(sinks)
            if sources:
                causal_nodes = causal_nodes.intersection(forward_reachable.union(sinks))
        else:
            causal_nodes = set(cpg.nodes())

        # If intersection pruned everything, fall back to backward reachable from sinks
        if not causal_nodes and sinks:
            causal_nodes = backward_reachable if backward_reachable else sinks

        # Extract induced subgraph: The T-CPG
        t_cpg = cpg.subgraph(causal_nodes).copy()
        pruned_nodes = set(cpg.nodes()) - set(causal_nodes)

        return t_cpg, pruned_nodes

    @staticmethod
    def export_gnn_tensors(t_cpg: nx.MultiDiGraph) -> Dict[str, Any]:
        """
        Converts the T-CPG into numerical arrays (node features, edge index, edge type)
        ready for PyTorch Geometric / Relational Graph Attention Network ingestion.
        """
        nodes = sorted(list(t_cpg.nodes()))
        node_to_idx = {n: i for i, n in enumerate(nodes)}
        num_nodes = len(nodes)

        # Node feature matrix: [num_nodes, feature_dim]
        # Features: One-hot opcode (9-dim) + is_source (1-dim) + is_sink (1-dim)
        feature_dim = len(CausalTaintSlicer.OPCODE_VOCAB) + 2
        x = np.zeros((num_nodes, feature_dim), dtype=np.float32)

        for i, n in enumerate(nodes):
            d = t_cpg.nodes[n]
            opcode_idx = CausalTaintSlicer.OPCODE_TO_IDX.get(d.get("opcode", "NOP"), 8)
            x[i, opcode_idx] = 1.0
            x[i, -2] = 1.0 if d.get("is_source", False) else 0.0
            x[i, -1] = 1.0 if d.get("is_sink", False) else 0.0

        # Edge index: [2, num_edges]
        edge_sources = []
        edge_targets = []
        edge_types = []
        relation_map = {"CDG": 0, "DFG": 1, "STORAGE_DEP": 2, "CFG": 3}

        for u, v, data in t_cpg.edges(data=True):
            if u in node_to_idx and v in node_to_idx:
                edge_sources.append(node_to_idx[u])
                edge_targets.append(node_to_idx[v])
                rel = data.get("relation", "DFG")
                edge_types.append(relation_map.get(rel, 1))

        edge_index = np.array([edge_sources, edge_targets], dtype=np.int64) if edge_sources else np.empty((2, 0), dtype=np.int64)
        edge_type = np.array(edge_types, dtype=np.int64) if edge_types else np.empty((0,), dtype=np.int64)

        return {
            "num_nodes": num_nodes,
            "x": x.tolist(),
            "edge_index": edge_index.tolist(),
            "edge_type": edge_type.tolist(),
            "node_labels": [t_cpg.nodes[n].get("raw_statement", "") for n in nodes]
        }
