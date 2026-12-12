"""Stage 4: Leakage-resistant 5-fold DAppSCAN evaluation (Multi-Head RGAT + SupCon).

Evaluates 5 real models on the identical 5 project-level folds (dappscan_splits.json):
  1. Slither_Static (0.11.6, 18 security detectors)
  2. TFIDF_LogReg (scikit-learn, clean + verified T_ren + T_ded)
  3. Unsliced_MH_RGAT (4-head RGAT on full_cpg, 20-dim SlithIR, BCE)
  4. Sliced_MH_RGAT_BCE (4-head RGAT on sliced_tcpg, 20-dim SlithIR, BCE)
  5. NeuroCausal_Guard_SupCon (4-head RGAT on sliced_tcpg, BCE + SupCon with
     bytecode-equivalence-verified T_ren twins and same-class positives)

Uses disjoint-union batching + @tf.function for fast CPU execution.
Saves raw predictions, confusion matrices, McNemar p-values, and ASR on
verified T_ren mutants to eval_pipeline_v2/stage4_results/.
"""

from __future__ import annotations

import json
import os
import pathlib
import platform
import random
import re
import time
from typing import Dict, List, Tuple

import numpy as np
import sklearn
from scipy.stats import binomtest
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

STAGE2_DIR = pathlib.Path(__file__).resolve().parent / "stage2_dappscan"
RESULTS_DIR = pathlib.Path(__file__).resolve().parent / "stage4_results"

SEEDS = [42, 43, 44]
EPOCHS = 12
LR = 5e-3
HIDDEN_DIM = 32
NUM_HEADS = 4
HEAD_DIM = HIDDEN_DIM // NUM_HEADS
NUM_RELATIONS = 3
FEAT_DIM = 20
BATCH_SIZE = 32


def set_all_seeds(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    tf.random.set_seed(seed)


class MultiHeadRGATLayer(layers.Layer):
    def __init__(self, hidden_dim: int = HIDDEN_DIM, num_heads: int = NUM_HEADS, num_relations: int = NUM_RELATIONS) -> None:
        super().__init__()
        self.hidden_dim = hidden_dim
        self.num_heads = num_heads
        self.head_dim = hidden_dim // num_heads
        self.num_relations = num_relations

    def build(self, input_shape) -> None:
        in_dim = int(input_shape[0][-1])
        self.w_rel = [
            self.add_weight(shape=(in_dim, self.hidden_dim), initializer="glorot_uniform", name=f"w_{r}")
            for r in range(self.num_relations)
        ]
        self.a_rel = [
            self.add_weight(shape=(self.num_heads, 2 * self.head_dim), initializer="glorot_uniform", name=f"a_{r}")
            for r in range(self.num_relations)
        ]
        self.w_self = self.add_weight(shape=(in_dim, self.hidden_dim), initializer="glorot_uniform", name="w_self")
        self.bias = self.add_weight(shape=(self.hidden_dim,), initializer="zeros", name="bias")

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
                hx = tf.reshape(tf.matmul(x, self.w_rel[r]), (num_nodes, self.num_heads, self.head_dim))
                h_src = tf.gather(hx, src)  # [E, H, D]
                h_dst = tf.gather(hx, dst)  # [E, H, D]
                cat = tf.concat([h_dst, h_src], axis=-1)  # [E, H, 2D]
                e_ij = tf.nn.leaky_relu(tf.reduce_sum(cat * self.a_rel[r], axis=-1), alpha=0.2)  # [E, H]
                e_ij = tf.clip_by_value(e_ij, -10.0, 10.0)
                exp_e = tf.exp(e_ij)  # [E, H]
                denom = tf.math.unsorted_segment_sum(exp_e, dst, num_nodes) + 1e-8  # [N, H]
                alpha = exp_e / tf.gather(denom, dst)  # [E, H]
                msg = tf.reshape(h_src * tf.expand_dims(alpha, -1), (-1, self.hidden_dim))
                return tf.math.unsorted_segment_sum(msg, dst, num_nodes)

            rel_msg = tf.cond(tf.shape(e_r)[1] > 0, compute_rel, lambda: tf.zeros((num_nodes, self.hidden_dim)))
            agg = agg + rel_msg

        return tf.nn.elu(agg + self.bias)


class MultiHeadRGATClassifier(Model):
    def __init__(self) -> None:
        super().__init__()
        self.proj_in = layers.Dense(HIDDEN_DIM, activation="elu")
        self.rgat1 = MultiHeadRGATLayer(HIDDEN_DIM, NUM_HEADS)
        self.rgat2 = MultiHeadRGATLayer(HIDDEN_DIM, NUM_HEADS)
        self.norm1 = layers.LayerNormalization()
        self.norm2 = layers.LayerNormalization()
        self.gate = layers.Dense(1, activation="sigmoid")
        self.proj = layers.Dense(HIDDEN_DIM)
        self.head = layers.Dense(1)

    def encode_batch(self, x, edge_index, edge_type, batch_idx, num_graphs):
        h0 = self.proj_in(x)
        h1 = self.norm1(h0 + self.rgat1([h0, edge_index, edge_type]))
        h2 = self.norm2(h1 + self.rgat2([h1, edge_index, edge_type]))

        g_w = self.gate(h2)
        gate_sum = tf.math.unsorted_segment_sum(g_w, batch_idx, num_graphs) + 1e-8
        p_gate = tf.math.unsorted_segment_sum(h2 * g_w, batch_idx, num_graphs) / gate_sum
        p_mean = tf.math.unsorted_segment_mean(h2, batch_idx, num_graphs)
        p_max = tf.math.unsorted_segment_max(h2, batch_idx, num_graphs)
        pooled = tf.concat([p_gate, p_mean, p_max], axis=-1)
        z = tf.math.l2_normalize(self.proj(pooled), axis=-1)
        return z

    def call(self, inputs):
        x, edge_index, edge_type, batch_idx, num_graphs = inputs
        z = self.encode_batch(x, edge_index, edge_type, batch_idx, num_graphs)
        return tf.squeeze(self.head(z), axis=-1), z


def pack_disjoint_batch(graph_dicts: List[dict]):
    xs, srcs, dsts, ets, bidx = [], [], [], [], []
    offset = 0
    for gi, g in enumerate(graph_dicts):
        gx = np.array(g["x"], dtype=np.float32)
        if len(gx) == 0:
            gx = np.zeros((1, FEAT_DIM), dtype=np.float32)
        n = len(gx)
        xs.append(gx)
        bidx.append(np.full((n,), gi, dtype=np.int32))
        for u, v, et in g["edges"]:
            if 0 <= u < n and 0 <= v < n:
                srcs.append(u + offset)
                dsts.append(v + offset)
                ets.append(et)
        offset += n

    x_t = tf.convert_to_tensor(np.concatenate(xs, axis=0), dtype=tf.float32)
    b_t = tf.convert_to_tensor(np.concatenate(bidx, axis=0), dtype=tf.int32)
    if srcs:
        ei_t = tf.convert_to_tensor(np.array([srcs, dsts], dtype=np.int32), dtype=tf.int32)
        et_t = tf.convert_to_tensor(np.array(ets, dtype=np.int32), dtype=tf.int32)
    else:
        ei_t = tf.zeros((2, 0), dtype=tf.int32)
        et_t = tf.zeros((0,), dtype=tf.int32)
    return x_t, ei_t, et_t, b_t, tf.constant(len(graph_dicts), dtype=tf.int32)


def supcon_loss(z: tf.Tensor, labels: tf.Tensor, tau: float = 0.15) -> tf.Tensor:
    """Supervised Contrastive Loss: pulls same-class & verified-mutant twins together."""
    sim = tf.matmul(z, z, transpose_b=True) / tau
    n = tf.shape(z)[0]
    mask_self = tf.eye(n, dtype=tf.bool)
    sim = tf.where(mask_self, tf.fill((n, n), -1e9), sim)
    log_prob = sim - tf.reduce_logsumexp(sim, axis=1, keepdims=True)

    y_col = tf.reshape(labels, (-1, 1))
    pos_mask = tf.logical_and(tf.equal(y_col, tf.transpose(y_col)), tf.logical_not(mask_self))
    pos_f = tf.cast(pos_mask, tf.float32)
    pos_cnt = tf.reduce_sum(pos_f, axis=1)
    mean_log_prob_pos = tf.reduce_sum(pos_f * log_prob, axis=1) / tf.maximum(pos_cnt, 1.0)
    valid = tf.cast(pos_cnt > 0, tf.float32)
    return -tf.reduce_sum(valid * mean_log_prob_pos) / tf.maximum(tf.reduce_sum(valid), 1.0)


def train_and_eval_rgat(
    train_items: List[dict],
    test_items: List[dict],
    graphs: dict,
    mutants: dict,
    graph_key: str,
    use_supcon: bool,
    seed: int,
):
    set_all_seeds(seed)
    rng = random.Random(seed)
    model = MultiHeadRGATClassifier()
    opt = tf.keras.optimizers.Adam(learning_rate=LR)

    n_pos = sum(1 for it in train_items if it["y"] == 1)
    n_neg = max(1, len(train_items) - n_pos)
    pos_weight = float(n_neg) / float(max(1, n_pos))

    @tf.function(
        input_signature=[
            tf.TensorSpec(shape=[None, FEAT_DIM], dtype=tf.float32),
            tf.TensorSpec(shape=[2, None], dtype=tf.int32),
            tf.TensorSpec(shape=[None], dtype=tf.int32),
            tf.TensorSpec(shape=[None], dtype=tf.int32),
            tf.TensorSpec(shape=[], dtype=tf.int32),
            tf.TensorSpec(shape=[None], dtype=tf.float32),
        ]
    )
    def train_step(x, ei, et, bidx, ng, y_vec):
        with tf.GradientTape() as tape:
            logits, z = model([x, ei, et, bidx, ng], training=True)
            bce = tf.nn.weighted_cross_entropy_with_logits(
                labels=y_vec, logits=logits, pos_weight=pos_weight
            )
            loss = tf.reduce_mean(bce)
            if use_supcon:
                loss = loss + 0.25 * supcon_loss(z, y_vec)
        grads = tape.gradient(loss, model.trainable_variables)
        opt.apply_gradients(zip(grads, model.trainable_variables))
        return loss

    for _ in range(EPOCHS):
        idxs = list(range(len(train_items)))
        rng.shuffle(idxs)
        for s in range(0, len(idxs), BATCH_SIZE):
            b_items = [train_items[i] for i in idxs[s : s + BATCH_SIZE]]
            g_list = [graphs[it["contract_id"]][graph_key] for it in b_items]
            y_list = [float(it["y"]) for it in b_items]
            if use_supcon:
                # Pair each item that has a bytecode-verified t_ren twin in the same batch
                for it in b_items:
                    cid = it["contract_id"]
                    if cid in mutants and "t_ren" in mutants[cid]:
                        g_list.append(mutants[cid]["t_ren"][graph_key])
                        y_list.append(float(it["y"]))
            x, ei, et, bidx, ng = pack_disjoint_batch(g_list)
            train_step(x, ei, et, bidx, ng, tf.constant(y_list, dtype=tf.float32))

    # Predict on clean test items
    clean_probs, clean_zs = [], []
    for s in range(0, len(test_items), BATCH_SIZE):
        b_items = test_items[s : s + BATCH_SIZE]
        x, ei, et, bidx, ng = pack_disjoint_batch([graphs[it["contract_id"]][graph_key] for it in b_items])
        logits, z = model([x, ei, et, bidx, ng], training=False)
        clean_probs.extend(tf.sigmoid(logits).numpy().tolist())
        clean_zs.extend(z.numpy().tolist())

    # Predict on t_ren and t_ded test items where available
    ren_preds, ded_preds = {}, {}
    for s in range(0, len(test_items), BATCH_SIZE):
        b_items = test_items[s : s + BATCH_SIZE]
        ren_items = [it for it in b_items if it["contract_id"] in mutants and "t_ren" in mutants[it["contract_id"]]]
        if ren_items:
            x, ei, et, bidx, ng = pack_disjoint_batch([mutants[it["contract_id"]]["t_ren"][graph_key] for it in ren_items])
            logits, z = model([x, ei, et, bidx, ng], training=False)
            for it, p, zv in zip(ren_items, tf.sigmoid(logits).numpy().tolist(), z.numpy().tolist()):
                ren_preds[it["contract_id"]] = (float(p), zv)
        ded_items = [it for it in b_items if it["contract_id"] in mutants and "t_ded" in mutants[it["contract_id"]]]
        if ded_items:
            x, ei, et, bidx, ng = pack_disjoint_batch([mutants[it["contract_id"]]["t_ded"][graph_key] for it in ded_items])
            logits, z = model([x, ei, et, bidx, ng], training=False)
            for it, p, zv in zip(ded_items, tf.sigmoid(logits).numpy().tolist(), z.numpy().tolist()):
                ded_preds[it["contract_id"]] = (float(p), zv)

    return clean_probs, clean_zs, ren_preds, ded_preds


def compute_metrics(y_true: List[int], y_pred: List[int], y_prob: List[float]) -> dict:
    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(y_true, y_pred, labels=[0, 1], zero_division=0)
    tn, fp, fn, tp = [int(v) for v in confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()]
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return {
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "class_0_info_only": {"precision": round(float(p_cls[0]) * 100, 2), "recall": round(float(r_cls[0]) * 100, 2), "f1": round(float(f1_cls[0]) * 100, 2), "support": int(sup_cls[0])},
        "class_1_security_swc": {"precision": round(float(p_cls[1]) * 100, 2), "recall": round(float(r_cls[1]) * 100, 2), "f1": round(float(f1_cls[1]) * 100, 2), "support": int(sup_cls[1])},
        "macro_f1": round(float(np.mean(f1_cls)) * 100, 2),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)) * 100, 2),
        "fpr": round(fpr * 100, 2),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
    }


def mcnemar_pvalue(y_true: List[int], pred_a: List[int], pred_b: List[int]) -> float:
    a_ok = [pa == y for pa, y in zip(pred_a, y_true)]
    b_ok = [pb == y for pb, y in zip(pred_b, y_true)]
    b = sum(1 for ao, bo in zip(a_ok, b_ok) if ao and not bo)
    c = sum(1 for ao, bo in zip(a_ok, b_ok) if not ao and bo)
    if b + c == 0:
        return 1.0
    return round(float(binomtest(b, b + c, 0.5).pvalue), 4)


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    manifest = json.loads((STAGE2_DIR / "dappscan_manifest.json").read_text(encoding="utf-8"))
    splits = json.loads((STAGE2_DIR / "dappscan_splits.json").read_text(encoding="utf-8"))
    graphs = json.loads((STAGE2_DIR / "dappscan_graphs.json").read_text(encoding="utf-8"))
    mutants = json.loads((STAGE2_DIR / "dappscan_mutants_graphs.json").read_text(encoding="utf-8"))
    slither_raw = json.loads((STAGE2_DIR / "dappscan_slither_raw.json").read_text(encoding="utf-8"))

    contracts = []
    for c in manifest["contracts"]:
        if c["contract_id"] in graphs:
            contracts.append({**c, "y": 1 if c["has_security_swc"] else 0})

    proj_to_fold = splits["project_to_fold"]
    texts_by_cid = {}
    for c in contracts:
        raw = open(c["abs_path"], encoding="utf-8", errors="ignore").read()
        texts_by_cid[c["contract_id"]] = re.sub(r"//.*", " ", re.sub(r"/\*.*?\*/", " ", raw, flags=re.S))

    raw_preds = []
    summary = {
        "environment": {"python": platform.python_version(), "tensorflow": tf.__version__, "scikit_learn": sklearn.__version__, "seeds": SEEDS, "epochs": EPOCHS, "hidden_dim": HIDDEN_DIM, "num_heads": NUM_HEADS},
        "dataset": {"total": len(contracts), "security_swc": sum(c["y"] for c in contracts), "info_only": sum(1 - c["y"] for c in contracts), "projects": len({c["project_id"] for c in contracts})},
        "models": {},
    }

    # 1. Slither Static
    sl_yt = [c["y"] for c in contracts]
    sl_yp = [slither_raw[c["contract_id"]]["pred_vulnerable"] for c in contracts]
    sl_ypr = [float(p) for p in sl_yp]
    summary["models"]["Slither_Static"] = {"metrics": compute_metrics(sl_yt, sl_yp, sl_ypr)}

    # 2. TF-IDF + LogReg (clean + t_ren + t_ded)
    tf_yt, tf_yp, tf_ypr = [], [], []
    tf_ren_asr_num, tf_ren_asr_den = 0, 0
    tf_ded_asr_num, tf_ded_asr_den = 0, 0
    for fold in range(splits["num_folds"]):
        tr = [c for c in contracts if proj_to_fold[c["project_id"]] != fold]
        te = [c for c in contracts if proj_to_fold[c["project_id"]] == fold]
        assert {c["project_id"] for c in tr}.isdisjoint({c["project_id"] for c in te})
        vec = TfidfVectorizer(token_pattern=r"[A-Za-z_]\w*", max_features=2000)
        X_tr = vec.fit_transform([texts_by_cid[c["contract_id"]] for c in tr])
        clf = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42)
        clf.fit(X_tr, [c["y"] for c in tr])
        probs = clf.predict_proba(vec.transform([texts_by_cid[c["contract_id"]] for c in te]))[:, 1]
        for c, p in zip(te, probs):
            pr = 1 if p >= 0.5 else 0
            tf_yt.append(c["y"]); tf_yp.append(pr); tf_ypr.append(float(p))
            cid = c["contract_id"]
            if c["y"] == 1 and pr == 1 and cid in mutants:
                if "t_ren_code" in mutants[cid]:
                    tf_ren_asr_den += 1
                    pr_r = int(clf.predict_proba(vec.transform([mutants[cid]["t_ren_code"]]))[0, 1] >= 0.5)
                    if pr_r == 0: tf_ren_asr_num += 1
                if "t_ded_code" in mutants[cid]:
                    tf_ded_asr_den += 1
                    pr_d = int(clf.predict_proba(vec.transform([mutants[cid]["t_ded_code"]]))[0, 1] >= 0.5)
                    if pr_d == 0: tf_ded_asr_num += 1
    summary["models"]["TFIDF_LogReg"] = {
        "metrics": compute_metrics(tf_yt, tf_yp, tf_ypr),
        "t_ren_asr_pct": round(100 * tf_ren_asr_num / max(1, tf_ren_asr_den), 2),
        "t_ren_tested": tf_ren_asr_den,
        "t_ded_asr_pct": round(100 * tf_ded_asr_num / max(1, tf_ded_asr_den), 2),
        "t_ded_tested": tf_ded_asr_den,
    }

    # 3-5. Multi-Head RGAT variants
    neural_cfgs = [
        ("Unsliced_MH_RGAT", "full_cpg", False),
        ("Sliced_MH_RGAT_BCE", "sliced_tcpg", False),
        ("NeuroCausal_Guard_SupCon", "sliced_tcpg", True),
    ]
    seed42_preds = {}
    for m_name, g_key, use_sc in neural_cfgs:
        print(f"Training {m_name}...", flush=True)
        runs = []
        for seed in SEEDS:
            print(f"  {m_name} seed={seed}...", flush=True)
            yt_all, yp_all, ypr_all = [], [], []
            ren_num, ren_den, ded_num, ded_den = 0, 0, 0, 0
            ren_sims, ded_sims = [], []
            for fold in range(splits["num_folds"]):
                tr = [c for c in contracts if proj_to_fold[c["project_id"]] != fold]
                te = [c for c in contracts if proj_to_fold[c["project_id"]] == fold]
                assert {c["project_id"] for c in tr}.isdisjoint({c["project_id"] for c in te})
                probs, zs, r_preds, d_preds = train_and_eval_rgat(tr, te, graphs, mutants, g_key, use_sc, seed)
                for c, p, zv in zip(te, probs, zs):
                    pr = 1 if p >= 0.5 else 0
                    cid = c["contract_id"]
                    yt_all.append(c["y"]); yp_all.append(pr); ypr_all.append(p)
                    raw_preds.append({"model": m_name, "seed": seed, "fold": fold, "contract_id": cid, "y_true": c["y"], "y_pred": pr, "y_prob": round(p, 6)})
                    if cid in r_preds:
                        rp_prob, r_zv = r_preds[cid]
                        ren_sims.append(float(np.dot(zv, r_zv)))
                        if c["y"] == 1 and pr == 1:
                            ren_den += 1
                            if rp_prob < 0.5: ren_num += 1
                    if cid in d_preds:
                        dp_prob, d_zv = d_preds[cid]
                        ded_sims.append(float(np.dot(zv, d_zv)))
                        if c["y"] == 1 and pr == 1:
                            ded_den += 1
                            if dp_prob < 0.5: ded_num += 1

            if seed == 42:
                seed42_preds[m_name] = (yt_all, yp_all)
            runs.append({
                "seed": seed,
                "metrics": compute_metrics(yt_all, yp_all, ypr_all),
                "t_ren_asr_pct": round(100 * ren_num / max(1, ren_den), 2),
                "t_ren_cos_sim": round(float(np.mean(ren_sims)), 4) if ren_sims else None,
                "t_ded_asr_pct": round(100 * ded_num / max(1, ded_den), 2),
                "t_ded_cos_sim": round(float(np.mean(ded_sims)), 4) if ded_sims else None,
            })

        def agg(fn):
            vals = [fn(r) for r in runs]
            return {"mean": round(float(np.mean(vals)), 2), "std": round(float(np.std(vals)), 2)}

        summary["models"][m_name] = {
            "per_seed": runs,
            "aggregate_mean_std": {
                "macro_f1": agg(lambda r: r["metrics"]["macro_f1"]),
                "balanced_accuracy": agg(lambda r: r["metrics"]["balanced_accuracy"]),
                "roc_auc": agg(lambda r: r["metrics"]["roc_auc"]),
                "pr_auc": agg(lambda r: r["metrics"]["pr_auc"]),
                "fpr": agg(lambda r: r["metrics"]["fpr"]),
                "t_ren_asr_pct": agg(lambda r: r["t_ren_asr_pct"]),
                "t_ded_asr_pct": agg(lambda r: r["t_ded_asr_pct"]),
            },
        }

    # McNemar's test on seed 42 out-of-fold predictions
    if "NeuroCausal_Guard_SupCon" in seed42_preds:
        yt_ncg, yp_ncg = seed42_preds["NeuroCausal_Guard_SupCon"]
        yt_uns, yp_uns = seed42_preds["Unsliced_MH_RGAT"]
        summary["mcnemar_seed42"] = {
            "NeuroCausal_vs_Unsliced": mcnemar_pvalue(yt_ncg, yp_ncg, yp_uns),
            "NeuroCausal_vs_Slither": mcnemar_pvalue(yt_ncg, yp_ncg, sl_yp),
            "NeuroCausal_vs_TFIDF": mcnemar_pvalue(yt_ncg, yp_ncg, tf_yp),
        }

    summary["wall_clock_seconds"] = round(time.time() - t0, 2)
    (RESULTS_DIR / "dappscan_experiment_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (RESULTS_DIR / "dappscan_raw_predictions.json").write_text(json.dumps(raw_preds, indent=2), encoding="utf-8")
    print("Stage 4 DAppSCAN experiments finished in", summary["wall_clock_seconds"], "s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
