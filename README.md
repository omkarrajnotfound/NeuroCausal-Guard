# NeuroCausal-Guard

**Compiler-Backed SlithIR Causal Taint Slicing & Supervised Contrastive RGATs for Smart Contract Vulnerability Analysis**

Repository: `https://github.com/omkarrajnotfound/NeuroCausal-Guard.git`

---

## Overview
This repository contains the reproducible evaluation pipeline (`eval_pipeline_v2/`), verified metrics, and IEEE TDSC LaTeX working draft (`Research_Paper_Revised/`) for **NeuroCausal-Guard**.

> **For Antigravity / AI Assistants:** Read `GEMINI.md` and `WORKLOG.md` first to get the complete project state, latest verified results, and team division.

---

## Verified Current Results Snapshot
1. **Stage 1 — Slicer Diagnostics (`eval_pipeline_v2/results_stage1/stage1_summary.json`):**
   - **SmartBugs Curated (139 contracts, 85 projects):** Upgrading SSA parameter matching, storage pointer tracking, `selfdestruct` sinks, guard-to-sink edges, and 20-dim features raised strict IR vulnerable-line recall from **81.12% -> 93.23%** (**98.26%** with declaration headers).
   - **SWC Registry Pairs (17 security-scope pairs):** Slice structural separation improved from **11/17 -> 16/17**.
2. **Stages 2–4 — Zero-Leakage DAppSCAN Evaluation (`eval_pipeline_v2/stage4_results/dappscan_experiment_results.json`):**
   - **Corpus:** **261** SlithIR-extracted contracts across **158** independent projects (**142** security-SWC, **119** informational-only audited) in 5 zero-leakage folds (`dappscan_splits.json`).
   - **Foundry-Verified Mutations (`forge 1.10.1`):** **81** CBOR-stripped runtime-bytecode-equivalent `T_ren` pairs; **251** compile-verified `T_ded` variants (`dappscan_mutants_stats.json`).
   - **5-Fold × 3-Seed Results (`EPOCHS=12`, `HIDDEN_DIM=32`, `NUM_HEADS=4`, `BATCH_SIZE=32`):**
     | Model | Macro-F1 (%) | Bal. Acc. (%) | FPR (%) | `T_ren` ASR (%) | `T_ded` ASR (%) |
     | :--- | :---: | :---: | :---: | :---: | :---: |
     | `Slither_Static` (18 det.) | **60.25** | **60.26** | **42.86** | -- | -- |
     | `TFIDF_LogReg` | 54.53 | 54.81 | 57.98 | 0.00 | 1.06 |
     | `Unsliced_MH_RGAT` (BCE) | 53.49 ± 2.10 | 54.44 ± 1.49 | 50.98 ± 13.10 | 0.00 | 1.90 ± 1.27 |
     | `Sliced_MH_RGAT_BCE` | 54.86 ± 1.20 | 55.05 ± 1.15 | 50.70 ± 6.34 | 0.00 | **0.79 ± 1.12** |
     | `NeuroCausal_Guard_SupCon` | 53.05 ± 2.44 | 53.46 ± 2.18 | 52.94 ± 8.76 | 0.00 | 1.09 ± 0.92 |

---

## Repository Structure
- `GEMINI.md` — Always-on Antigravity rules, latest snapshot, and constraints.
- `WORKLOG.md` — Team handoff log (every member logs edits, verified numbers, and next steps).
- `eval_pipeline_v2/` — Active compiler/SlithIR, DAppSCAN split, Foundry mutation, and RGAT evaluation pipeline.
- `Research_Paper_Revised/` — Active IEEE TDSC LaTeX draft (`main.tex`, `sections/`, `figures/`, `references.bib`, `main.pdf`, `REVISION_LOG.md`).
- `Research_Paper/`, `src/`, `data/`, `eval_pipeline/`, `rigorous_evaluation/` — Preserved original prototype artifacts (do not overwrite).

---

## Setup on a Teammate's Machine
Large folders (`external_benchmarks/`, `.venv_eval/`) and large (>100 MB) intermediate graph caches (`dappscan_graphs.json`, `dappscan_mutants_graphs.json`) are excluded by `.gitignore`. To re-run Stage 3–4 experiments locally:

1. **Create a Python environment & install dependencies:**
   - Install `slither-analyzer==0.11.6`, `solc-select` (with `solc` `0.4.24`–`0.8.20`), `tensorflow`, `scikit-learn`, `scipy`, `numpy`, and Foundry (`forge`).
2. **Download public benchmarks into `external_benchmarks/`:**
   - Sparse-clone `InPlusLab/DAppSCAN` (`DAppSCAN-source/`) into `external_benchmarks/DAppSCAN/`.
   - Clone `smartbugs/smartbugs-curated` and `SmartContractSecurity/SWC-registry` if re-running Stage 1.
3. **Regenerate SlithIR graph caches & run Stage 4:**
   ```powershell
   python eval_pipeline_v2/extract_dappscan_slithir.py
   python eval_pipeline_v2/build_verified_mutations.py
   python eval_pipeline_v2/run_dappscan_experiments.py
   ```
4. **Compile the paper (`Research_Paper_Revised/`):**
   ```powershell
   cd Research_Paper_Revised
   pdflatex -interaction=nonstopmode main.tex
   bibtex main
   pdflatex -interaction=nonstopmode main.tex
   pdflatex -interaction=nonstopmode main.tex
   ```
