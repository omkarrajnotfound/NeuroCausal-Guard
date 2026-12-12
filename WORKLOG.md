# NeuroCausal-Guard Team Worklog

**Rule for all 3 teammates:** After finishing any coding, experiment, or paper session, add a short entry at the **top** of the log below and push to Git so everyone (and Antigravity on any machine) knows what changed.

---

## Template (Copy & Paste for New Updates)
```markdown
### YYYY-MM-DD — [Your Name] ([Branch/Role])
- **Changed:** `path/to/file` (brief description of edit)
- **Verified Outputs / Numbers:** Exact numbers + path to saved JSON/log
- **Paper Status:** Not updated yet / Updated `Research_Paper_Revised/sections/...`
- **Next Step:** What you or a teammate should do next
```

---

## Log History

### 2026-12-12 — Omkarraj Chirlekar (Stages 1–5 Baseline Complete)
- **Changed:**
  - `eval_pipeline_v2/run_v2_stage1_upgrade.py`: Upgraded SlithIR causal slicer (`non_ssa_version` param matching, storage pointer tracking, `selfdestruct` sinks, guard-to-sink edges, 20-dim node features).
  - `eval_pipeline_v2/stage2_dappscan/` + `eval_pipeline_v2/extract_dappscan_slithir.py`: Built 5-fold zero-leakage DAppSCAN benchmark (`262` compiled contracts / `159` projects; `261` SlithIR extracted across `158` projects).
  - `eval_pipeline_v2/build_verified_mutations.py`: Generated & verified `81` CBOR-stripped bytecode-equivalent `T_ren` pairs (`106` compiled) and `251` compile-verified `T_ded` variants using `solc` + Foundry `forge 1.10.1`.
  - `eval_pipeline_v2/run_dappscan_experiments.py`: Ran 5-fold × 3-seed (`42, 43, 44`) evaluation comparing `Slither_Static`, `TFIDF_LogReg`, `Unsliced_MH_RGAT`, `Sliced_MH_RGAT_BCE`, and `NeuroCausal_Guard_SupCon`.
  - `Research_Paper_Revised/`: Updated all sections, added verified citations (`khosla2020supervised`, `zheng2024dappscan`), and compiled `main.pdf` (6 pages, 0 errors).
  - Added `.gitignore`, `GEMINI.md`, `README.md`, and `WORKLOG.md` for team + Antigravity handoff.
- **Verified Outputs / Numbers:**
  - `eval_pipeline_v2/results_stage1/stage1_summary.json`: SmartBugs strict IR line recall `81.12% -> 93.23%` (`98.26%` w/ headers); SWC security-scope pair separation `11/17 -> 16/17`.
  - `eval_pipeline_v2/stage2_dappscan/dappscan_mutants_stats.json`: `81` `T_ren` bytecode-equiv, `251` `T_ded` compiled (`forge 1.10.1`).
  - `eval_pipeline_v2/stage4_results/dappscan_experiment_results.json`: `Slither_Static` **60.25%** Macro-F1; `TFIDF_LogReg` **54.53%**; `Unsliced_MH_RGAT` **53.49 ± 2.10%**; `Sliced_MH_RGAT_BCE` **54.86 ± 1.20%** (`0.0%` `T_ren` ASR, `0.79%` `T_ded` ASR); `NeuroCausal_Guard_SupCon` **53.05 ± 2.44%** (`0.0%` `T_ren` ASR, `1.09%` `T_ded` ASR, cos sim `0.9856–0.9905`; McNemar vs. Slither `p=0.0527`).
- **Paper Status:** `Research_Paper_Revised/main.pdf` compiles cleanly (working diagnostic + negative-result draft; **not yet ready for IEEE TDSC submission** until detection outperforms Slither or scope is refocused).
- **Next Step (Team Split):**
  1. Close the `54.86%` GNN vs. `60.25%` Slither classification gap (multi-file call graphs, pretrained IR/code embeddings, per-SWC error analysis on `dappscan_raw_predictions.json`).
  2. Recover more of the `480` compile failures / `147` missing-solc DAppSCAN contracts via Solidity remappings & audit `info_only` negatives.
  3. Polish `Research_Paper_Revised/` in Overleaf / Git after new verified JSON outputs land.
