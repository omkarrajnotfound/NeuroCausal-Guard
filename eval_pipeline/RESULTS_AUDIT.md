# Audit of `eval_pipeline/` Results and Methodology

**Date:** 2026-12-11
**Scope:** Independent audit of `eval_pipeline/build_manifest.py`, `eval_pipeline/build_splits.py`, `eval_pipeline/slithir_cpg_extractor.py`, `eval_pipeline/run_experiments.py`, `eval_pipeline/artifacts/*`, `eval_pipeline/results/*`, and `Research_Paper_Revised/`.
**Constraint Check:** Existing result files (`eval_pipeline/results/experiment_results.json`, `raw_predictions.json`, and `eval_pipeline/artifacts/*`) were **not** altered or overwritten during this audit.

---

## Summary of Findings

| # | Area Audited | Status | Key Finding |
| :--- | :--- | :--- | :--- |
| 1 | Result file provenance & paper sync | **INCORRECT** | `experiment_results.json` (`epochs=20`, `9336.31s`) and `raw_predictions.json` were overwritten by an orphaned earlier process (`20:44:17`), making `run_log.txt` (`epochs=15`, `19:12:58`) and `Research_Paper_Revised/` out of sync with the saved JSONs. |
| 2 | Metric arithmetic vs. raw predictions | **VERIFIED** | Recomputing all confusion matrices, per-class P/R/F1, Macro-F1, Balanced Accuracy, and FPR directly from `raw_predictions.json` matches `experiment_results.json` exactly across all 11 runs. |
| 3 | Hard `project_id` & SWC pair fold integrity | **VERIFIED** | Zero `project_id` overlap, zero `norm_sha256` overlap, and zero `pair_id` splits across the 5 folds in `splits_v1.json`. |
| 4 | Near-duplicate cross-fold leakage | **INCORRECT** | `76 / 82` uncertain duplicate pairs (`0.75 <= Jaccard < 0.85`) in `uncertain_duplicates.json` cross fold boundaries, including `simple_dao.sol` vs. `SWC-107/simple_dao*.sol` ($J=0.8409$) and Etherscan `0x...` clones. |
| 5 | Labeling of the 29 SWC-fixed contracts | **INCORRECT / UNCERTAIN** | Several `*_fixed.sol` files only fix their *target* SWC while retaining other vulnerabilities (e.g., `SWC-109/crypto_roulette_fixed.sol`, `SWC-112/proxy_fixed.sol`, `SWC-136/odd_even_fixed.sol`), creating negative-class label noise. All 29 negatives come solely from `swc-registry-pairs`, creating source/compiler confounding. |
| 6 | InfoNCE positive-pair validity | **INCORRECT** | `run_experiments.py` uses 15% random edge-drop on `sliced_tcpg`—not semantics-preserving clean/mutated contract pairs as stated in `methodology.tex`. `22/197` sliced graphs have $\le 1$ edge (trivial identity views), and in-batch negatives push same-class contracts apart. |
| 7 | Slither & TF-IDF baselines | **VERIFIED** | Both baselines are real, leakage-free, and reproducible (`Slither_Static` uses 18 real Slither detectors; `TFIDF_LogReg` fits per training fold). *Note:* `Slither_Static`'s low `17.24%` pair score is partly an artifact of binary `0/1` tie behavior. |
| 8 | RGAT class weighting & training loop | **VERIFIED** | `pos_weight = n_neg / n_pos` applied conditionally on `y_val == 1.0` produces balanced class weighting mathematically, though `run_experiments.py` currently has `EPOCHS = 15` in code vs. `epochs = 20` in `experiment_results.json`. |

---

## Detailed Audit Items

### 1. Result File Provenance & Reproducibility Gap — **INCORRECT**
* **Evidence:**
  * [experiment_results.json](file:///d:/bc%20research%20paper/eval_pipeline/results/experiment_results.json#L12) reports `"epochs": 20` and `"wall_clock_seconds": 9336.31` (timestamp `20:44:17`).
  * [raw_predictions.json](file:///d:/bc%20research%20paper/eval_pipeline/results/raw_predictions.json) (`2,167` rows, timestamp `20:44:17`) matches `experiment_results.json` exactly.
  * [run_log.txt](file:///d:/bc%20research%20paper/eval_pipeline/results/run_log.txt#L31) (timestamp `19:12:58`) records `Experiments finished in 1826.22s` (from the `EPOCHS = 15` run in [run_experiments.py](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L41)).
* **Root Cause:** An earlier `EPOCHS = 20` background Python process (`task-253`) survived cancellation of its PowerShell wrapper and finished at `20:44:17`, overwriting the `19:12:58` (`EPOCHS = 15`) JSON files. Meanwhile, `Research_Paper_Revised/` still cites the overwritten `EPOCHS = 15` numbers (`60.46% / 60.35% / 54.50%`), whereas the saved `experiment_results.json` contains `EPOCHS = 20` (`61.01% / 59.63% / 56.35%`).
* **Impact:** `Research_Paper_Revised/` and `run_log.txt` do not match `experiment_results.json` / `raw_predictions.json`.

### 2. Metric Recomputation from Raw Predictions — **VERIFIED**
* **Evidence:** Independent recomputation over all `2,167` entries (`11` model-seed runs $\times$ `197` contracts) in [raw_predictions.json](file:///d:/bc%20research%20paper/eval_pipeline/results/raw_predictions.json) matches [experiment_results.json](file:///d:/bc%20research%20paper/eval_pipeline/results/experiment_results.json) identically:
  * `Slither_Static` (`seed=0`): `TN=21, FP=8, FN=49, TP=119`, Macro-F1 `61.55%`, Bal. Acc `71.62%`, FPR `27.59%`.
  * `TFIDF_LogReg` (`seed=42`): `TN=12, FP=17, FN=15, TP=153`, Macro-F1 `66.69%`, Bal. Acc `66.23%`, FPR `58.62%`.
  * `Unsliced_RGAT` (`epochs=20`, seeds 42/43/44): Macro-F1 `59.65 / 65.06 / 58.31` (mean `61.01 ± 2.92%`), Bal. Acc `63.86 ± 3.75%`, FPR `54.02 ± 7.08%`.
  * `Sliced_RGAT_NoInfoNCE` (`epochs=20`, seeds 42/43/44): Macro-F1 `60.25 / 60.25 / 58.40` (mean `59.63 ± 0.87%`), Bal. Acc `64.08 ± 2.27%`, FPR `49.43 ± 6.50%`.
  * `NeuroCausal_Guard_Contrastive` (`epochs=20`, seeds 42/43/44): Macro-F1 `59.03 / 52.75 / 57.26` (mean `56.35 ± 2.64%`), Bal. Acc `60.39 ± 3.78%`, FPR `54.02 ± 7.08%`.

### 3. Hard `project_id`, `norm_sha256`, and SWC Pair Split Integrity — **VERIFIED**
* **Evidence:** [build_splits.py](file:///d:/bc%20research%20paper/eval_pipeline/build_splits.py#L60-L69) and verification against [splits_v1.json](file:///d:/bc%20research%20paper/eval_pipeline/artifacts/splits_v1.json) confirm:
  * `0` `project_id`s cross folds (`114` compiled projects total; `111` in the `197` SlithIR-extracted contracts).
  * `0` `norm_sha256` hashes cross folds.
  * `0` SWC-registry vulnerable/fixed `pair_id`s cross folds (`29` pairs = `58` contracts across `27` `project_id`s; `12` `project_id`s also merged identical SmartBugs Curated copies).

### 4. Near-Duplicate Cross-Fold Leakage — **INCORRECT**
* **Evidence:** [build_manifest.py](file:///d:/bc%20research%20paper/eval_pipeline/build_manifest.py#L183-L193) merges contracts only when token Jaccard $J \ge 0.85$ and logs $0.75 \le J < 0.85$ to [uncertain_duplicates.json](file:///d:/bc%20research%20paper/eval_pipeline/artifacts/uncertain_duplicates.json).
* **Audit Check:** Out of **82** pairs in `uncertain_duplicates.json`, **76 pairs cross fold boundaries** in `splits_v1.json` (32 `unchecked_low_level_calls`, 31 `reentrancy`, 13 `arithmetic`). Notable cross-fold near-duplicates include:
  * `dataset/reentrancy/simple_dao.sol` vs. `extracted_swc/SWC-107/simple_dao.sol` and `simple_dao_fixed.sol` ($J = 0.8409$)
  * `dataset/arithmetic/integer_overflow_add.sol` vs. `dataset/arithmetic/integer_overflow_minimal.sol` and `extracted_swc/SWC-101/integer_overflow_minimal.sol` ($J = 0.8462$)
  * Multiple `0x...` Etherscan reentrancy and unchecked-low-level-call clones ($J = 0.8026\text{–}0.8444$).
* **Impact:** Because near-identical contract templates appear in both train and test folds, generalization metrics on held-out folds are likely still slightly optimistic relative to strictly novel contracts.

### 5. Labeling and Confounding of the 29 Fixed Contracts — **INCORRECT / UNCERTAIN**
* **Target-SWC-only label noise (`INCORRECT` as general "safe" ground truth):** [extract_swc_pairs.py](file:///d:/bc%20research%20paper/eval_pipeline/extract_swc_pairs.py#L64-L66) labels every `*_fixed.sol` as `is_vulnerable = 0`. Inspecting the 8 `Slither_Static` false positives on those 29 contracts in [slither_baseline_raw.json](file:///d:/bc%20research%20paper/eval_pipeline/artifacts/slither_baseline_raw.json) shows several fixed files still contain *other* real vulnerabilities outside their target SWC:
  * `SWC-109/crypto_roulette_fixed.sol`: fixes uninitialized storage, but retains `weak-prng`, `timestamp`, and `incorrect-equality`.
  * `SWC-112/proxy_fixed.sol`: fixes storage collision, but retains `controlled-delegatecall`.
  * `SWC-136/odd_even_fixed.sol`: fixes unencrypted private state, but retains `reentrancy-eth` and `unchecked-lowlevel`.
  * `SWC-111/deprecated_simple_fixed.sol`: triggers `suicidal` and `unchecked-lowlevel`.
  * `SWC-135/deposit_box_fixed.sol`: triggers `locked-ether`.
* **Source-dataset & compiler confounding (`UNCERTAIN`):** In the 197 evaluated contracts, `139/139` SmartBugs Curated contracts are `is_vulnerable = 1` (`137` on `solc 0.4.25`), while `29/29` negatives (`is_vulnerable = 0`) come solely from `swc-registry-pairs` (`22` on `0.4.25`, `6` on `0.5.17`, `1` on `0.4.24`). Notably, `TFIDF_LogReg` achieves `66.69%` Macro-F1 overall yet only `51.72%` (`15/29`) on `paired_swc_discrimination`—near random chance when comparing a vulnerable contract directly against its fixed twin.

### 6. InfoNCE Positive-Pair Validity & Methodology Mismatch — **INCORRECT**
* **Evidence:**
  * [run_experiments.py](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L204-L208) calls `to_tf_graph(graphs[...][graph_key], drop_edge_prob=0.15, rng=rng)` to create the contrastive positive view `z_aug`.
  * [methodology.tex](file:///d:/bc%20research%20paper/Research_Paper_Revised/sections/methodology.tex#L50) describes InfoNCE as operating over *"clean/mutated pairs"* ($\mathbf{z}_i, \mathbf{z}_i^+$).
* **Issues:**
  1. **Not semantics-preserving:** Randomly dropping 15% of `CFG`, `DFG`, or `STORAGE_DEP` edges from a compact sliced graph can sever the vulnerability-critical path, creating semantically invalid positive pairs.
  2. **Trivial identity pairs:** `22/197` (`11.2%`) sliced graphs in [extracted_graphs.json](file:///d:/bc%20research%20paper/eval_pipeline/artifacts/extracted_graphs.json) have $\le 1$ edge, where [run_experiments.py](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L142-L144) (`len(edges) > 1`) skips edge dropping entirely (`g_aug == g`).
  3. **False negatives in InfoNCE batch:** [infonce_batch_loss](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L159-L162) treats every other contract `j != i` in the 16-item batch as a negative even if `y_j == y_i`.

### 7. Slither & TF-IDF Baselines — **VERIFIED** (with scope caveat)
* **Evidence:** [slithir_cpg_extractor.py](file:///d:/bc%20research%20paper/eval_pipeline/slithir_cpg_extractor.py#L109-L145) runs 18 real Slither security detectors (`slither-analyzer 0.11.6`). [run_experiments.py](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L287-L318) fits `TfidfVectorizer` inside each training fold only.
* **Caveat (`UNCERTAIN`):** In [paired_swc_discrimination](file:///d:/bc%20research%20paper/eval_pipeline/results/experiment_results.json#L47-L51), `Slither_Static` scores `17.24%` (`5/29`) because it outputs binary `0/1` flags and `v[1] > v[0]` counts ties (`(1,1)` or `(0,0)`) as `False`.

### 8. Training Loop & Class Weighting — **VERIFIED** (with code/config mismatch)
* **Evidence:** [run_experiments.py](file:///d:/bc%20research%20paper/eval_pipeline/run_experiments.py#L179-L203) sets `pos_weight = n_neg / n_pos` when `y_val == 1.0` and `1.0` when `y_val == 0.0`, which balances total positive and negative BCE loss contributions. However, `EPOCHS` in code is `15`, whereas the active `experiment_results.json` was produced with `EPOCHS = 20`.
