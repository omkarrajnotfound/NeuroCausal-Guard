# Revision Log (`Research_Paper_Revised/`)

**Date:** 2026-12-11
**Scope:** Created a standalone pre-evaluation working draft in `Research_Paper_Revised/` while preserving all original files in `Research_Paper/`, `data/`, `src/`, `rigorous_evaluation/`, `tests/`, and `poc_exploits/` untouched.

---

## 1. IEEE TDSC Author Instructions Verification

* **Date Checked:** 2026-12-11
* **Source:** IEEE Computer Society / IEEE Transactions on Dependable and Secure Computing (TDSC) LaTeX formatting guidelines (`IEEEtran` with `compsoc` option, referenced via `computer.org` author guidelines).
* **Verified Settings:**
  * Document class: `\documentclass[10pt,journal,compsoc]{IEEEtran}` (replacing `\documentclass[conference]{IEEEtran}`).
  * Title/abstract layout: `\IEEEtitleabstractindextext{...}` with `\IEEEdisplaynontitleabstractindextext` and `\IEEEpeerreviewmaketitle`.
  * Page budget: Regular papers are expected to be up to **12 pages** complimentary (including figures, tables, references, and author biographies), with mandatory overlength page charges beyond 12 pages—**not** a 7-page conference limit. *(Verify current IEEE TDSC Author Portal policy prior to final submission.)*

---

## 2. Bibliography Audit & Authoritative Corrections (`references.bib`)

| BibTeX Key | Action Taken | Authoritative Verification / Source |
| :--- | :--- | :--- |
| `sun2024evaluating` | **Removed** | No matching IEEE TDSC 2024 (vol. 21, no. 5, pp. 2841–2858) paper by Yuqi Sun, Zhipeng Gao, Lingxiao Jiang, and David Lo was found; the simulated LLM comparison was also removed. |
| `wu2024voterd` → `tong2026reentrancy` | **Replaced** | Verified via IEEE Computer Society / Semantic Scholar: Fei Tong, Hao-Xuan Zang, Fang Jiang, Guo Li, Hong-Yi Qiu, *"Reentrancy Vulnerability Detection in Smart Contracts Based on Adversarial Examples,"* IEEE TDSC, vol. 23, pp. 9845–9860, 2026. DOI: `10.1109/TDSC.2026.3696629`. |
| `liu2021combining` | **Corrected** | Verified via IEEE Xplore / TKDE: Zhenguang Liu, Peng Qian, **Xiaoyang Wang** (was `Xiang Wang`), Yuan Zhuang, Lin Qiu, Xun Wang; journal corrected from *IEEE TSE* to *IEEE Transactions on Knowledge and Data Engineering (TKDE)*, vol. 35, no. 2, pp. 1296–1310, 2023. DOI: `10.1109/TKDE.2021.3095196`. |
| `zhou2021defiranger` → `wu2024defiranger` | **Replaced** | Verified via IEEE TDSC / arXiv:2104.15068: *"DeFiRanger: Detecting Price Manipulation Attacks on DeFi Applications,"* IEEE TDSC, vol. 21, no. 4, pp. 4147–4161, 2024. DOI: `10.1109/TDSC.2023.3346888`. *(Note: Author list uses the TDSC 2024 record `Siwei Wu, Zhou Yu, Dabao Wang, Yajin Zhou, Lei Wu, Haoyu Wang, Xingliang Yuan`; arXiv:2104.15068 listed `Jianting He, Qinming He, Kui Ren`—verify exact IEEE Xplore final PDF author order before camera-ready.)* |
| `srikant2021generating` | **Corrected** | Verified via ICLR 2021 / `arXiv:2103.11882`: *"Generating Adversarial Computer Programs using Optimized Obfuscations,"* Shashank Srikant, Sijia Liu, Tamara Mitrovska, Shiyu Chang, Quanfu Fan, Gaoyuan Zhang, Una-May O'Reilly (ICLR 2021, not NeurIPS 2021). |
| `luu2016making` | **Corrected** | Changed `@article` + `journal` to `@inproceedings` + `booktitle`; added DOI `10.1145/2976749.2978309`. |
| `pearce2022asleep`, `cadar2008klee`, `halmos2023` | **Removed (unused)** | Not cited in the narrowed pre-evaluation draft. |
| `demoura2008z3`, `schlichtkrull2018modeling`, `velickovic2018graph`, `oord2018representation`, `scholkopf2021toward` | **Retained & Cited** | Now explicitly cited where Z3, RGAT, InfoNCE, and causal representation learning are used. *(Exact DOIs/page numbers for `feist2019slither`, `tsankov2018securify`, `torres2021confuzzius`, `zhuang2020smart`, etc. were not individually re-queried and should be double-checked against IEEE Xplore/ACM DL/DBLP prior to final submission.)* |

---

## 3. Files Created in `Research_Paper_Revised/`

| File | Summary of Changes vs. `Research_Paper/` |
| :--- | :--- |
| `main.tex` | Switched to `\documentclass[10pt,journal,compsoc]{IEEEtran}`, added pre-evaluation status notice, `\IEEEtitleabstractindextext`, `\IEEEpeerreviewmaketitle`, and `amsthm`. |
| `references.bib` | Cleaned and corrected BibTeX entries per Section 2 above. |
| `figures/system_architecture.tex` | Updated labels to accurately describe regex/heuristic IR normalization, template Z3 checks, and removed `"sim = 1.000"` and `"0% FPR"` claims. |
| `sections/abstract.tex` | Rewritten as a pre-evaluation draft abstract stating the architecture and explicitly noting prototype limits and lack of held-out evaluation. |
| `sections/introduction.tex` | Narrowed to one central contribution (causal taint-sliced contrastive RGAT); removed unsupported throughput, LLM, PoC, and zero-FPR claims. |
| `sections/problem_statement.tex` | Removed `"0.0% ASR"` and `"0.0% FPR"` objective claims; noted that current mutations lack automated compilation/equivalence checks. |
| `sections/related_work.tex` | Corrected VoteRD (`tong2026reentrancy`) and DeFiRanger (`wu2024defiranger`) citations; removed fabricated LLM evaluation claims. |
| `sections/methodology.tex` | Replaced "Certified Invariance" + invalid Lipschitz Theorem 2 with **Conditional Invariance** (Theorem 1) stating assumptions (A1)–(A3) and noting that regex IR does not satisfy (A1)–(A2) generally; documented single-head RGAT and unused $\mathcal{L}_{\text{cf}}$. |
| `sections/system_architecture.tex` | Accurately documented regex/heuristic `IRNormalizer`, positional `CPGBuilder`, NetworkX `CausalTaintSlicer`, TF/Keras `ContrastiveRGAT`, and flag-driven Z3 templates. |
| `sections/experimental_results.tex` | Removed all simulated/hardcoded tables and charts; plainly states the 5-contract set is a sanity check with train/test overlap, and summarizes the planned external-evaluation protocol. |
| `sections/discussion.tex` | Added honest Threats to Validity (construct, internal, external, theoretical scope). |
| `sections/conclusion.tex` | Summarized pre-evaluation status and immediate next steps. |
| `EXTERNAL_EVALUATION_PLAN.md` | Standalone protocol for SmartBugs Curated + DAppScan, `solc`/Slither integration, project-level splits, real baselines, and uncertainty reporting. |
| `REVISION_LOG.md` | This record of format verification, citation verification, and file changes. |

---

## 4. Phase 5 Empirical Update (2026-12-11)

* **Experimental Results Added:** Replaced the pre-evaluation placeholder in `sections/experimental_results.tex` with verified 5-fold project-level cross-validation results from `eval_pipeline/results/experiment_results.json` (197 compiled contracts: 168 vulnerable, 29 SWC-fixed, 111 unique `project_id`s; 3 seeds for neural RGAT models; real `slither-analyzer 0.11.6` and `TF-IDF + LogisticRegression` baselines).
* **Honest Reporting:** Reported negative/mixed findings transparently—specifically that causal slicing compresses graphs by 37.8% in nodes and slightly improves balanced accuracy over unsliced RGAT, whereas random edge-drop InfoNCE degrades Macro-F1, and all tested RGAT models still trail Slither static detectors in balanced accuracy and TF-IDF in Macro-F1.
* **Status:** Marked as a **working draft** (not submission-ready) pending larger verified negative/patched datasets and dynamic behavioral verification of adversarial mutations via Foundry.

---

## 5. Independent Audit Synchronization (2026-12-11)

* **Audit Record:** Created `eval_pipeline/RESULTS_AUDIT.md` (existing `eval_pipeline/results/*` and `eval_pipeline/artifacts/*` untouched).
* **Manuscript Synchronized:** Updated `abstract.tex`, `introduction.tex`, `methodology.tex`, `system_architecture.tex`, `experimental_results.tex`, `discussion.tex`, `conclusion.tex`, and `figures/system_architecture.tex` to:
  * Match the exact `epochs=20` numbers saved in `eval_pipeline/results/experiment_results.json` and verified against `raw_predictions.json`.
  * State explicitly that the RGAT models do **not** currently outperform either Slither Static or TF-IDF + LogisticRegression.
  * Disclose all audited flaws: 76 cross-fold near-duplicates (`0.75 <= J < 0.85`), target-SWC-only negative label noise, source/compiler confounding, invalid 15% random edge-drop InfoNCE positive pairs (`22/197` graphs with $\le 1$ edge), and the `epochs=20` vs. `run_log.txt` provenance mismatch.

---

## 6. Phase 5 v2 Diagnostic Revision (2026-12-11)

* **Data & Scope Alignment:** Updated `main.tex`, `figures/system_architecture.tex`, `references.bib` (added verified `durieux2020empirical` ICSE 2020 DOI `10.1145/3377811.3380364` and `feist2019slither` DOI `10.1109/WETSEB.2019.00008`), and all sections to reflect the v2 pipeline (`eval_pipeline_v2/`).
* **Removed Invalid Supervised Claims:** Because Phase 3 (`PHASE3_ADEQUACY_ASSESSMENT.md`) established that only 14 clean security-scope SWC-patched negatives exist (with 100% source confounding), removed the flawed v1 supervised RGAT / TF-IDF comparison table and random edge-drop InfoNCE claims from the main text, marking v1 runs strictly as preliminary diagnostics.
* **Added Verified v2 Findings:** Reported RQ1 (SlithIR causal-slice vulnerable-line recall & node/edge compression across 139 SmartBugs contracts / 85 independent projects), RQ2 (29 SWC-pair structural sensitivity), and RQ3 (cluster-weighted Slither recall with 1,000-resample bootstrap 95% CIs) directly from `eval_pipeline_v2/results/v2_analysis_summary.json`.


---

## Advancement Plan Execution (Stages 1–5)
- **Stage 1 (`eval_pipeline_v2/results_stage1/stage1_summary.json`):** Upgraded SlithIR causal slicer (SSA-to-non-SSA parameter matching, `StateIRVariable`/`ReferenceVariableSSA.points_to_origin` resolution, `selfdestruct` sinks, guard-to-sink edges, and 20-dim node features). Strict IR vulnerable-line recall on 139 SmartBugs Curated contracts rose from `81.12%` to `93.23%` (`98.26%` with declaration headers); SWC security-scope pair separation rose from `11/17` to `16/17`.
- **Stage 2 (`eval_pipeline_v2/stage2_dappscan/`):** Built zero-leakage 5-fold project-level benchmark from `DAppSCAN` (`dappscan_splits.json`: `262` compiled contracts across `159` projects; `49` `UNLICENSED` files excluded).
- **Stage 3 (`eval_pipeline_v2/build_verified_mutations.py`, `dappscan_mutants_stats.json`):** Extracted 20-dim SlithIR CPGs on `261/262` DAppSCAN contracts (`142` security-SWC, `119` info-only across `158` projects). Verified mutations with `solc` + Foundry `forge 1.10.1`: `81` runtime-bytecode-equivalent `T_ren` pairs (`106` compiled) and `251` compile-verified `T_ded` variants.
- **Stage 4 (`eval_pipeline_v2/stage4_results/dappscan_experiment_results.json`, `dappscan_raw_predictions.json`):** Evaluated `Slither_Static` (`60.25%` Macro-F1, `42.86%` FPR), `TFIDF_LogReg` (`54.53%`), `Unsliced_MH_RGAT` (`53.49 ± 2.10%`), `Sliced_MH_RGAT_BCE` (`54.86 ± 1.20%`, `0.0%` `T_ren` ASR, `0.79 ± 1.12%` `T_ded` ASR), and `NeuroCausal_Guard_SupCon` (`53.05 ± 2.44%`, `0.0%` `T_ren` ASR, `1.09 ± 0.92%` `T_ded` ASR, cosine sim `0.9856–0.9905`; McNemar vs. Slither $p=0.0527$, vs. TF-IDF $p=0.714$, vs. Unsliced $p=0.380$).
- **Stage 5 (`Research_Paper_Revised/`):** Added verified BibTeX entries (`khosla2020supervised`, `zheng2024dappscan` in `references.bib`), updated `main.tex`, `figures/system_architecture.tex`, and `sections/{abstract,introduction,methodology,system_architecture,experimental_results,discussion,conclusion}.tex`, and compiled `main.pdf` cleanly (6 pages, 0 errors, 0 undefined references).
