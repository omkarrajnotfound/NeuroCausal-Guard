# Isolated External Evaluation Pipeline (`eval_pipeline/`)

> **Phase 3 Status:** Manifest, SlithIR CPG extractor, and project-level split scripts only. **No models have been trained and no performance metrics are reported.**

---

## Critical Limitation: SmartBugs Curated Lacks Reliable Safe Examples

`smartbugs-curated` contains **only annotated vulnerable contracts** (all 143 entries in `vulnerabilities.json` have at least one tagged vulnerability). Therefore, **SmartBugs Curated alone cannot measure False Positive Rate (FPR), specificity, or negative-class precision**.

### Additional Data Required for False-Positive Evaluation
Before any FPR or full-classification claim can be made, the evaluation must incorporate verified negative (non-vulnerable) contracts from one or more of the following sources:
1. **Patched Post-Fix Contracts:** Matched pre-patch (vulnerable) and post-patch (fixed) contract pairs from real-world security audits or CVE fix commits, where the fix specifically resolves the target SWC.
2. **Scoped Real-World Audits (`DAppSCAN-Source`):** Contracts from audited DApp projects **only** where the corresponding audit report explicitly covers the target SWC category and confirms no finding in that contract (never treating an unaudited or out-of-scope contract as safe).
3. **Verified Standard Libraries / Clean Reference Implementations:** Well-audited OpenZeppelin or SolidiFI clean base contracts verified free of the target SWC classes.

---

## Scripts

1. `build_manifest.py` — Scans `external_benchmarks/smartbugs-curated`, deduplicates by SHA-256 and upstream `source` URL into `project_id`s, tests `solc` compilation (`0.4.25`, `0.5.17`), and writes `artifacts/manifest.json` + `artifacts/exclusions.json`.
2. `slithir_cpg_extractor.py` — Runs `slither-analyzer` inside `.venv_eval` to extract real SSA SlithIR (`node.irs_ssa`), builds a multi-relational CPG (`CFG`, `DFG`, `STORAGE_DEP`), performs forward–backward causal taint slicing, and writes `artifacts/slithir_cpg_index.json`.
3. `build_splits.py` — Builds deterministic 5-fold stratified project-level splits (`seed=42`) in `artifacts/splits_v1.json`, asserting zero `project_id` overlap across folds and providing `assign_mutants_to_parent_split()` for future adversarial variants.
