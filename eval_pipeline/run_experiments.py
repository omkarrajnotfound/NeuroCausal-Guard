"""Phase 4: Leakage-resistant 5-fold held-out evaluation on real SlithIR CPGs.

Evaluates 5 real models/baselines on identical project-level folds (splits_v1.json):
  1. Slither Static Analyzer (real detector outputs from slither_baseline_raw.json)
  2. TF-IDF + LogisticRegression (scikit-learn lexical baseline)
  3. Unsliced RGAT (Ablation: full SlithIR CPG, BCE loss)
  4. Sliced RGAT w/o InfoNCE (Ablation: causal-sliced SlithIR T-CPG, BCE loss)
  5. NeuroCausal-Guard (Sliced Contrastive RGAT: T-CPG, BCE + InfoNCE loss)

Runs 3 seeds (42, 43, 44) for neural models across 5 folds, asserts zero
project_id leakage in every fold, and saves raw predictions, confusion matrices,
per-class metrics, and environment metadata to eval_pipeline/results/.
"""

from __future__ import annotations

import json
import os
import pathlib
import platform
import random
import re
import sys
import time
from typing import Dict, List, Tuple

import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)
import tensorflow as tf
from tensorflow.keras import layers, Model

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

ARTIFACTS_DIR = pathlib.Path(__file__).resolve().parent / "artifacts"
RESULTS_DIR = pathlib.Path(__file__).resolve().parent / "results"
SEEDS = [42, 43, 44]
EPOCHS = 15
LR = 5e-3
HIDDEN_DIM = 32
NUM_RELATIONS = 3  # CFG=0, DFG=1, STORAGE_DEP=2


def set_all_seeds(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    tf.random.set_seed(seed)


class RelationalGATLayer(layers.Layer):
    def __init__(self, out_features: int, num_relations: int = NUM_RELATIONS) -> None:
        super().__init__()
        self.out_features = out_features
        self.num_relations = num_relations

    def build(self, input_shape) -> None:
        in_dim = int(input_shape[0][-1])
        self.w_rel = [
            self.add_weight(shape=(in_dim, self.out_features), initializer="glorot_uniform", name=f"w_{r}")
            for r in range(self.num_relations)
        ]
        self.a_rel = [
            self.add_weight(shape=(2 * self.out_features, 1), initializer="glorot_uniform", name=f"a_{r}")
            for r in range(self.num_relations)
        ]
        self.w_self = self.add_weight(shape=(in_dim, self.out_features), initializer="glorot_uniform", name="w_self")
        self.bias = self.add_weight(shape=(self.out_features,), initializer="zeros", name="bias")

    def call(self, inputs):
        x, edge_index, edge_type = inputs
        num_nodes = tf.shape(x)[0]
        agg = tf.matmul(x, self.w_self)

        for r in range(self.num_relations):
            mask = tf.equal(edge_type, r)
            e_r = tf.boolean_mask(edge_index, mask, axis=1)

            def compute_rel():
                src = e_r[0]
                dst = e_r[1]
                hx = tf.matmul(x, self.w_rel[r])
                h_src = tf.gather(hx, src)
                h_dst = tf.gather(hx, dst)
                e_ij = tf.nn.leaky_relu(tf.matmul(tf.concat([h_dst, h_src], axis=-1), self.a_rel[r]), alpha=0.2)
                e_ij = tf.squeeze(e_ij, axis=-1)
                e_ij = tf.clip_by_value(e_ij, -10.0, 10.0)
                exp_e = tf.exp(e_ij)
                denom = tf.math.unsorted_segment_sum(exp_e, dst, num_nodes) + 1e-8
                alpha = exp_e / tf.gather(denom, dst)
                msg = h_src * tf.expand_dims(alpha, -1)
                return tf.math.unsorted_segment_sum(msg, dst, num_nodes)

            rel_msg = tf.cond(tf.shape(e_r)[1] > 0, compute_rel, lambda: tf.zeros((num_nodes, self.out_features)))
            agg = agg + rel_msg

        return tf.nn.elu(agg + self.bias)


class RGATClassifier(Model):
    def __init__(self, hidden_dim: int = HIDDEN_DIM) -> None:
        super().__init__()
        self.rgat1 = RelationalGATLayer(hidden_dim)
        self.rgat2 = RelationalGATLayer(hidden_dim)
        self.pool_gate = layers.Dense(1, activation="sigmoid")
        self.proj = layers.Dense(hidden_dim)
        self.head = layers.Dense(1)

    @tf.function(
        input_signature=[
            tf.TensorSpec(shape=[None, 11], dtype=tf.float32),
            tf.TensorSpec(shape=[2, None], dtype=tf.int32),
            tf.TensorSpec(shape=[None], dtype=tf.int32),
        ]
    )
    def encode(self, x, edge_index, edge_type):
        h = self.rgat1([x, edge_index, edge_type])
        h = self.rgat2([h, edge_index, edge_type])
        gates = self.pool_gate(h)
        pooled = tf.reduce_sum(h * gates, axis=0, keepdims=True) / (tf.reduce_sum(gates, axis=0, keepdims=True) + 1e-8)
        z = tf.math.l2_normalize(self.proj(pooled), axis=-1)
        return z

    def call(self, inputs):
        x, edge_index, edge_type = inputs
        z = self.encode(x, edge_index, edge_type)
        return tf.squeeze(self.head(z), axis=-1)


def to_tf_graph(g: dict, drop_edge_prob: float = 0.0, rng: random.Random | None = None):
    x = np.array(g["x"], dtype=np.float32)
    if len(x) == 0:
        x = np.zeros((1, 11), dtype=np.float32)
    edges = g["edges"]
    if drop_edge_prob > 0.0 and rng is not None and len(edges) > 1:
        kept = [e for e in edges if rng.random() > drop_edge_prob]
        edges = kept if kept else edges[:1]
    if len(edges) == 0:
        edge_index = np.zeros((2, 0), dtype=np.int32)
        edge_type = np.zeros((0,), dtype=np.int32)
    else:
        arr = np.array(edges, dtype=np.int32)
        edge_index = arr[:, :2].T
        edge_type = arr[:, 2]
    return (
        tf.convert_to_tensor(x, dtype=tf.float32),
        tf.convert_to_tensor(edge_index, dtype=tf.int32),
        tf.convert_to_tensor(edge_type, dtype=tf.int32),
    )


def infonce_batch_loss(z1: tf.Tensor, z2: tf.Tensor, tau: float = 0.2) -> tf.Tensor:
    logits = tf.matmul(z1, z2, transpose_b=True) / tau
    labels = tf.range(tf.shape(z1)[0])
    return tf.reduce_mean(tf.keras.losses.sparse_categorical_crossentropy(labels, logits, from_logits=True))


def train_and_predict_rgat(
    train_items: List[dict],
    test_items: List[dict],
    graphs: dict,
    graph_key: str,
    use_infonce: bool,
    seed: int,
) -> Tuple[List[float], List[int]]:
    set_all_seeds(seed)
    rng = random.Random(seed)
    model = RGATClassifier(HIDDEN_DIM)
    opt = tf.keras.optimizers.Adam(learning_rate=LR)

    # Class weighting for imbalanced labels (171 vuln vs 29 fixed-safe)
    n_pos = sum(1 for it in train_items if it["is_vulnerable"] == 1)
    n_neg = max(1, len(train_items) - n_pos)
    pos_weight = float(n_neg) / float(max(1, n_pos))

    train_tf = [(to_tf_graph(graphs[it["contract_id"]][graph_key]), float(it["is_vulnerable"]), it) for it in train_items]

    for _epoch in range(EPOCHS):
        rng.shuffle(train_tf)
        batch_size = 16
        for start in range(0, len(train_tf), batch_size):
            batch = train_tf[start : start + batch_size]
            with tf.GradientTape() as tape:
                bce_losses = []
                z1_list = []
                z2_list = []
                for g_tf, y_val, it in batch:
                    z = model.encode(*g_tf)
                    logit = tf.squeeze(model.head(z), axis=-1)
                    w = pos_weight if y_val == 1.0 else 1.0
                    loss_i = tf.nn.weighted_cross_entropy_with_logits(
                        labels=tf.constant([y_val], dtype=tf.float32),
                        logits=logit,
                        pos_weight=tf.constant(w, dtype=tf.float32),
                    )
                    bce_losses.append(tf.reduce_mean(loss_i))
                    if use_infonce:
                        g_aug = to_tf_graph(graphs[it["contract_id"]][graph_key], drop_edge_prob=0.15, rng=rng)
                        z_aug = model.encode(*g_aug)
                        z1_list.append(z)
                        z2_list.append(z_aug)

                total_loss = tf.reduce_mean(tf.stack(bce_losses))
                if use_infonce and len(z1_list) > 1:
                    z1 = tf.concat(z1_list, axis=0)
                    z2 = tf.concat(z2_list, axis=0)
                    total_loss = total_loss + 0.25 * infonce_batch_loss(z1, z2)

            grads = tape.gradient(total_loss, model.trainable_variables)
            opt.apply_gradients(zip(grads, model.trainable_variables))

    probs = []
    preds = []
    for it in test_items:
        g_tf = to_tf_graph(graphs[it["contract_id"]][graph_key])
        logit = model(g_tf)
        p = float(tf.sigmoid(logit).numpy()[0])
        probs.append(p)
        preds.append(1 if p >= 0.5 else 0)
    return probs, preds


def compute_metrics(y_true: List[int], y_pred: List[int], y_prob: List[float]) -> dict:
    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(
        y_true, y_pred, labels=[0, 1], zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    bal_acc = float(balanced_accuracy_score(y_true, y_pred))
    macro_f1 = float(np.mean(f1_cls))
    roc = float(roc_auc_score(y_true, y_prob)) if len(set(y_true)) > 1 else None
    pr_auc = float(average_precision_score(y_true, y_prob)) if len(set(y_true)) > 1 else None
    return {
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "class_0_fixed_safe": {
            "precision": round(float(p_cls[0]) * 100, 2),
            "recall": round(float(r_cls[0]) * 100, 2),
            "f1": round(float(f1_cls[0]) * 100, 2),
            "support": int(sup_cls[0]),
        },
        "class_1_vulnerable": {
            "precision": round(float(p_cls[1]) * 100, 2),
            "recall": round(float(r_cls[1]) * 100, 2),
            "f1": round(float(f1_cls[1]) * 100, 2),
            "support": int(sup_cls[1]),
        },
        "macro_f1": round(macro_f1 * 100, 2),
        "balanced_accuracy": round(bal_acc * 100, 2),
        "fpr_on_swc_fixed": round(fpr * 100, 2),
        "roc_auc": round(roc, 4) if roc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
    }


def paired_discrimination(records: List[dict], probs_by_cid: Dict[str, float]) -> dict:
    by_pair: Dict[str, Dict[int, float]] = {}
    for r in records:
        pid = r.get("pair_id")
        if pid:
            by_pair.setdefault(pid, {})[r["is_vulnerable"]] = probs_by_cid[r["contract_id"]]
    valid_pairs = [v for v in by_pair.values() if 0 in v and 1 in v]
    correct = sum(1 for v in valid_pairs if v[1] > v[0])
    return {
        "total_pairs": len(valid_pairs),
        "vuln_scored_higher": correct,
        "pair_accuracy_pct": round(100.0 * correct / len(valid_pairs), 2) if valid_pairs else 0.0,
    }


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    manifest = json.loads((ARTIFACTS_DIR / "manifest.json").read_text(encoding="utf-8"))
    splits = json.loads((ARTIFACTS_DIR / "splits_v1.json").read_text(encoding="utf-8"))
    graphs = json.loads((ARTIFACTS_DIR / "extracted_graphs.json").read_text(encoding="utf-8"))
    slither_raw = json.loads((ARTIFACTS_DIR / "slither_baseline_raw.json").read_text(encoding="utf-8"))

    # Keep only contracts where SlithIR extraction succeeded
    contracts = [c for c in manifest["contracts"] if c["contract_id"] in graphs]
    cid_to_rec = {c["contract_id"]: c for c in contracts}
    proj_to_fold = splits["project_to_fold"]

    # Load source texts for TF-IDF baseline
    texts_by_cid = {}
    for c in contracts:
        raw = pathlib.Path(c["abs_path"]).read_text(encoding="utf-8", errors="ignore")
        raw = re.sub(r"//.*", " ", re.sub(r"/\*.*?\*/", " ", raw, flags=re.S))
        texts_by_cid[c["contract_id"]] = raw

    raw_predictions = []
    summary = {
        "environment": {
            "python": platform.python_version(),
            "tensorflow": tf.__version__,
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "seeds": SEEDS,
            "epochs": EPOCHS,
        },
        "dataset": {
            "total_evaluated": len(contracts),
            "vulnerable": sum(1 for c in contracts if c["is_vulnerable"] == 1),
            "fixed_safe": sum(1 for c in contracts if c["is_vulnerable"] == 0),
            "unique_projects": len({c["project_id"] for c in contracts}),
        },
        "models": {},
    }

    # 1. Slither Static Analyzer (deterministic out-of-fold)
    sl_y_true, sl_y_pred, sl_y_prob = [], [], []
    sl_probs_map = {}
    for c in contracts:
        cid = c["contract_id"]
        y = c["is_vulnerable"]
        pred = slither_raw[cid]["pred_vulnerable"]
        sl_y_true.append(y)
        sl_y_pred.append(pred)
        sl_y_prob.append(float(pred))
        sl_probs_map[cid] = float(pred)
        raw_predictions.append({
            "model": "Slither_Static",
            "seed": 0,
            "fold": proj_to_fold[c["project_id"]],
            "contract_id": cid,
            "project_id": c["project_id"],
            "y_true": y,
            "y_pred": pred,
            "y_prob": float(pred),
        })
    summary["models"]["Slither_Static"] = {
        "metrics": compute_metrics(sl_y_true, sl_y_pred, sl_y_prob),
        "paired_swc_discrimination": paired_discrimination(contracts, sl_probs_map),
    }

    # 2. TF-IDF + LogisticRegression (5-fold project-level CV, deterministic)
    tf_y_true, tf_y_pred, tf_y_prob = [], [], []
    tf_probs_map = {}
    for fold in range(splits["num_folds"]):
        train_c = [c for c in contracts if proj_to_fold[c["project_id"]] != fold]
        test_c = [c for c in contracts if proj_to_fold[c["project_id"]] == fold]
        assert {c["project_id"] for c in train_c}.isdisjoint({c["project_id"] for c in test_c})

        vec = TfidfVectorizer(token_pattern=r"[A-Za-z_]\w*", max_features=1500)
        X_tr = vec.fit_transform([texts_by_cid[c["contract_id"]] for c in train_c])
        y_tr = [c["is_vulnerable"] for c in train_c]
        X_te = vec.transform([texts_by_cid[c["contract_id"]] for c in test_c])

        clf = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42)
        clf.fit(X_tr, y_tr)
        probs = clf.predict_proba(X_te)[:, 1]
        for c, p in zip(test_c, probs):
            pred = 1 if p >= 0.5 else 0
            tf_y_true.append(c["is_vulnerable"])
            tf_y_pred.append(pred)
            tf_y_prob.append(float(p))
            tf_probs_map[c["contract_id"]] = float(p)
            raw_predictions.append({
                "model": "TFIDF_LogReg",
                "seed": 42,
                "fold": fold,
                "contract_id": c["contract_id"],
                "project_id": c["project_id"],
                "y_true": c["is_vulnerable"],
                "y_pred": pred,
                "y_prob": float(p),
            })
    summary["models"]["TFIDF_LogReg"] = {
        "metrics": compute_metrics(tf_y_true, tf_y_pred, tf_y_prob),
        "paired_swc_discrimination": paired_discrimination(contracts, tf_probs_map),
    }

    # 3-5. Neural RGAT models across 3 seeds x 5 folds
    neural_configs = [
        ("Unsliced_RGAT", "full_cpg", False),
        ("Sliced_RGAT_NoInfoNCE", "sliced_tcpg", False),
        ("NeuroCausal_Guard_Contrastive", "sliced_tcpg", True),
    ]

    for model_name, g_key, use_nce in neural_configs:
        print(f"Starting {model_name}...", flush=True)
        seed_runs = []
        for seed in SEEDS:
            print(f"  {model_name} seed={seed}...", flush=True)
            y_true_all, y_pred_all, y_prob_all = [], [], []
            probs_map = {}
            for fold in range(splits["num_folds"]):
                train_c = [c for c in contracts if proj_to_fold[c["project_id"]] != fold]
                test_c = [c for c in contracts if proj_to_fold[c["project_id"]] == fold]
                assert {c["project_id"] for c in train_c}.isdisjoint({c["project_id"] for c in test_c})

                probs, preds = train_and_predict_rgat(train_c, test_c, graphs, g_key, use_nce, seed)
                for c, p, pr in zip(test_c, probs, preds):
                    y_true_all.append(c["is_vulnerable"])
                    y_pred_all.append(pr)
                    y_prob_all.append(p)
                    probs_map[c["contract_id"]] = p
                    raw_predictions.append({
                        "model": model_name,
                        "seed": seed,
                        "fold": fold,
                        "contract_id": c["contract_id"],
                        "project_id": c["project_id"],
                        "y_true": c["is_vulnerable"],
                        "y_pred": pr,
                        "y_prob": round(p, 6),
                    })

            m = compute_metrics(y_true_all, y_pred_all, y_prob_all)
            pd_res = paired_discrimination(contracts, probs_map)
            seed_runs.append({"seed": seed, "metrics": m, "paired_swc_discrimination": pd_res})

        # Aggregate mean ± std across seeds
        def agg(path_fn):
            vals = [path_fn(r) for r in seed_runs]
            return {"mean": round(float(np.mean(vals)), 2), "std": round(float(np.std(vals)), 2)}

        summary["models"][model_name] = {
            "per_seed": seed_runs,
            "aggregate_mean_std": {
                "macro_f1": agg(lambda r: r["metrics"]["macro_f1"]),
                "balanced_accuracy": agg(lambda r: r["metrics"]["balanced_accuracy"]),
                "vuln_f1": agg(lambda r: r["metrics"]["class_1_vulnerable"]["f1"]),
                "fixed_safe_f1": agg(lambda r: r["metrics"]["class_0_fixed_safe"]["f1"]),
                "fpr_on_swc_fixed": agg(lambda r: r["metrics"]["fpr_on_swc_fixed"]),
                "pair_accuracy_pct": agg(lambda r: r["paired_swc_discrimination"]["pair_accuracy_pct"]),
            },
        }

    summary["wall_clock_seconds"] = round(time.time() - t0, 2)
    (RESULTS_DIR / "experiment_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (RESULTS_DIR / "raw_predictions.json").write_text(json.dumps(raw_predictions, indent=2), encoding="utf-8")
    print(f"Experiments finished in {summary['wall_clock_seconds']}s. Saved to {RESULTS_DIR}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
