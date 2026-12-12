# Step-by-Step Implementation Plan: NeuroCausal-Guard
### A Semantics-Invariant Neuro-Symbolic & Causal Framework for Adversarially Robust Smart Contract Vulnerability Detection and Exploit Synthesis

- **Target Publication Venues:** IEEE Transactions on Dependable and Secure Computing (IEEE TDSC) / IEEE S&P / ACM TOSEM / IEEE TSE
- **Core Methodology:** Structural Causal Models (SCM) + Intermediate Representation (SlithIR) + Relational Graph Attention Networks (RGAT) + Symbolic Exploit Verification (Z3 / Foundry)

---

## 1. Executive Project Overview

Traditional deep learning models for smart contract auditing suffer from severe adversarial vulnerability and high false-positive rates because they rely on surface-level syntactic tokens. This project transitions from heuristic defenses to a principled **Neuro-Symbolic Causal Architecture**:

1. **Theoretical Grounding:** Formulates smart contract execution as a formal Structural Causal Model (SCM), eliminating superficial tokens and mathematically pruning adversarial dummy noise.
2. **Advanced Threat Scope:** Extends beyond toy vulnerabilities to complex, real-world DeFi exploits (e.g., Read-Only Reentrancy, Cross-Contract Callback Manipulation, Price Oracle Manipulation).
3. **Provable Reliability (Neuro-Symbolic Verification):** Uses the neural network to identify candidate causal exploit paths and feeds them into a symbolic execution engine to auto-generate executable **Foundry Exploit Proof-of-Concepts (PoCs)**, guaranteeing **0% false positives** for verified findings.

---

## 2. Phase-by-Phase Implementation Roadmap

```
+---------------------------------------------------------------------------------+
| Phase 1: Formalization & Threat Model (SCM, Interventions, Attack Taxonomy)     |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 2: Dataset Curation & Advanced Adversarial Mutation Suite                 |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 3: Compiler IR Normalization & Causal Taint Slicing (SlithIR + CPG)       |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 4: Contrastive & Counterfactual Relational Graph Neural Network (RGAT)    |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 5: Neuro-Symbolic Engine & Automated Foundry Exploit PoC Synthesis        |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 6: Comprehensive Benchmark Evaluation, Baselines & Ablation Studies       |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| Phase 7: IEEE Paper Manuscript Drafting, Artifact Packaging & Submission        |
+---------------------------------------------------------------------------------+
```

---

### Phase 1: Mathematical Formalization & Threat Model Definition
**Objective:** Establish the theoretical foundation required to satisfy top-tier IEEE reviewers.

1. **Define the EVM Structural Causal Model (SCM):**
   * Formulate the smart contract execution state as an SCM:
     $$\mathcal{M} = \langle U, V, \mathcal{F}, P(U) \rangle$$
     * $U$ (Exogenous variables): External transaction environment (`msg.sender`, `msg.value`, block attributes, oracle feeds).
     * $V$ (Endogenous variables): Persistent state variables, memory buffers, balance mappings, internal call stacks.
     * $\mathcal{F}$ (Structural equations): EVM opcode state transitions $v_i \leftarrow f_i(PA_i, U_i)$.
2. **Formalize Causal Interventions & Counterfactuals:**
   * Define interventions $do(X = x)$ representing code transformations (e.g., reordering storage writes relative to external calls, inserting mutex locks).
   * Define counterfactual query: *"Would the security sink $Y$ (e.g., balance drain) have triggered if state mutation $X$ was committed prior to external call $Z$?"*
3. **Formalize the Threat Model:**
   * **Syntactic Perturbations:** Variable renaming, opaque predicates, dead-code branches, control-flow flattening.
   * **Semantic/DeFi-Level Perturbations:** Cross-contract proxy routing (`delegatecall`), multi-pool liquidity callbacks (ERC-777 / ERC-4626), flash-loan wrapper manipulations.

---

### Phase 2: Dataset Curation & Adversarial Mutation Pipeline
**Objective:** Assemble an authoritative, real-world benchmark paired with automated adversarial transformations.

1. **Collect Multi-Source Ground Truth Dataset:**
   * **SmartBugs Curated & Wild:** Real-world deployed contracts with established manual audit findings.
   * **SolidiFI Benchmark:** Systematically bug-injected contracts for controlled statistical baselines.
   * **DeFiHackLabs & Immunefi Post-Mortems:** Real-world DeFi exploit contracts (2021-2026), specifically targeting:
     * Cross-Function & Read-Only Reentrancy.
     * Access Control & Arbitrary `delegatecall` injection.
     * Oracle price manipulation & arithmetic precision loss.
2. **Build Automated Adversarial Mutation Engine (`AdvMutator`):**
   * Implement automated semantics-preserving mutation operators on AST:
     * `Op_Rename`: Random and targeted lexical identifier substitution.
     * `Op_DeadCode`: Invariant dead-code branch insertion with mathematically opaque predicates.
     * `Op_Reorder`: Independent statement swapping and loop transformation.
     * `Op_ProxyWrap`: Forwarding calls through transparent proxy patterns.
3. **Verify Semantic Invariance:**
   * Run Foundry unit tests on both original and mutated contracts to mathematically verify functional equivalence.

---

### Phase 3: Compiler IR Normalization & Causal Taint Slicing
**Objective:** Convert raw source code into normalized intermediate representations and mathematically isolate causal execution paths.

1. **Compiler-Level IR Extraction:**
   * Integrate `slither-analyzer` and `solc-select` to compile contracts into **SlithIR** (Static Single Assignment intermediate representation).
   * Normalize variable indices and eliminate source-level syntactic noise.
2. **Inter-Procedural Code Property Graph (ICPG) Construction:**
   * Synthesize three graph layers into a unified ICPG:
     * **AST Layer:** Syntax hierarchy.
     * **CFG Layer:** Intra- and inter-function control-flow transitions.
     * **DFG/PDG Layer:** Data dependencies and storage variable read/write chains.
3. **Causal Taint Slicing (Pruning Non-Causal Distractions):**
   * Define **Security Sources** ($\mathcal{S}_{src}$): `msg.sender`, `tx.origin`, `msg.value`, external calldata, untrusted contract return values.
   * Define **Security Sinks** ($\mathcal{S}_{snk}$): `CALL`, `DELEGATECALL`, `STATICCALL`, `SSTORE`, `SELFDESTRUCT`.
   * Compute forward and backward slices from $\mathcal{S}_{src} \to \mathcal{S}_{snk}$.
   * **Mathematical Pruning:** Discard any disconnected subgraphs or injected dummy branches that have no directed causal pathway to a security sink.

---

### Phase 4: Contrastive & Counterfactual Graph Neural Network
**Objective:** Train an invariant deep representation that maps clean and adversarially altered contracts into congruent latent spaces.

1. **Model Architecture (Relational Graph Attention Network - RGAT):**
   * Multi-relational edge types (Control flow, Data dependency, Inter-contract call, Storage write).
   * Node feature embeddings: SlithIR opcodes, operand types, and taint state vectors.
2. **Dual-Objective Training Paradigm:**
   * **Classification Loss ($\mathcal{L}_{cls}$):** Multi-label Binary Cross-Entropy with Focal Loss to handle severe class imbalance across vulnerability types.
   * **Adversarial Contrastive Loss ($\mathcal{L}_{InfoNCE}$):**
     $$\mathcal{L}_{InfoNCE} = -\log \frac{\exp(\text{sim}(z_i, z_i^+) / \tau)}{\exp(\text{sim}(z_i, z_i^+) / \tau) + \sum_{k} \exp(\text{sim}(z_i, z_k^-) / \tau)}$$
     Forcing the representation of original contract $z_i$ and mutated twin $z_i^+$ into identical coordinates in latent space.
   * **Counterfactual Causal Regularization ($\mathcal{L}_{cf}$):**
     Enforces that applying an invariant intervention $do(X)$ causes a predictable, bounded directional shift across the vulnerability decision boundary.

---

### Phase 5: Symbolic Verification & Automated Exploit PoC Synthesis
**Objective:** Bridge the gap between probabilistic AI detection and 100% sound security verification.

1. **Path-Guided Constraint Extraction:**
   * Extract the high-attention subgraph identified by the RGAT as the probable exploit path.
   * Translate the SlithIR slice into first-order logic formulas for the **Z3 SMT Solver**.
2. **Exploit Feasibility Solving:**
   * Formulate security invariant assertions (e.g., $\text{contract\_balance}_{t+1} < \text{contract\_balance}_t - \text{withdrawn\_amount}$).
   * Query Z3 to find concrete transaction parameter assignments that trigger the assertion violation.
3. **Automated Foundry Test Generation (`.t.sol`):**
   * Automatically template a Foundry test harness reproducing the exploit:
     * Deploys the target contract.
     * Deploys an attacker contract with the synthesized payload.
     * Executes the call sequence and asserts theft of funds or unauthorized state override.
   * **Result:** Generates an empirical, zero-false-positive Proof-of-Concept proof for auditors.

---

### Phase 6: Empirical Evaluation & Benchmarking
**Objective:** Produce rock-solid experimental data that preempts reviewer objections.

1. **Comparative Baseline Evaluation:**
   * **Static Analyzers:** Slither, Mythril, Securify2.
   * **DL / GNN Baselines:** CodeBERT, GraphCodeBERT, LineVul, VoteRD (Base Paper).
   * **LLM Baselines:** GPT-4o, Claude 3.5 Sonnet, DeepSeek-Coder (Zero-shot and Chain-of-Thought prompting).
2. **Adversarial Robustness Experiments:**
   * Evaluate **Attack Success Rate (ASR)**: Percentage of times adversarial perturbations trick the model into false negatives.
   * Evaluate **F1-Score, Precision, and Recall** under varying perturbation budgets ($k = 1, 2, 5, 10$ mutations).
3. **DeFi Real-World Exploit Case Studies:**
   * Walk through 3 detailed case studies from historic hacks (e.g., Euler Finance, Cream Finance, Parity Multisig) showing how NeuroCausal-Guard pinpoints the causal flaw and generates the PoC where baselines fail.
4. **Ablation Studies:**
   * Model without SlithIR (raw AST only).
   * Model without Causal Taint Slicing (full graph).
   * Model without InfoNCE contrastive loss.
   * Model without Symbolic Verification module.

---

### Phase 7: IEEE Manuscript Writing & Submission Strategy
**Objective:** Format and articulate the work according to top-tier security standards.

1. **Manuscript Structure:**
   * **Section 1: Introduction:** Motivate real-world blockchain losses, adversarial fragility of ML, and the need for causal neuro-symbolic methods.
   * **Section 2: Background & Threat Model:** EVM semantics, adversarial code perturbation taxonomy, base paper critique.
   * **Section 3: Theoretical Formulation:** SCM definition, $do(\cdot)$ interventions, causal invariance theorems.
   * **Section 4: Proposed Framework:** System pipeline (IR $\to$ CPG $\to$ RGAT $\to$ Symbolic PoC).
   * **Section 5: Experimental Setup:** Datasets, metrics (F1, ASR, Verification Time), baselines.
   * **Section 6: Results & Analysis:** Superiority in detection, robustness against adversarial evasion, PoC generation success rate.
   * **Section 7: Discussion & Limitations:** Gas overhead, complex multi-transaction bounds.
   * **Section 8: Related Work & Conclusion.**
2. **Artifact Packaging:**
   * Dockerized reproducible environment.
   * Open-source GitHub repository with automated evaluation scripts and dataset splits.

---

## 3. Concrete Milestones & Timeline (16-Week Schedule)

| Weeks | Phase | Key Deliverables |
| :--- | :--- | :--- |
| **Weeks 1 - 2** | **Phase 1** | Formal mathematical proofs of SCM; Threat model taxonomy formulated. |
| **Weeks 3 - 4** | **Phase 2** | Curated benchmark of 5,000+ contracts; Automated mutation tool (`AdvMutator`) completed. |
| **Weeks 5 - 7** | **Phase 3** | SlithIR extractor, ICPG construction, and Causal Taint Slicing engine implemented. |
| **Weeks 8 - 10** | **Phase 4** | PyG RGAT model training; InfoNCE contrastive & counterfactual loss convergence verified. |
| **Weeks 11 - 12** | **Phase 5** | Z3 constraint solver integration; Automated Foundry `.t.sol` PoC generation working. |
| **Weeks 13 - 14** | **Phase 6** | Baseline benchmarking (VoteRD, CodeBERT, LLMs), ASR evaluation, ablation tables complete. |
| **Weeks 15 - 16** | **Phase 7** | Full 14-page IEEE TDSC / S&P LaTeX manuscript drafted, reviewed, and finalized for submission. |

---

## 4. Key Software Dependencies & Toolchain

* **Programming & Systems:** Python 3.10+, Rust (optional for fast EVM slicing)
* **Solidity Toolchain:** `solc-select`, `slither-analyzer` (SlithIR), `foundry` (`forge` / `cast`)
* **Deep Learning Frameworks:** `torch` (>=2.2), `torch_geometric` (PyG), `transformers`
* **Formal Methods & Verification:** `z3-solver` (Python API), `halmos` (symbolic testing for Foundry)
* **Benchmarking & Datasets:** SmartBugs, SolidiFI, DefiHackLabs repository
