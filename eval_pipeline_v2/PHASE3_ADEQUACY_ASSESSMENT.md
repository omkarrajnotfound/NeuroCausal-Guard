# Phase 3: Dataset Adequacy Assessment & Scope Decision (`eval_pipeline_v2/`)

**Date:** 2026-12-11
**Decision:** **DO NOT TRAIN OR REPORT SUPERVISED BINARY / GLOBAL-FPR METRICS** on the current dataset. Narrow the empirical evaluation to **three questions genuinely supported by the verified v2 data**.

---

## 1. Quantitative Adequacy Check (`manifest_v2.json` & `swc_pair_review_v2.json`)

After clustering exact duplicates, normalized code hashes, SWC pairs, and near-duplicates ($J \ge 0.70$), **200** compiled contracts group into **100 independent `project_id`s** (`splits_v2.json`, 0 cross-fold pairs with $J \ge 0.70$).

### Independent Positive Projects vs. Valid Target-SWC Patched Negatives
| Category | Positive Contracts | Independent Projects | SWC-Patched Pairs (Total) | Clean Security-Scope SWC-Patched* |
| :--- | :---: | :---: | :---: | :---: |
| `unchecked_low_level_calls` | 52 | 28 | 0 | 0 |
| `reentrancy` | 33 | 11 | 2 | 2 |
| `access_control` | 23 | 14 | 6 | 4 |
| `arithmetic` | 21 | 10 | 6 | 6 |
| `bad_randomness` | 10 | 8 | 2 | 1 |
| `denial_of_service` | 6 | 5 | 0 | 0 |
| `time_manipulation` | 5 | 5 | 0 | 0 |
| `front_running` | 4 | 4 | 0 | 0 |
| `short_addresses` | 1 | 1 | 0 | 0 |
| `other` | 16 | 15 | 13 | 1 |

*\*Clean Security-Scope SWC-Patched = pair is in core EVM exploit scope (`SECURITY_SCOPE_SWCS`) AND the `*_fixed.sol` file has zero secondary Slither findings.*

---

## 2. Why Supervised Binary ("Vulnerable vs. Safe") Training Fails Adequacy

1. **Insufficient Negative Examples:** Only **14** clean, security-scope SWC-patched contracts exist across the entire dataset (**2** for reentrancy, **0** for unchecked low-level calls, **1** for bad randomness). Splitting 2–6 negatives across 5 folds cannot support stable multi-layer RGAT training or FPR estimation.
2. **100% Source-Dataset Confounding:** `100%` of SmartBugs Curated contracts are positive (`is_vulnerable=1`), while `100%` of patched contracts come from `SWC-registry`. Any supervised classifier can exploit dataset/template artifacts rather than causal security semantics.
3. **Partial-Fix Label Noise:** `12` of `29` SWC `*_fixed.sol` files are non-security pragma/code-hygiene examples (`SWC-103`, `110`, `111`, `117`, `123`, `126`, `131`, `135`, `136`) and several retain unrelated vulnerabilities (`crypto_roulette_fixed.sol`, `proxy_fixed.sol`, `odd_even_fixed.sol`).
4. **No Behavioral Mutation Verification:** Without Foundry (`forge`), syntactic mutations cannot be verified behaviorally, precluding valid adversarial robustness or contrastive invariance claims.

---

## 3. Supported Narrowed Research Questions (Executed in Phase 4)

Rather than training a classifier on inadequate negative labels, we narrow the study to **one clear central contribution**: *auditing whether compiler-backed SlithIR causal taint slicing preserves ground-truth vulnerable paths and distinguishes target-SWC patches*:

1. **RQ1 — Vulnerable-Line Retention & Slice Compression (SmartBugs Curated):** Across all SlithIR-extracted SmartBugs Curated contracts with annotated `vulnerable_lines`, map every SlithIR node to its Solidity source lines (`node.source_mapping.lines`) and measure: (a) fraction of annotated vulnerable lines retained inside `Fwd(S_src) & Bwd(S_snk)`, (b) node/edge compression ratio, and (c) fallback rates (`bwd_only` / `full_graph`), reported both per-contract and per-independent-`project_id` cluster.
2. **RQ2 — Target-SWC Patch Structural Sensitivity (SWC-Registry, 29 Pairs):** Measure whether causal taint slicing produces structurally distinct T-CPGs between `vuln.sol` and `vuln_fixed.sol` (`graph_changed`), and whether `Slither_Static` detectors flip from triggered on `vuln` to untriggered on `fixed` for the target SWC.
3. **RQ3 — Project-Clustered Recall of Slither (`0.11.6`):** Report Slither's per-category recall on SmartBugs Curated weighted both per-contract and per-independent-`project_id` cluster (with 1,000-resample cluster bootstrap 95% CIs) to quantify how duplicate clones affect naive recall.

---

## 4. External Data Needed Before Future Supervised GNN Training

To validly train and test supervised GNN classifiers and report FPR in future work, the dataset requires:
- **Audited Pre-/Post-Patch Real-World Pairs:** e.g., **DAppSCAN** (`DAppSCAN-source`) restricted strictly to contracts whose PDF audit reports explicitly verify both the presence of a target SWC pre-fix and its confirmed remediation post-fix (or confirmed absence in-scope), never assuming unflagged contracts are safe.
- **Foundry (`forge`) Differential Test Suite:** Automated execution tests verifying behavioral equivalence of syntactic mutations before using them in InfoNCE contrastive training or ASR evaluation.
