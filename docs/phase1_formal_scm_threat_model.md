# Phase 1: Mathematical Formalization & Threat Model Specification
## NeuroCausal-Guard: Structural Causal Modeling (SCM) & Threat Taxonomy for Smart Contracts

---

## 1. Mathematical Formalization of the EVM Structural Causal Model

We formalize smart contract execution not as an unstructured token sequence or static syntax tree, but as a formal **Structural Causal Model (SCM)** governed by Judea Pearl’s causal framework.

### 1.1 Structural Causal Model Definition

Let an Ethereum Virtual Machine (EVM) execution instance be defined as an SCM 4-tuple:
$$\mathcal{M}_{EVM} = \langle \mathbf{U}, \mathbf{V}, \mathcal{F}, P(\mathbf{U}) \rangle$$

Where:
* **$\mathbf{U} = \{u_1, u_2, \dots, u_m\}$ is the set of Exogenous (Background) Variables:**
  Variables determined outside the contract boundary by the blockchain environment or transaction context:
  * $u_{\text{caller}} \in \text{Address}$: The transaction initiator (`msg.sender` or `tx.origin`).
  * $u_{\text{val}} \in \mathbb{N}$: The ether quantity transferred (`msg.value`).
  * $u_{\text{data}} \in \{0, 1\}^*$: The input calldata payload including function selector and encoded arguments.
  * $u_{\text{blk}} \in \mathbb{N} \times \mathbb{N} \times \dots$: Block context (block number, timestamp, basefee).
  * $u_{\text{oracle}} \in \mathbb{R}^+$: External oracle price feeds or liquidity pool reserves.
  * $P(\mathbf{U})$ represents the probability distribution over external transaction inputs.

* **$\mathbf{V} = \{v_1, v_2, \dots, v_n\}$ is the set of Endogenous (Internal State) Variables:**
  Variables determined internally by the contract's execution semantics:
  * $v_{\text{pc}} \in \mathbb{N}$: The program counter indexing instructions in the intermediate representation (SlithIR).
  * $v_{\text{stack}} \in \mathbb{W}^{1024}$: The EVM operand stack state ($\mathbb{W} = 256$-bit words).
  * $v_{\text{mem}} \in \mathbb{B}^*$: Byte-addressable volatile execution memory.
  * $v_{\text{store}} \in \mathbb{W} \to \mathbb{W}$: Persistent contract key-value storage state.
  * $v_{\text{call}} \in \{\bot\} \cup (\text{Address} \times \mathbb{N} \times \{0,1\}^*)$: External call frames dispatched by the contract.

* **$\mathcal{F} = \{f_1, f_2, \dots, f_n\}$ is the set of Structural Deterministic Equations:**
  For each endogenous variable $v_i \in \mathbf{V}$, there exists a structural function $f_i$ such that:
  $$v_i \leftarrow f_i(\mathbf{PA}_i, \mathbf{U}_i)$$
  where $\mathbf{PA}_i \subseteq \mathbf{V} \setminus \{v_i\}$ denotes the endogenous parents of $v_i$, and $\mathbf{U}_i \subseteq \mathbf{U}$ denotes the exogenous parents. The functions $f_i$ directly encode the operational semantics of EVM / SlithIR instructions (e.g., arithmetic computation, storage write `SSTORE`, condition evaluation `JUMPI`).

---

### 1.2 The Causal Directed Acyclic Graph (Causal DAG)

The SCM $\mathcal{M}_{EVM}$ induces a directed causal graph:
$$\mathcal{G} = (\mathcal{V}, \mathcal{E}), \quad \text{where } \mathcal{V} = \mathbf{U} \cup \mathbf{V}$$

A directed edge $(k_a, k_b) \in \mathcal{E}$ exists if and only if $k_a$ appears as an argument in the structural equation $f_b$ that generates $k_b$:
$$\frac{\partial f_b}{\partial k_a} \neq 0 \implies (k_a, k_b) \in \mathcal{E}$$

Edges are categorized into four semantic relational types:
1. $\mathcal{E}_{cf}$: **Control Flow Dependency** (branching decisions and loop conditions governing instruction reachability).
2. $\mathcal{E}_{df}$: **Data Flow Dependency** (direct SSA variable assignments and arithmetic/logical derivations).
3. $\mathcal{E}_{sd}$: **Storage Dependency** (persistent read-after-write or write-after-read hazards in `v_{\text{store}}`).
4. $\mathcal{E}_{xc}$: **Cross-Contract Interprocedural Dependency** (external call invocation and callback return values).

---

### 1.3 Security Invariants, Sources, and Sinks

We define security within $\mathcal{M}_{EVM}$ by partitioning nodes into three critical sets:

1. **Security Sources ($\mathcal{S}_{src} \subset \mathbf{U} \cup \mathbf{V}$):**
   Nodes representing unverified or attacker-controlled inputs:
   $$\mathcal{S}_{src} = \{u_{\text{caller}}, u_{\text{val}}, u_{\text{data}}, u_{\text{oracle}}\}$$

2. **Security Sinks ($\mathcal{S}_{snk} \subset \mathbf{V}$):**
   State-modifying operations or asset transfers where security invariants must hold:
   * $\text{Sink}_{\text{transfer}}$: Opcode `CALL` / `TRANSFER` with non-zero value.
   * $\text{Sink}_{\text{storage}}$: Opcode `SSTORE` altering critical state variables (e.g., `owner`, `balances`, `allowance`).
   * $\text{Sink}_{\text{destruct}}$: Opcode `SELFDESTRUCT`.
   * $\text{Sink}_{\text{delegate}}$: Opcode `DELEGATECALL` executing code in caller's storage context.

3. **Causal Security Invariant:**
   A contract is provably secure with respect to invariant $\Phi$ if and only if all causal paths $\pi = \langle s, \dots, t \rangle$ from any $s \in \mathcal{S}_{src}$ to $t \in \mathcal{S}_{snk}$ satisfy the guard condition:
   $$\forall \pi \in \text{Paths}(s, t), \quad \mathcal{M}_{EVM} \models \text{Guard}(\pi)$$

---

## 2. Pearl's Causal Interventions and Counterfactuals

To provide explainability and actionable fixes rather than black-box probabilities, we adopt Pearl’s $do(\cdot)$ calculus and counterfactual reasoning.

### 2.1 The $do(\cdot)$ Intervention Operator

An intervention on an endogenous variable $X \subset \mathbf{V}$ setting it to value $x$, denoted $do(X = x)$, produces a sub-model $\mathcal{M}_{X=x}$:
$$\mathcal{M}_{X=x} = \langle \mathbf{U}, \mathbf{V}, \mathcal{F}_{X=x}, P(\mathbf{U}) \rangle$$
Where $\mathcal{F}_{X=x}$ replaces the structural equation $f_X$ with the constant assignment $X = x$, effectively cutting all incoming edges into $X$ in the causal DAG $\mathcal{G}$:
$$\mathbf{PA}_X \leftarrow \emptyset$$

**Code-Level Interpretation:**
* $do(\text{Guard} = \text{True})$: Inserting `require(msg.sender == owner)`.
* $do(\text{Order} = \text{CEI})$: Enforcing the Checks-Effects-Interactions pattern (moving `SSTORE` ahead of external `CALL`).
* $do(\text{Lock} = \text{Active})$: Applying a non-reentrant mutex guard.

### 2.2 Counterfactual Query for Exploitability

Let $Y \in \{0, 1\}$ be the binary indicator of security violation (e.g., unauthorized balance drain). Given an observed transaction execution where exploit $Y = 1$ occurred under factual conditions $\mathbf{U} = \mathbf{u}$ and code state $X = x$, the counterfactual is defined as:
$$Y_{X \leftarrow x'}(\mathbf{u}) = \left[ \mathcal{M}_{X=x'}, \mathbf{u} \models (Y = 0) \right]$$

**Interpretation:**
If intervening on $X$ counterfactually flips $Y$ from $1$ to $0$, $X$ is proven to be the **causal root cause** of the vulnerability.

---

## 3. Formal Threat Model & Adversarial Mutation Taxonomy

We classify adversarial perturbations $\mathcal{T}$ applied by adversaries attempting to deceive neural vulnerability detectors into two distinct regimes:

```
                                  Adversarial Perturbations
                                             │
                   ┌─────────────────────────┴─────────────────────────┐
                   ▼                                                   ▼
       Syntactic Perturbations                             Semantic / DeFi Perturbations
    (Functionality Invariant)                           (Protocol Compositional)
   ├── Variable Renaming (T_ren)                       ├── Proxy Redirection (T_prx)
   ├── Opaque Predicate Injection (T_opq)              ├── Read-Only Reentrancy Hooks (T_ror)
   ├── Dead-Code Insertion (T_ded)                     ├── Flash-Loan Wrapper Encasement (T_fsh)
   └── Control-Flow Flattening (T_flt)                 └── Multi-Token Callback Injection (T_clb)
```

### 3.1 Class I: Syntactic Perturbations ($\mathcal{T}_{syn}$)

A code transformation $\mathcal{T}_{syn}: \mathcal{C} \to \mathcal{C}'$ is **Syntactically Perturbative but Semantically Invariant** if:
$$\forall \mathbf{u} \in \mathbf{U}, \quad \text{Eval}(\mathcal{C}, \mathbf{u}) \equiv \text{Eval}(\mathcal{C}', \mathbf{u})$$

1. **Identifier Renaming ($\mathcal{T}_{ren}$):**
   Bijective mapping $\alpha: \text{Identifiers} \to \text{Tokens}$ such that canonical AST semantics are preserved while lexical token embeddings are maximally perturbed.
2. **Opaque Predicate Dead-Code ($\mathcal{T}_{opq}, \mathcal{T}_{ded}$):**
   Insertion of a conditional branch `if (P) { S_dummy }` where $P$ evaluates deterministically to `false` at runtime (e.g., $(x^2 + 1) == 0$ over $\mathbb{R}$ or modular identities over `keccak256`), yet static analyzers without symbolic engines treat $S_{dummy}$ as reachable.
3. **Control-Flow Flattening ($\mathcal{T}_{flt}$):**
   Encapsulating basic blocks inside a synthetic state-machine switch-case loop to obscure hierarchical control-flow structure.

### 3.2 Class II: Advanced DeFi Semantic Perturbations ($\mathcal{T}_{sem}$)

1. **Proxy Indirection ($\mathcal{T}_{prx}$):**
   Decoupling logic from storage via `DELEGATECALL` forwarding (e.g., ERC-1967 Transparent or UUPS proxies), causing intra-contract analyzers to see an empty or benign implementation.
2. **Read-Only Cross-Contract Reentrancy ($\mathcal{T}_{ror}$):**
   Exploiting temporary inconsistent intermediate state during an external `view` invocation on a third-party liquidity pool (e.g., Curve or Uniswap v2 virtual price queries).
3. **Flash-Loan Invariant Distortion ($\mathcal{T}_{fsh}$):**
   Executing state-modifying actions within a single atomic transaction bundle where spot price invariants are manipulated and restored before transaction completion.

---

## 4. Fundamental Theorems for Causal Invariance

### Theorem 1: Representation Invariance under Non-Causal Perturbations
Let $\mathcal{G} = (\mathcal{V}, \mathcal{E})$ be the Causal DAG of contract $\mathcal{C}$. Let $\mathcal{C}' = \mathcal{T}_{ded}(\mathcal{C})$ be the contract mutated by dead-code insertion, inducing augmented graph $\mathcal{G}' = (\mathcal{V} \cup \mathcal{V}_{dummy}, \mathcal{E} \cup \mathcal{E}_{dummy})$.

If $\forall v \in \mathcal{V}_{dummy}$ and $\forall t \in \mathcal{S}_{snk}$, there is no directed path $v \rightsquigarrow t$ in $\mathcal{G}'$, then:
$$\text{Slice}(\mathcal{G}', \mathcal{S}_{src}, \mathcal{S}_{snk}) = \text{Slice}(\mathcal{G}, \mathcal{S}_{src}, \mathcal{S}_{snk})$$
and the causal latent embedding $\mathbf{z}(\mathcal{C}')$ is invariant:
$$\mathbf{z}(\mathcal{C}') = \mathbf{z}(\mathcal{C})$$

*Proof:* Follows directly from Pearl's Causal Markov Condition. Because $\mathcal{V}_{dummy}$ is $d$-separated from $\mathcal{S}_{snk}$ given $\mathbf{PA}_{\mathcal{S}_{snk}}$, the conditional distribution $P(\mathcal{S}_{snk} \mid \mathcal{S}_{src})$ remains strictly invariant to the inclusion of $\mathcal{V}_{dummy}$.

### Theorem 2: Soundness of Causal Slicing
Any structural path $\pi$ in $\mathcal{G}$ that does not intersect the active causal cone of $\mathcal{S}_{snk}$ has zero mutual information with the ground-truth vulnerability indicator $Y$:
$$I(\mathcal{V}_{pruned}; Y \mid \text{Slice}(\mathcal{G}, \mathcal{S}_{src}, \mathcal{S}_{snk})) = 0$$
Hence, discarding non-causal nodes yields zero reduction in true vulnerability detection capacity while bounding adversarial perturbation surface to zero for all out-of-slice mutations.
