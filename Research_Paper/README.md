# NeuroCausal-Guard: IEEE Research Paper LaTeX Project (7-Page Conference Format)

This directory contains the complete, publication-ready LaTeX research paper source code, TikZ architecture diagram, evaluation tables, high-resolution publication plots, and BibTeX references for:

> **NeuroCausal-Guard: A Semantics-Invariant Neuro-Symbolic Framework for Adversarially Robust Smart Contract Vulnerability Detection and Exploit Synthesis**
> 
> **Authors:** Omkarraj Chirlekar, P. Rajith, Abhirup Dass, Dr. Saranya A (Supervisor)  
> **Affiliation:** Department of Computer Science and Engineering, Amity School of Engineering and Technology, Amity University Mumbai, Maharashtra, India  
> **Target Venue:** IEEE Conference / Symposium (Strict 7-Page Limit)

---

## 1. Directory Structure

```
Research_Paper/
├── main.tex                                    # Master LaTeX document (IEEEtran conference, 7 pages)
├── references.bib                              # Complete, verified BibTeX bibliography (26 entries)
├── README.md                                   # Compilation, reproducibility & layout guide
├── REVIEW_REPORT.md                            # Comprehensive academic review report
├── sections/                                   # Streamlined modular LaTeX section files
│   ├── abstract.tex                            # Abstract & IEEE Index Terms
│   ├── introduction.tex                        # Introduction & explicit technical contributions
│   ├── problem_statement.tex                   # EVM semantics, SCM, and threat model
│   ├── related_work.tex                        # Compact literature review & comparative analysis
│   ├── methodology.tex                         # Pearl's do-calculus, theorems, and contrastive RGAT
│   ├── system_architecture.tex                 # 5-stage pipeline architecture (includes Fig. 1)
│   ├── experimental_results.tex                # Empirical benchmarks (Tables I, II, III; Figs. 2, 3)
│   ├── discussion.tex                          # Deep analysis of LLM failure modes & threats to validity
│   └── conclusion.tex                          # Summary of contributions & future directions
├── figures/                                    # TikZ vector graphic
│   └── system_architecture.tex                 # End-to-end multi-stage pipeline diagram (Fig. 1)
├── tables/                                     # LaTeX evaluation tables (strictly required)
│   ├── adversarial_robustness_table.tex        # Table I: Robustness across 4 attack regimes
│   ├── llm_fragility_table.tex                 # Table II: GPT-4o, Claude 3.5, DeepSeek vs. Ours
│   └── ablation_study_table.tex                # Table III: 5-stage component ablation breakdown
└── plots/                                      # Required 300 DPI publication plots (PNG)
    ├── fig1_adversarial_robustness_comparison.png # Fig. 2: F1 across 4 regimes
    └── fig6_ablation_component_waterfall.png      # Fig. 3: Component ablation waterfall
```

---

## 2. Selected Figures and Tables (7-Page Budget Allocation)

To strictly conform to the 7-page limit while retaining maximum scientific rigor, we have selected only the strictly necessary visual artifacts:

| Visual Artifact | Role in Paper | File Path |
| :--- | :--- | :--- |
| **Figure 1 (TikZ)** | End-to-end NeuroCausal-Guard 5-stage pipeline | `figures/system_architecture.tex` |
| **Figure 2 (Plot)** | Comparative detection F1 across 4 attack regimes | `plots/fig1_adversarial_robustness_comparison.png` |
| **Figure 3 (Plot)** | Component ablation performance waterfall | `plots/fig6_ablation_component_waterfall.png` |
| **Table I** | Head-to-head metrics: AST-GNN vs. VoteRD vs. Ours | `tables/adversarial_robustness_table.tex` |
| **Table II** | Code Foundation Model (LLM) fragility comparison | `tables/llm_fragility_table.tex` |
| **Table III** | 5-stage architectural ablation breakdown | `tables/ablation_study_table.tex` |

*Note:* Auxiliary plots (radar, ASR curves, latent drift, FPR vs. PoC) and secondary tables have been streamlined, and their exact numerical findings are seamlessly integrated into the text.

---

## 3. Compilation Instructions

The document is formatted using the standard IEEE LaTeX documentclass (`IEEEtran.cls`).

### Compiling on Overleaf:
1. Zip the `Research_Paper/` folder.
2. In [Overleaf](https://www.overleaf.com), click **New Project $\to$ Upload Project**.
3. Set the compiler to **pdfLaTeX** and the main file to **`main.tex`**.
4. Click **Recompile**.

### Compiling Locally (TeX Live / MiKTeX):
```bash
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```
