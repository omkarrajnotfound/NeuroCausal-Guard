# Phase 2: Method-vs-Code Alignment & Evaluation Audit (`eval_pipeline_v2/`)

**Date:** 2026-12-11
**Status:** Preliminary `eval_pipeline/results/experiment_results.json` retained untouched as historical exploratory output only—**not** presented as final evidence.

---

## 1. Removal of Random Edge-Drop InfoNCE from Main Claims

* **Issue:** In `eval_pipeline/run_experiments.py` (line 205), the contrastive term (`NeuroCausal_Guard_Contrastive`) generated positive views via 15% random edge dropping (`drop_edge_prob=0.15`) on `sliced_tcpg`.
* **Why Invalid:**
  1. Dropping 15% of `CFG`, `DFG`, or `STORAGE_DEP` edges is **not semantics-preserving** and can sever the exact vulnerability-inducing path.
  2. `22 / 197` (`11.2%`) sliced graphs have $\le 1$ edge, where edge dropping is skipped (`len(edges) > 1`), yielding trivial identity views (`z1 == z2`).
  3. Batch negatives in `infonce_batch_loss` push apart contracts sharing the same vulnerability label.
* **Decision:** Random edge-drop InfoNCE is **removed from main claims**. Until dynamic behavioral verification (e.g., Foundry differential execution) verifies semantics-preserving contract variants, contrastive invariance training over mutated pairs cannot be validly evaluated.

---

## 2. Code-vs-Manuscript Alignment Check

| Manuscript Component | `src/` Prototype (`Research_Paper/`) | `eval_pipeline/` Compiler Pipeline | Alignment Action |
| :--- | :--- | :--- | :--- |
| **IR Normalization** | Line-based regex/substring heuristic (`src/compiler_ir/ir_normalizer.py`) | Real `solc` (`0.4.24/25`, `0.5.17`) + `slither-analyzer 0.11.6` SSA SlithIR (`node.irs_ssa`) | Describe `eval_pipeline/` compiler-backed SlithIR accurately; do not cite `src/` regex normalizer as SlithIR. |
| **CPG Relations** | Positional heuristics with `CDG`, `DFG`, `STORAGE_DEP`, `CFG` (`src/compiler_ir/cpg_builder.py`) | Real SSA `CFG`, `DFG`, and state-variable `STORAGE_DEP` (3 relations) | Manuscript must list the 3 actual relations (`CFG`, `DFG`, `STORAGE_DEP`). |
| **Causal Taint Slicing** | `Fwd(S_src) & Bwd(S_snk)` with `bwd` fallback (`src/compiler_ir/causal_taint_slicer.py`) | `Fwd(S_src) & Bwd(S_snk)` with `bwd` then full-graph fallback (`eval_pipeline/slithir_cpg_extractor.py`) | Document fallback paths explicitly and measure whether sliced nodes actually retain ground-truth vulnerable lines. |
| **RGAT Attention** | `num_heads` argument unused (`src/gnn_model/rgat_layer.py`) | Single-head relational GAT (`eval_pipeline/run_experiments.py`) | Describe accurately as single-head RGAT. |
| **Counterfactual Loss ($\mathcal{L}_{\text{cf}}$)** | Defined in `contrastive_rgat.py`, never called in `train_eval.py` | Not implemented in `run_experiments.py` | Remove $\mathcal{L}_{\text{cf}}$ from active experimental claims; mention only as unimplemented conceptual direction. |
| **Z3 / Foundry PoC** | Flag-driven toy templates (`src/symbolic_verifier/`) | Not executed (`forge` unavailable) | Omit PoC synthesis claims entirely. |

---

## 3. Preprocessing & Feature-Extraction Leakage Check

* **SlithIR Feature Extraction:** Deterministic per-contract mapping (`8` fixed IR opcode buckets + `is_source`, `is_sink`, `is_state_write` = `11` dims). No cross-contract statistics, vocabularies, or normalization parameters are fit across train/test boundaries.
* **TF-IDF Baseline:** `TfidfVectorizer` is fit exclusively inside each training fold (never on held-out test folds).
* **Preliminary Status of v1:** Because v1 suffered from `76` cross-fold near-duplicates ($0.75 \le J < 0.85$) and treated partial SWC fixes as globally safe (`is_vulnerable=0`), v1 numbers are strictly **preliminary** and superseded by the v2 adequacy assessment and experiments.
