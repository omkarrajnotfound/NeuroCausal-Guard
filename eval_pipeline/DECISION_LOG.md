# Evaluation Pipeline Decision Log

## Phase 1 — Dataset Identity & Leakage-Resistant Splits
- **2026-12-11 — Fixed generic URL grouping bug:** `smartbugs-curated/vulnerabilities.json` uses generic strings such as `"etherscan.io"` (67 contracts), `"https://github.com/sigp/solidity-security-blog"` (8 contracts), and `"https://github.com/ConsenSys/evm-analyzer-benchmark-suite"` (5 contracts). Grouping by generic URLs caused `fold_2` to absorb 78 contracts. Fixed `build_manifest.py` to ignore generic/index URLs and group only by: (1) exact file SHA-256, (2) comment/whitespace-normalized SHA-256, (3) connected components of token Jaccard similarity $\ge 0.85$ (logging uncertain pairs $0.75 \le J < 0.85$ to `artifacts/uncertain_duplicates.json`), and (4) explicit SWC-registry vulnerable/fixed pair stems.
- **2026-12-11 — Split strategy:** 5-fold Stratified Group Cross-Validation (`project_id` as group, `(is_vulnerable, primary_category)` as stratum) with greedy size-aware fold assignment over *intact* project groups. Never splits a project or duplicate family across folds.

## Phase 2 — Trustworthy Safe / Fixed Examples
- **2026-12-11 — SWC-Registry inspection:** Cloned `SmartContractSecurity/SWC-registry` (MIT License). Verified 30 matched `<name>.sol` + `<name>_fixed.sol` pairs (plus `access_control_fixed_1/2.sol` and `typo_safe_math.sol`) embedded in `entries/docs/SWC-*.md`. Added these pairs to `eval_pipeline/extracted_swc/`, keeping each vulnerable/fixed pair under the same `project_id`.
- **2026-12-11 — Negative-label discipline:** Fixed contracts in `SWC-registry` are labeled `is_vulnerable = 0` *specifically for their target SWC fix*. Did not label any unaudited Etherscan/DAppScan contracts as safe. Because the verified negative set is small (~30–33 contracts) and unit-level, FPR is reported strictly on this SWC-fixed subset with explicit scope caveats.

## Phase 3 — Compiler, SlithIR CPG, and Mutation Verification
- **2026-12-11 — Real compiler & SlithIR:** Compiled contracts via `solc 0.4.24`, `0.4.25`, and `0.5.17` in `.venv_eval` and extracted real SSA SlithIR (`node.irs_ssa`) via `slither-analyzer 0.11.6`. Excluded contracts whose exact pragma is uninstalled or fails compilation (`artifacts/exclusions.json`).
- **2026-12-11 — Mutation behavioral verification unavailable:** `forge` (Foundry) is not installed locally, so dynamic behavioral equivalence of adversarial mutations ($\mathcal{T}_{ren}, \mathcal{T}_{ded}, \mathcal{T}_{comp}$) cannot be verified. Per Phase 3 rules, mutations are labeled `behaviorally_unverified` (compilation-checked only) and **excluded from robustness claims**.

## Phase 4 — Defensible Held-Out Experiments
- **2026-12-11 — Baselines & ablations:** Replaced all simulated/hardcoded baselines with real runnable implementations evaluated on identical 5-fold project-level splits (`seed=42, 43, 44`):
  1. **Slither Static Baseline** (`slither-analyzer 0.11.6` real detector execution).
  2. **TF-IDF + LogisticRegression** (`scikit-learn 1.9.0` lexical baseline).
  3. **Unsliced RGAT (Ablation)** (`tensorflow 2.22.0rc0`, full SlithIR CPG, BCE loss).
  4. **Sliced RGAT w/o InfoNCE (Ablation)** (causal-sliced SlithIR T-CPG, BCE loss).
  5. **NeuroCausal-Guard (Sliced Contrastive RGAT)** (causal-sliced SlithIR T-CPG, BCE + InfoNCE over training-fold pairs).
- **2026-12-11 — Excluded experiments:** No LLM comparisons, no mainnet fork replays, no 1,000-contract synthetic scaling, and no Lipschitz certification runs.
