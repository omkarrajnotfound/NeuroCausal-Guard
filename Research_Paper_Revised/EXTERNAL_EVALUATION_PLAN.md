# External Evaluation Plan (Not Yet Executed)

> **Status:** Planned protocol only. None of the datasets, compiler integrations, baseline runs, or metrics below have been executed yet.

---

## 1. Candidate Benchmarks & Licenses

| Benchmark | Role | Size & Scope | Provenance & License |
| :--- | :--- | :--- | :--- |
| **SmartBugs Curated** (`smartbugs-curated`) | Primary annotated vulnerable contract set | 143 contracts (>200 tagged vulnerability instances across DASP10 / SWC categories) | Collected from public GitHub repos, blogs, and Etherscan. Framework/scripts: Apache-2.0 / MIT. Individual `.sol` contracts retain their original upstream licenses (usable for academic research/evaluation). |
| **DAppScan** (`DAppSCAN-Source`) | Real-world DApp contracts & negative (non-vulnerable / fixed) examples | Real open-source DApp projects derived from security audit reports with SWC mappings | Academic research distribution terms; upstream open-source project licenses apply to individual contracts. |
| **SolidiFI-benchmark** *(optional secondary)* | Controlled bug-injection sensitivity check | Clean base contracts + injected vulnerability instances | Academic benchmark (Ghaleb & Pattabiraman, ISSTA 2020); underlying base contracts retain upstream licenses. |

---

## 2. Label-Validation & Exclusion Criteria

1. **SWC Scope Mapping:** Map ground-truth annotations strictly to supported SWC categories (e.g., `SWC-107` Reentrancy, `SWC-105`/`SWC-106`/`SWC-115` Access Control). Multi-label contracts are retained with exact per-SWC binary vectors.
2. **Compiler & Parse Filtering:** Attempt compilation of every contract under its declared `pragma solidity` using `solc-select`. Contracts that fail to compile or depend on unavailable external proprietary imports are **excluded**, and exact exclusion counts/reasons are logged in a machine-readable `exclusions.json` manifest.
3. **Adversarial Mutant Equivalence Verification:** For every generated variant ($\mathcal{T}_{ren}$, $\mathcal{T}_{ded}$, $\mathcal{T}_{comp}$):
   * **Compilation Equivalence:** Must compile cleanly with the exact same `solc` version as its parent contract.
   * **Behavioral Equivalence:** Must pass identical differential unit tests (e.g., Foundry `forge test`) or preserve identical runtime opcode/CFG behavior on non-dead-code paths. Any mutant that fails compilation or alters behavior is discarded and logged—never marked `semantic_invariance_verified = true` by default.

---

## 3. Project-Level Leakage-Resistant Split Method

* **Grouping Key:** Assign a unique `project_id` (repository or parent contract identifier) to every source contract.
* **Split Strategy:** Apply **Stratified Group 5-Fold Cross-Validation** (or a fixed **70% train / 15% validation / 15% test** project-level split) stratified by vulnerability class.
* **Zero-Leakage Invariant:** All adversarial variants ($\mathcal{T}_{ren}$, $\mathcal{T}_{ded}$, $\mathcal{T}_{comp}$) and any refactored/patched counterparts of a contract **must** be assigned to the exact same fold/split as their parent `project_id`.
* **Artifact:** Save deterministic split manifests (`splits_v1.json` with SHA-256 contract hashes and split IDs) prior to training.

---

## 4. Faithful Baselines (No Simulators or Hardcoded Outputs)

1. **Deterministic Static Analyzers (via SmartBugs runner):**
   * **Slither** (pinned `0.10.x`)
   * **Securify2** or **Mythril** (pinned release)
2. **Neural / Graph Baselines (Trained on Identical Project-Level Splits):**
   * **Unsliced RGAT (Ablation):** Same 2-layer RGAT architecture trained on full CPGs without causal taint slicing or InfoNCE loss.
   * **Contrastive RGAT w/o InfoNCE (Ablation):** Sliced T-CPG + RGAT trained with BCE loss only.
   * **CodeBERT / GraphCodeBERT:** Fine-tuned transformer baseline on the exact same project-level splits.
   * **VoteRD** (Tong et al., IEEE TDSC 2026): Included only if an official or faithful open-source reproduction is available and executed on the same splits.

---

## 5. Metrics, Uncertainty, and Runtime Reporting

* **Per-Class & Aggregate Metrics:** Precision, Recall, F1-score, False Positive Rate (FPR), PR-AUC, and ROC-AUC, plus full **Confusion Matrices** (`TP, FP, TN, FN`) on both clean and adversarial held-out test sets.
* **Adversarial Robustness (ASR):** Computed strictly as the fraction of *correctly detected clean vulnerable contracts* whose prediction flips to negative under verified semantics-preserving mutations.
* **Multi-Seed Uncertainty:** Run 5 fixed random seeds (`42, 43, 44, 45, 46`); report `mean ± std` and paired significance tests (e.g., McNemar's test or bootstrap 95% CI).
* **End-to-End Latency:** Measure wall-clock time per contract broken down into (a) `solc` + Slither IR extraction, (b) CPG + causal slicing, and (c) RGAT inference. (Do not mix batch throughput with single-contract latency or omit IR extraction time.)

---

## 6. Required Pinned Toolchain (Not Yet Installed Locally)

| Component | Target Version / Pinning | Purpose |
| :--- | :--- | :--- |
| `solc` + `solc-select` | Matched to contract pragmas (`0.4.24`–`0.8.26`) | Real Solidity compilation & AST/bytecode generation |
| `slither-analyzer` | Pinned `0.10.x` | Real SlithIR SSA lowering & static baseline |
| `foundry` (`forge`, `anvil`) | Pinned stable release | Differential equivalence tests & PoC execution (if PoC claims are later reintroduced) |
| `Python` + ML Stack | Python `3.10+`, `tensorflow` (or `torch` + `torch_geometric`), `z3-solver`, `networkx`, `scikit-learn` | Reproducible training/evaluation with pinned `requirements.txt` |
