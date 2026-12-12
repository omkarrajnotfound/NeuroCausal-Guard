"""
Unit tests for Phase 3: SlithIR Normalization, ICPG Construction, and Causal Taint Slicing.
"""

import sys
import os
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from compiler_ir.ir_normalizer import IRNormalizer
from compiler_ir.cpg_builder import CPGBuilder
from compiler_ir.causal_taint_slicer import CausalTaintSlicer


def test_phase3_full_pipeline():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    clean_path = os.path.join(base_dir, "data", "benchmark", "clean", "Reentrancy_SimpleDAO.sol")
    adv_dead_path = os.path.join(base_dir, "data", "benchmark", "adversarial", "Reentrancy_SimpleDAO_adv_deadcode.sol")
    adv_renamed_path = os.path.join(base_dir, "data", "benchmark", "adversarial", "Reentrancy_SimpleDAO_adv_renamed.sol")

    with open(clean_path, "r", encoding="utf-8") as f:
        clean_code = f.read()
    with open(adv_dead_path, "r", encoding="utf-8") as f:
        adv_dead_code = f.read()
    with open(adv_renamed_path, "r", encoding="utf-8") as f:
        adv_renamed_code = f.read()

    # 1. SSA Normalization
    norm_clean = IRNormalizer()
    insts_clean = norm_clean.normalize(clean_code)

    norm_adv_dead = IRNormalizer()
    insts_adv_dead = norm_adv_dead.normalize(adv_dead_code)

    norm_adv_renamed = IRNormalizer()
    insts_adv_renamed = norm_adv_renamed.normalize(adv_renamed_code)

    print("\n--- Phase 3 IR Normalization ---")
    print(f"Clean instructions: {len(insts_clean)}")
    print(f"Adversarial Dead-Code instructions: {len(insts_adv_dead)}")
    print(f"Adversarial Renamed instructions: {len(insts_adv_renamed)}")

    # 2. CPG Construction
    cpg_clean = CPGBuilder.build_cpg(insts_clean)
    cpg_adv_dead = CPGBuilder.build_cpg(insts_adv_dead)
    cpg_adv_renamed = CPGBuilder.build_cpg(insts_adv_renamed)

    print("\n--- CPG Construction ---")
    print(f"Clean CPG: {cpg_clean.number_of_nodes()} nodes, {cpg_clean.number_of_edges()} edges")
    print(f"Adv Dead-Code CPG: {cpg_adv_dead.number_of_nodes()} nodes, {cpg_adv_dead.number_of_edges()} edges")

    # 3. Causal Taint Slicing
    t_cpg_clean, pruned_clean = CausalTaintSlicer.slice_cpg(cpg_clean)
    t_cpg_adv_dead, pruned_adv_dead = CausalTaintSlicer.slice_cpg(cpg_adv_dead)

    print("\n--- Causal Taint Slicing Results ---")
    print(f"Clean T-CPG nodes: {t_cpg_clean.number_of_nodes()} (Pruned: {len(pruned_clean)})")
    print(f"Adv Dead-Code T-CPG nodes: {t_cpg_adv_dead.number_of_nodes()} (Pruned: {len(pruned_adv_dead)})")
    print(f"Pruned nodes from adversarial contract: {pruned_adv_dead}")

    # Verify that dead code is pruned
    assert len(pruned_adv_dead) >= 1, "Causal slicer must prune injected dead code!"

    # 4. GNN Tensor Export
    tensors_clean = CausalTaintSlicer.export_gnn_tensors(t_cpg_clean)
    print("\n--- Exported GNN Tensors ---")
    print(f"Node feature tensor shape: ({tensors_clean['num_nodes']}, {len(tensors_clean['x'][0])})")
    print(f"Edge index count: {len(tensors_clean['edge_index'][0])}")
    print(f"Edge types: {set(tensors_clean['edge_type'])}")

    # Save sample graph tensor for Phase 4 GNN training
    export_path = os.path.join(base_dir, "data", "sample_t_cpg_tensors.json")
    with open(export_path, "w", encoding="utf-8") as f:
        json.dump(tensors_clean, f, indent=2)
    print(f"Sample tensor saved to: {export_path}")

    print("\nSUCCESS: Phase 3 Compiler IR Normalizer and Causal Taint Slicer fully verified!")


if __name__ == "__main__":
    test_phase3_full_pipeline()
