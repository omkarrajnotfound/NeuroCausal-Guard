"""
NeuroCausal-Guard: Structural Causal Model (SCM) & Threat Model Formalization
Implements the formal mathematical foundations for smart contract causal graphs,
adversarial perturbations, and counterfactual interventions.
"""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Set, Optional, Tuple, Any
import copy


class NodeType(Enum):
    SOURCE = auto()        # Exogenous inputs: msg.sender, msg.value, calldata, oracle
    INTERMEDIATE = auto()  # Endogenous state variables, memory buffers, arithmetic
    SINK = auto()          # Security-critical operations: balance transfer, SSTORE, selfdestruct
    DUMMY_NOISE = auto()   # Adversarially injected dead-code, opaque predicates


class EdgeType(Enum):
    CONTROL_FLOW = "control_flow"        # CFG branch
    DATA_DEPENDENCY = "data_dependency"  # DFG / SSA assignment
    STORAGE_WRITE = "storage_write"      # SSTORE hazard
    CALL_DISPATCH = "call_dispatch"      # CALL / external invoke


@dataclass
class CausalNode:
    node_id: str
    label: str
    node_type: NodeType
    expression: str
    is_tainted: bool = False
    state_value: Optional[Any] = None

    def __hash__(self):
        return hash(self.node_id)


@dataclass
class CausalEdge:
    source_id: str
    target_id: str
    edge_type: EdgeType
    condition: Optional[str] = None


class StructuralCausalModel:
    """
    Formal EVM SCM: M = <U, V, F, P(U)>
    Encapsulates the causal directed acyclic graph (DAG) of a smart contract.
    """
    def __init__(self, contract_name: str):
        self.contract_name = contract_name
        self.nodes: Dict[str, CausalNode] = {}
        self.edges: List[CausalEdge] = []
        self.adjacency: Dict[str, List[str]] = {}
        self.reverse_adjacency: Dict[str, List[str]] = {}
        self.security_sources: Set[str] = set()
        self.security_sinks: Set[str] = set()

    def add_node(self, node: CausalNode) -> None:
        self.nodes[node.node_id] = node
        if node.node_id not in self.adjacency:
            self.adjacency[node.node_id] = []
        if node.node_id not in self.reverse_adjacency:
            self.reverse_adjacency[node.node_id] = []

        if node.node_type == NodeType.SOURCE:
            self.security_sources.add(node.node_id)
        elif node.node_type == NodeType.SINK:
            self.security_sinks.add(node.node_id)

    def add_edge(self, source_id: str, target_id: str, edge_type: EdgeType, condition: Optional[str] = None) -> None:
        assert source_id in self.nodes, f"Source node {source_id} not found."
        assert target_id in self.nodes, f"Target node {target_id} not found."
        edge = CausalEdge(source_id, target_id, edge_type, condition)
        self.edges.append(edge)
        self.adjacency[source_id].append(target_id)
        self.reverse_adjacency[target_id].append(source_id)

    def do_intervention(self, target_node_id: str, forced_node: CausalNode) -> "StructuralCausalModel":
        """
        Pearl's do(X = x) calculus:
        Intervenes on target_node_id, mutates its equation/properties,
        and cuts all incoming causal arrows (PA_X <- empty).
        """
        assert target_node_id in self.nodes, f"Cannot intervene on non-existent node {target_node_id}"
        
        # Create deepcopy submodel M_{X=x}
        submodel = copy.deepcopy(self)
        
        # Replace the node with the intervened state
        submodel.nodes[target_node_id] = forced_node
        
        # Cut incoming arrows into target_node_id
        incoming_sources = list(submodel.reverse_adjacency[target_node_id])
        for src in incoming_sources:
            submodel.adjacency[src] = [dst for dst in submodel.adjacency[src] if dst != target_node_id]
        submodel.reverse_adjacency[target_node_id] = []
        
        # Remove edge objects
        submodel.edges = [e for e in submodel.edges if e.target_id != target_node_id]
        
        return submodel

    def get_forward_reachable(self, start_nodes: Set[str]) -> Set[str]:
        """Breadth-first search for nodes causally influenced by start_nodes."""
        visited = set(start_nodes)
        queue = list(start_nodes)
        while queue:
            curr = queue.pop(0)
            for neighbor in self.adjacency.get(curr, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return visited

    def get_backward_reachable(self, sink_nodes: Set[str]) -> Set[str]:
        """Breadth-first search along reverse edges for causes that affect sink_nodes."""
        visited = set(sink_nodes)
        queue = list(sink_nodes)
        while queue:
            curr = queue.pop(0)
            for parent in self.reverse_adjacency.get(curr, []):
                if parent not in visited:
                    visited.add(parent)
                    queue.append(parent)
        return visited

    def get_causal_slice(self) -> Set[str]:
        """
        Theorem 1 & 2 Implementation:
        Computes the intersection of forward causal cone from Sources and backward cone from Sinks.
        Discards any disconnected dummy/adversarial nodes.
        """
        forward_from_sources = self.get_forward_reachable(self.security_sources)
        backward_from_sinks = self.get_backward_reachable(self.security_sinks)
        
        # The active causal slice is the intersection
        causal_core = forward_from_sources.intersection(backward_from_sinks)
        return causal_core


class CausalPruner:
    """
    Strips non-causal nodes and produces the invariant pruned graph representation.
    Guarantees representation invariance under syntactic & dead-code perturbations.
    """
    @staticmethod
    def prune(scm: StructuralCausalModel) -> StructuralCausalModel:
        causal_nodes = scm.get_causal_slice()
        pruned_scm = StructuralCausalModel(f"{scm.contract_name}_pruned")
        
        for node_id in causal_nodes:
            pruned_scm.add_node(copy.deepcopy(scm.nodes[node_id]))
            
        for edge in scm.edges:
            if edge.source_id in causal_nodes and edge.target_id in causal_nodes:
                pruned_scm.add_edge(edge.source_id, edge.target_id, edge.edge_type, edge.condition)
                
        return pruned_scm


class AdversarialPerturbationSimulator:
    """
    Simulates adversarial mutations (Class I syntactic & dead code attacks).
    """
    @staticmethod
    def inject_dead_code_noise(scm: StructuralCausalModel, dummy_prefix: str = "adv_dummy") -> StructuralCausalModel:
        """Injects disconnected dead code & opaque predicates into the SCM."""
        mutated = copy.deepcopy(scm)
        
        # Injected dummy nodes
        d1 = CausalNode(f"{dummy_prefix}_predicate", "opaque_pred = (x * x + 1) == 0", NodeType.DUMMY_NOISE, "x^2 + 1 == 0")
        d2 = CausalNode(f"{dummy_prefix}_branch", "dummy_state += 42", NodeType.DUMMY_NOISE, "dummy_state = dummy_state + 42")
        d3 = CausalNode(f"{dummy_prefix}_storage", "dummy_var_store", NodeType.DUMMY_NOISE, "SSTORE(dummy_slot, 42)")
        
        mutated.add_node(d1)
        mutated.add_node(d2)
        mutated.add_node(d3)
        
        # Internal edges between dummy nodes
        mutated.add_edge(d1.node_id, d2.node_id, EdgeType.CONTROL_FLOW, condition="opaque_pred == True")
        mutated.add_edge(d2.node_id, d3.node_id, EdgeType.DATA_DEPENDENCY)
        
        return mutated
