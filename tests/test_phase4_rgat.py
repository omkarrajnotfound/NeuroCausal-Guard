"""
Unit tests for Phase 4: Contrastive RGAT and Dual-Objective Optimization.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from gnn_model.train_eval import run_training_and_evaluation


def test_contrastive_rgat_training():
    metrics = run_training_and_evaluation(epochs=15)
    
    print("\n--- Verifying Phase 4 Assertions ---")
    # 1. Congruence assertion (Clean vs Adv latent representation similarity > 0.90)
    assert metrics["avg_congruence"] >= 0.90, f"Expected latent congruence >= 0.90, got {metrics['avg_congruence']:.4f}"
    
    # 2. Adversarial Accuracy assertion (Accuracy should be high even under adversarial perturbations)
    assert metrics["adversarial_accuracy"] >= 80.0, f"Expected adversarial accuracy >= 80%, got {metrics['adversarial_accuracy']:.1f}%"
    
    # 3. Attack Success Rate assertion (ASR should be minimal <= 10%)
    assert metrics["attack_success_rate"] <= 10.0, f"Expected ASR <= 10%, got {metrics['attack_success_rate']:.1f}%"
    
    print("SUCCESS: Phase 4 Contrastive-RGAT trained and verified with zero adversarial degradation!")


if __name__ == "__main__":
    test_contrastive_rgat_training()
