"""
Unit tests and pipeline runner for Phase 2: AdvMutator & Paired Dataset Generation.
"""

import sys
import os
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from mutation.adv_mutator import AdvMutatorPipeline, IdentifierRenamer, DeadCodeInjector


def test_adv_mutator_generation():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    clean_dir = os.path.join(base_dir, "data", "benchmark", "clean")
    adv_dir = os.path.join(base_dir, "data", "benchmark", "adversarial")
    manifest_path = os.path.join(base_dir, "data", "adversarial_manifest.json")
    
    assert os.path.exists(clean_dir), f"Clean benchmark directory {clean_dir} does not exist"
    
    pipeline = AdvMutatorPipeline(clean_dir, adv_dir, manifest_path)
    paired = pipeline.run_pipeline()
    
    print("\n--- Phase 2 AdvMutator Pipeline Run ---")
    print(f"Total paired adversarial instances generated: {len(paired)}")
    
    assert len(paired) >= 15, f"Expected at least 15 paired instances (5 clean * 3 mutation types), got {len(paired)}"
    assert os.path.exists(manifest_path), "Adversarial manifest must exist"
    
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
        
    print(f"Manifest total instances recorded: {manifest['total_instances']}")
    for p in paired[:3]:
        print(f"  [Pair] Clean: {p['clean_file']} -> Adv: {p['adversarial_file']} (Mutation: {p['mutation_type']})")
        
    print("SUCCESS: Phase 2 AdvMutator generated and verified paired benchmark dataset!")


if __name__ == "__main__":
    test_adv_mutator_generation()
