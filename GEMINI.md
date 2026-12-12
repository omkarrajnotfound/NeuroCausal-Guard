# NeuroCausal-Guard — Antigravity Team Context & Rules

When any team member opens this repository in Antigravity, read `WORKLOG.md` first for the latest per-person updates, then follow these project rules.

## 1. What This Project Is
**NeuroCausal-Guard** is a smart-contract security research project investigating whether compiler-backed **SlithIR causal taint slicing** ($\text{Fwd}(\mathcal{S}_{src}) \cap \text{Bwd}(\mathcal{S}_{snk})$) and **Multi-Head Relational Graph Attention Networks (MH-RGAT) with Supervised Contrastive Learning (SupCon)** detect Solidity vulnerabilities while resisting semantics-preserving syntactic camouflage ($\mathcal{T}_{ren}$ identifier renaming and $\mathcal{T}_{ded}$ dead-code insertion).

- **Active Evaluation Code:** `eval_pipeline_v2/`
- **Active Revised Manuscript (IEEE TDSC LaTeX draft):** `Research_Paper_Revised/` (`main.tex` -> `main.pdf`, 6 pages)
- **Preserved Legacy Files (DO NOT MODIFY OR DELETE):** `Research_Paper/`, `src/`, `data/`, `eval_pipeline/`, `rigorous_evaluation/`, `poc_exploits/`, `tests/`, `eval_pipeline_v2/results/`, `eval_pipeline_v2/results_stage1/`.

## 2. Last Completed Work (Snapshot as of 2026-12-12)
Stages 1–5 have been completed and verified on real compiler/SlithIR outputs:
- **Stage 1 (`eval_pipeline_v2/results_stage1/stage1_summary.json`):** Upgraded SlithIR slicer (SSA parameter matching, `StateIRVariable`/`ReferenceVariableSSA.points_to_origin`, `selfdestruct` sinks, guard-to-sink edges, 20-dim features). Across 139 SmartBugs Curated contracts (85 projects), strict IR vulnerable-line recall rose from **81.12% -> 93.23%** (**98.26%** with headers); security-scope SWC pair separation rose **11/17 -> 16/17**.
- **Stage 2 (`eval_pipeline_v2/stage2_dappscan/dappscan_splits.json`):** Built zero-leakage 5-fold DAppSCAN benchmark (**262** compiled contracts across **159** projects; **49** `UNLICENSED`, **480** compile failures, **147** missing-solc excluded).
- **Stage 3 (`eval_pipeline_v2/stage2_dappscan/dappscan_mutants_stats.json`):** Extracted 20-dim SlithIR CPGs for **261/262** DAppSCAN contracts (**142** security-SWC, **119** info-only across **158** projects). Verified mutations with `solc` + Foundry (`forge 1.10.1`): **81** CBOR-stripped runtime-bytecode-equivalent $\mathcal{T}_{ren}$ twins (**106** compiled) and **251** compile-verified $\mathcal{T}_{ded}$ variants.
- **Stage 4 (`eval_pipeline_v2/stage4_results/dappscan_experiment_results.json`):** 5-fold, 3-seed (`42, 43, 44`), `EPOCHS=12`, `HIDDEN_DIM=32`, `NUM_HEADS=4`, `BATCH_SIZE=32`:
  - `Slither_Static`: **60.25%** Macro-F1, **42.86%** FPR (`TN=68, FP=51, FN=52, TP=90`)
  - `TFIDF_LogReg`: **54.53%** Macro-F1, **57.98%** FPR, $\mathcal{T}_{ren}$ ASR **0.0%** (`n=30`), $\mathcal{T}_{ded}$ ASR **1.06%** (`n=94`)
  - `Unsliced_MH_RGAT`: **53.49 ± 2.10%** Macro-F1, $\mathcal{T}_{ded}$ ASR **1.90 ± 1.27%** (cos sim `0.9314–0.9612`)
  - `Sliced_MH_RGAT_BCE`: **54.86 ± 1.20%** Macro-F1, $\mathcal{T}_{ren}$ ASR **0.0%**, $\mathcal{T}_{ded}$ ASR **0.79 ± 1.12%** (cos sim `0.9643–0.9755`)
  - `NeuroCausal_Guard_SupCon`: **53.05 ± 2.44%** Macro-F1, $\mathcal{T}_{ren}$ ASR **0.0%** (cos sim `1.0`), $\mathcal{T}_{ded}$ ASR **1.09 ± 0.92%** (cos sim `0.9856–0.9905`)
  - McNemar (`seed=42`): `NeuroCausal_vs_Slither` $p=0.0527$, `vs_Unsliced` $p=0.380$, `vs_TFIDF` $p=0.714$.
- **Stage 5 (`Research_Paper_Revised/`):** Updated all sections & compiled `main.pdf` cleanly (6 pages, 0 errors).

## 3. Non-Negotiable Scientific & Collaboration Rules
1. **Never fabricate metrics, citations, tool runs, or PoC results.** Every number in `Research_Paper_Revised/` must trace directly to saved JSONs.
2. **Excluded files on Git (>100 MB):** `external_benchmarks/`, `.venv_eval/`, `dappscan_graphs.json` (118 MB), and `dappscan_mutants_graphs.json` (163 MB) are gitignored. Regenerate them locally using `README.md` before re-running Stage 3–4 training.
3. **Current Open Bottleneck:** Causal slicing + SupCon achieved strong syntactic invariance (`0.0%` $\mathcal{T}_{ren}$ ASR, `0.9856–0.9905` $\mathcal{T}_{ded}$ cosine similarity), **but does not yet outperform `Slither_Static` (`60.25%`) on cross-project detection.** Focus next improvements on multi-file contract graphs, pretrained code/IR representations, or expanding compiled DAppSCAN coverage.
4. **Team Update Protocol:** After finishing any code/experiment/paper edit, update `WORKLOG.md` with date, author, changed files, verified JSON metrics, and next steps so teammates (and fresh Antigravity sessions) stay in sync.
