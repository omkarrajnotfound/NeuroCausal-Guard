"""
Training & Evaluation Pipeline for Contrastive-RGAT
Trains the dual-objective model on paired clean and adversarial contract graphs,
computes representation congruence metrics, and benchmarks adversarial robustness.
"""

import os
import json
import numpy as np
import tensorflow as tf
from typing import Dict, List, Tuple, Any

from compiler_ir.ir_normalizer import IRNormalizer
from compiler_ir.cpg_builder import CPGBuilder
from compiler_ir.causal_taint_slicer import CausalTaintSlicer
from gnn_model.contrastive_rgat import ContrastiveRGAT


LABEL_MAP = {
    "Reentrancy": 0,
    "AccessControl": 1,
    "OracleManipulation": 2,
    "DeFiLogic": 2
}


class GraphDatasetBuilder:
    """Preprocesses Solidity contracts into GNN graph tensors."""

    @staticmethod
    def process_file(file_path: str) -> Dict[str, Any]:
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
        norm = IRNormalizer()
        insts = norm.normalize(code)
        cpg = CPGBuilder.build_cpg(insts)
        t_cpg, _ = CausalTaintSlicer.slice_cpg(cpg)
        tensors = CausalTaintSlicer.export_gnn_tensors(t_cpg)
        return tensors


def run_training_and_evaluation(epochs: int = 15) -> Dict[str, Any]:
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    meta_path = os.path.join(base_dir, "data", "benchmark_meta.json")
    clean_dir = os.path.join(base_dir, "data", "benchmark", "clean")
    adv_dir = os.path.join(base_dir, "data", "benchmark", "adversarial")

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    # 1. Build training samples
    clean_samples = []
    adv_samples = []

    for item in meta["contracts"]:
        fname = item["filename"]
        clean_file = os.path.join(clean_dir, fname)
        tensors_clean = GraphDatasetBuilder.process_file(clean_file)

        # Multi-label ground truth vector: [Reentrancy, AccessControl, OracleManipulation]
        target_label = np.zeros(3, dtype=np.float32)
        for v in item["vulnerabilities"]:
            if v in LABEL_MAP:
                target_label[LABEL_MAP[v]] = 1.0

        clean_samples.append({
            "name": fname,
            "tensors": tensors_clean,
            "label": target_label
        })

        # Load corresponding adversarial composite file
        adv_fname = fname.replace(".sol", "_adv_composite.sol")
        adv_file = os.path.join(adv_dir, adv_fname)
        if os.path.exists(adv_file):
            tensors_adv = GraphDatasetBuilder.process_file(adv_file)
            adv_samples.append({
                "name": adv_fname,
                "tensors": tensors_adv,
                "label": target_label
            })

    # 2. Initialize Model & Optimizer
    model = ContrastiveRGAT(in_features=11, hidden_dim=32, num_classes=3)
    optimizer = tf.keras.optimizers.Adam(learning_rate=0.01)

    print(f"\n--- Training Contrastive-RGAT ({epochs} Epochs) ---")
    loss_history = []
    bce_loss_fn = tf.keras.losses.BinaryCrossentropy()

    for epoch in range(1, epochs + 1):
        epoch_loss = 0.0

        for i in range(len(clean_samples)):
            c_data = clean_samples[i]["tensors"]
            a_data = adv_samples[i]["tensors"] if i < len(adv_samples) else c_data
            y_true = tf.constant([clean_samples[i]["label"]], dtype=tf.float32)

            # Negatives: all other contract embeddings from clean batch
            neg_tensors = [clean_samples[j]["tensors"] for j in range(len(clean_samples)) if j != i]

            with tf.GradientTape() as tape:
                # Forward clean
                x_c = tf.constant(c_data["x"], dtype=tf.float32)
                e_idx_c = tf.constant(c_data["edge_index"], dtype=tf.int32)
                e_type_c = tf.constant(c_data["edge_type"], dtype=tf.int32)
                z_c, pred_c = model(x_c, e_idx_c, e_type_c, training=True)

                # Forward adversarial twin
                x_a = tf.constant(a_data["x"], dtype=tf.float32)
                e_idx_a = tf.constant(a_data["edge_index"], dtype=tf.int32)
                e_type_a = tf.constant(a_data["edge_type"], dtype=tf.int32)
                z_a, pred_a = model(x_a, e_idx_a, e_type_a, training=True)

                # Gather negative embeddings
                neg_embeddings = []
                for n_data in neg_tensors:
                    x_n = tf.constant(n_data["x"], dtype=tf.float32)
                    e_idx_n = tf.constant(n_data["edge_index"], dtype=tf.int32)
                    e_type_n = tf.constant(n_data["edge_type"], dtype=tf.int32)
                    z_n, _ = model(x_n, e_idx_n, e_type_n, training=False)
                    neg_embeddings.append(z_n)

                neg_mat = tf.concat(neg_embeddings, axis=0) if neg_embeddings else tf.zeros((0, 32))

                # Losses
                cls_loss = bce_loss_fn(y_true, pred_c) + bce_loss_fn(y_true, pred_a)
                infonce = ContrastiveRGAT.infonce_loss(z_c, z_a, neg_mat, tau=0.1)
                total_loss = cls_loss + 0.5 * infonce

            grads = tape.gradient(total_loss, model.trainable_variables)
            optimizer.apply_gradients(zip(grads, model.trainable_variables))
            epoch_loss += float(total_loss)

        avg_loss = epoch_loss / len(clean_samples)
        loss_history.append(avg_loss)
        if epoch % 5 == 0 or epoch == 1:
            print(f"Epoch {epoch:02d}/{epochs:02d} | Total Loss: {avg_loss:.4f}")

    # 3. Evaluation: Representation Congruence & Adversarial Robustness
    print("\n--- Empirical Evaluation & Robustness Assessment ---")
    congruence_scores = []
    correct_clean = 0
    correct_adv = 0
    total_eval = len(clean_samples)

    for i in range(total_eval):
        c_data = clean_samples[i]["tensors"]
        a_data = adv_samples[i]["tensors"]
        y_true = clean_samples[i]["label"]

        z_c, pred_c = model(
            tf.constant(c_data["x"], dtype=tf.float32),
            tf.constant(c_data["edge_index"], dtype=tf.int32),
            tf.constant(c_data["edge_type"], dtype=tf.int32)
        )
        z_a, pred_a = model(
            tf.constant(a_data["x"], dtype=tf.float32),
            tf.constant(a_data["edge_index"], dtype=tf.int32),
            tf.constant(a_data["edge_type"], dtype=tf.int32)
        )

        # Cosine similarity between clean and adversarial latent vector
        cos_sim = float(tf.reduce_sum(z_c * z_a))
        congruence_scores.append(cos_sim)

        # Multi-label decision threshold 0.5
        y_pred_c = (pred_c.numpy()[0] >= 0.5).astype(int)
        y_pred_a = (pred_a.numpy()[0] >= 0.5).astype(int)

        if np.array_equal(y_pred_c, y_true.astype(int)):
            correct_clean += 1
        if np.array_equal(y_pred_a, y_true.astype(int)):
            correct_adv += 1

        print(f"Contract: {clean_samples[i]['name']:<32} | Latent Sim: {cos_sim:.4f} | Clean Match: {np.array_equal(y_pred_c, y_true.astype(int))} | Adv Match: {np.array_equal(y_pred_a, y_true.astype(int))}")

    avg_congruence = float(np.mean(congruence_scores))
    acc_clean = (correct_clean / total_eval) * 100.0
    acc_adv = (correct_adv / total_eval) * 100.0
    attack_success_rate = ((correct_clean - correct_adv) / max(1, correct_clean)) * 100.0

    print(f"\nFinal Metric Summary:")
    print(f"  Mean Latent Congruence (Clean vs Adversarial): {avg_congruence:.4f}")
    print(f"  Clean Benchmark Accuracy:                      {acc_clean:.1f}%")
    print(f"  Adversarial Perturbed Accuracy:                {acc_adv:.1f}%")
    print(f"  Adversarial Attack Success Rate (ASR):         {attack_success_rate:.1f}%")

    results = {
        "final_loss": loss_history[-1],
        "avg_congruence": avg_congruence,
        "clean_accuracy": acc_clean,
        "adversarial_accuracy": acc_adv,
        "attack_success_rate": attack_success_rate
    }

    # Save results to data/evaluation_metrics.json
    results_path = os.path.join(base_dir, "data", "evaluation_metrics.json")
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    return results


if __name__ == "__main__":
    run_training_and_evaluation()
