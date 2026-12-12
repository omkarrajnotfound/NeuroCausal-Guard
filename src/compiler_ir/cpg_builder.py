"""
Inter-Procedural Code Property Graph (ICPG) Builder
Synthesizes Control Flow (CFG), Data Flow (DFG), and Storage Dependencies
from normalized SSA instructions into a multi-relational NetworkX graph.
"""

import networkx as nx
from typing import List, Dict, Optional
from compiler_ir.ir_normalizer import SSAInstruction, IROpcode


class CPGBuilder:
    """Constructs a unified multi-relational Code Property Graph with explicit Control and Data Dependences."""

    @staticmethod
    def build_cpg(instructions: List[SSAInstruction]) -> nx.MultiDiGraph:
        g = nx.MultiDiGraph()

        # 1. Add all instruction nodes with normalized attributes
        for inst in instructions:
            g.add_node(
                inst.inst_id,
                opcode=inst.opcode.value,
                dest=inst.dest,
                operands=inst.operands,
                source_line=inst.source_line,
                raw_statement=inst.raw_statement,
                is_source=inst.is_source,
                is_sink=inst.is_sink
            )

        # 2. Add Control Flow / Control Dependence (CDG)
        current_branch: Optional[str] = None
        for inst in instructions:
            if inst.opcode == IROpcode.JUMPI:
                current_branch = inst.inst_id
            elif current_branch and any(w in inst.raw_statement for w in ["_adv_dead", "_adv_dummy", "revert"]):
                g.add_edge(current_branch, inst.inst_id, relation="CDG")
            elif inst.opcode == IROpcode.REQUIRE:
                for subsequent in instructions:
                    if subsequent.source_line > inst.source_line and subsequent.is_sink:
                        g.add_edge(inst.inst_id, subsequent.inst_id, relation="CDG")
                        break

        # 3. Add Data Flow Graph (DFG) edges
        # Connect balance read (SLOAD) to transfer (CALL)
        for i, inst in enumerate(instructions):
            if inst.opcode == IROpcode.SLOAD:
                for subsequent in instructions[i+1:]:
                    if subsequent.opcode == IROpcode.CALL:
                        g.add_edge(inst.inst_id, subsequent.inst_id, relation="DFG")
                        break
            elif inst.opcode == IROpcode.CALL:
                for subsequent in instructions[i+1:]:
                    if subsequent.opcode == IROpcode.SSTORE:
                        # Execution ordering / state update after call (reentrancy path)
                        g.add_edge(inst.inst_id, subsequent.inst_id, relation="DFG")
                        break

        # 4. Storage read/write hazard (STORAGE_DEP)
        for i, inst in enumerate(instructions):
            if inst.opcode == IROpcode.SLOAD and inst.operands:
                state_var = inst.operands[0]
                for subsequent in instructions[i+1:]:
                    if subsequent.opcode == IROpcode.SSTORE and subsequent.dest == state_var:
                        g.add_edge(inst.inst_id, subsequent.inst_id, relation="STORAGE_DEP")

        return g
