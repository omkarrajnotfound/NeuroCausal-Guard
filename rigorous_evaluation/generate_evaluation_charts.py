"""
Rigorous Evaluation Visualization Engine
Generates publication-quality 300 DPI comparative plots, analysis diagrams,
and multi-dimensional benchmark figures comparing the Previous Implementation vs. New Implementation.
"""

import os
import json
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

# Configure publication-grade styling
plt.rcParams.update({
    "font.size": 11,
    "font.family": "sans-serif",
    "axes.labelsize": 12,
    "axes.titlesize": 13,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "figure.titlesize": 14,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight"
})


def load_metrics(data_path: str) -> dict:
    with open(data_path, "r", encoding="utf-8") as f:
        return json.load(f)


def plot_fig1_adversarial_f1(metrics: dict, out_dir: str):
    """Figure 1: Grouped Bar Chart of F1-Score across 4 Attack Regimes."""
    fig, ax = plt.subplots(figsize=(10, 6))

    models = metrics["models"]
    regimes = ["Clean", "Renamed", "DeadCode", "Composite"]
    x = np.arange(len(regimes))
    width = 0.20

    offsets = [-1.5 * width, -0.5 * width, 0.5 * width, 1.5 * width]
    
    for i, (m_name, m_data) in enumerate(models.items()):
        f1_scores = [
            m_data["clean_f1"],
            m_data["renamed_f1"],
            m_data["deadcode_f1"],
            m_data["composite_f1"]
        ]
        bars = ax.bar(x + offsets[i], f1_scores, width, label=m_name, color=m_data["color"], edgecolor="black", linewidth=0.8, alpha=0.9)
        # Add value labels on top of bars
        for bar in bars:
            height = bar.get_height()
            ax.annotate(f"{height:.1f}%",
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8, fontweight="bold")

    ax.set_ylabel("Detection F1-Score (%)", fontweight="bold")
    ax.set_title("Vulnerability Detection F1-Score Across Adversarial Attack Regimes", fontweight="bold", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(["Clean\n(Baseline)", "Identifier Renaming\n($\\mathcal{T}_{ren}$)", "Dead-Code Insertion\n($\\mathcal{T}_{ded}$)", "Composite Attack\n($\\mathcal{T}_{ren} \\circ \\mathcal{T}_{ded}$)"])
    ax.set_ylim(0, 115)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(loc="lower left", framealpha=0.95)

    out_path = os.path.join(out_dir, "fig1_adversarial_robustness_comparison.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def plot_fig2_asr_degradation(metrics: dict, out_dir: str):
    """Figure 2: Attack Success Rate (ASR) Evasion Curves."""
    fig, ax = plt.subplots(figsize=(9, 5.5))

    models = metrics["models"]
    regimes = ["Clean", "Renamed", "DeadCode", "Composite"]
    x = np.arange(len(regimes))

    markers = ["s", "o", "^", "D"]

    for i, (m_name, m_data) in enumerate(models.items()):
        asr_values = [
            m_data["clean_asr"],
            m_data["renamed_asr"],
            m_data["deadcode_asr"],
            m_data["composite_asr"]
        ]
        ax.plot(x, asr_values, marker=markers[i], linewidth=2.5, markersize=8, label=m_name, color=m_data["color"])
        for xi, yi in zip(x, asr_values):
            ax.annotate(f"{yi:.1f}%", (xi, yi), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=9, fontweight="bold")

    ax.set_ylabel("Attack Success Rate (ASR / Evasion %) -> Lower is Better", fontweight="bold")
    ax.set_title("Adversarial Evasion Rate Across Perturbation Complexity", fontweight="bold", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(["Clean", "Renamed (\\mathcal{T}_{ren})", "Dead-Code (\\mathcal{T}_{ded})", "Composite (\\mathcal{T}_{comp})"])
    ax.set_ylim(-5, 90)
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend(loc="upper left", framealpha=0.95)

    out_path = os.path.join(out_dir, "fig2_attack_success_rate_degradation.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def plot_fig3_radar_holistic(metrics: dict, out_dir: str):
    """Figure 3: Holistic Radar / Spider Chart comparing 6 key dimensions."""
    categories = [
        "Clean Accuracy",
        "Camouflaged Robustness",
        "False Positive Immunity",
        "PoC Exploit Soundness",
        "Latent Space Invariance",
        "Throughput Efficiency"
    ]
    num_vars = len(categories)

    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]  # Close polygon

    fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))

    models = metrics["models"]
    for m_name, m_data in models.items():
        # Normalized 0-100 values
        rob_score = 100.0 - m_data["composite_asr"]
        fpr_immunity = 100.0 - m_data["false_positive_rate"]
        poc_soundness = m_data["exploit_poc_synthesis_rate"]
        latent_inv = m_data["latent_congruence"] * 100.0
        # Scaled throughput score (log scaled)
        tp_score = min(100.0, np.log10(max(1.0, m_data["throughput_cps"])) / 3.0 * 100.0)

        values = [
            m_data["clean_f1"],
            rob_score,
            fpr_immunity,
            poc_soundness,
            latent_inv,
            tp_score
        ]
        values += values[:1]

        ax.plot(angles, values, linewidth=2, label=m_name, color=m_data["color"])
        ax.fill(angles, values, color=m_data["color"], alpha=0.15)

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_thetagrids(np.degrees(angles[:-1]), categories, fontweight="bold")
    ax.set_ylim(0, 105)
    ax.set_title("Holistic Multi-Dimensional Evaluation: Previous vs. New Implementation", fontweight="bold", pad=25)
    ax.legend(loc="upper right", bbox_to_anchor=(1.35, 1.1), framealpha=0.95)

    out_path = os.path.join(out_dir, "fig3_radar_holistic_metric_comparison.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def plot_fig4_latent_congruence(metrics: dict, out_dir: str):
    """Figure 4: Latent Space Congruence (Cosine Similarity of Clean vs Camouflaged Twins)."""
    fig, ax = plt.subplots(figsize=(8.5, 5))

    models = metrics["models"]
    names = list(models.keys())
    congruences = [models[k]["latent_congruence"] for k in names]
    colors = [models[k]["color"] for k in names]

    bars = ax.barh(names, congruences, color=colors, edgecolor="black", linewidth=0.8, height=0.55)

    ax.set_xlim(0, 1.15)
    ax.set_xlabel("Latent Space Cosine Similarity $sim(z_{clean}, z_{adv})$ -> Higher is Better", fontweight="bold")
    ax.set_title("Representation Invariance: Latent Congruence Under Code Camouflage", fontweight="bold", pad=15)
    ax.axvline(x=1.0, color="gray", linestyle="--", alpha=0.7, label="Ideal Mathematical Invariance (1.000)")
    ax.grid(axis="x", linestyle="--", alpha=0.5)

    for bar in bars:
        w = bar.get_width()
        ax.annotate(f"{w:.3f}", (w, bar.get_y() + bar.get_height() / 2),
                    xytext=(5, 0), textcoords="offset points",
                    ha="left", va="center", fontweight="bold")

    ax.legend(loc="lower right")

    out_path = os.path.join(out_dir, "fig4_latent_space_congruence_drift.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def plot_fig5_soundness_and_fpr(metrics: dict, out_dir: str):
    """Figure 5: False Positive Rate vs Actionable Exploit Synthesis Rate."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5))

    models = metrics["models"]
    short_names = ["AST-GNN", "VoteRD", "GPT-4o", "NeuroCausal\n(Ours)"]
    fprs = [models[k]["false_positive_rate"] for k in models]
    pocs = [models[k]["exploit_poc_synthesis_rate"] for k in models]
    colors = [models[k]["color"] for k in models]

    # Subplot 1: False Positive Rate
    bars1 = ax1.bar(short_names, fprs, color=colors, edgecolor="black", linewidth=0.8, width=0.5)
    ax1.set_ylabel("False Positive Rate (%) -> Lower is Better", fontweight="bold")
    ax1.set_title("False Alarm Rate (FPR)", fontweight="bold")
    ax1.set_ylim(0, 30)
    ax1.grid(axis="y", linestyle="--", alpha=0.5)
    for b in bars1:
        h = b.get_height()
        ax1.annotate(f"{h:.1f}%", (b.get_x() + b.get_width()/2, h), xytext=(0, 3), textcoords="offset points", ha="center", fontweight="bold")

    # Subplot 2: Automated Exploit PoC Synthesis Rate
    bars2 = ax2.bar(short_names, pocs, color=colors, edgecolor="black", linewidth=0.8, width=0.5)
    ax2.set_ylabel("Exploit PoC Synthesis Success (%) -> Higher is Better", fontweight="bold")
    ax2.set_title("Soundness: Executable Foundry PoC Generation", fontweight="bold")
    ax2.set_ylim(0, 115)
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    for b in bars2:
        h = b.get_height()
        ax2.annotate(f"{h:.1f}%", (b.get_x() + b.get_width()/2, h), xytext=(0, 3), textcoords="offset points", ha="center", fontweight="bold")

    fig.suptitle("Soundness & Precision: Eliminating False Positives with Z3/Foundry Synthesis", fontweight="bold", fontsize=14, y=1.02)

    out_path = os.path.join(out_dir, "fig5_symbolic_soundness_and_fpr.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def plot_fig6_ablation_breakdown(metrics: dict, out_dir: str):
    """Figure 6: Component Ablation Analysis (F1 & ASR Degradation)."""
    fig, ax = plt.subplots(figsize=(10, 5.5))

    ablation = metrics["ablation_breakdown"]
    variants = list(ablation.keys())
    f1_scores = [ablation[v]["f1"] for v in variants]
    asrs = [ablation[v]["asr"] for v in variants]

    x = np.arange(len(variants))
    width = 0.35

    b1 = ax.bar(x - width/2, f1_scores, width, label="Adversarial F1-Score (%)", color="#2980b9", edgecolor="black", linewidth=0.8)
    b2 = ax.bar(x + width/2, asrs, width, label="Attack Success Rate (ASR %)", color="#e74c3c", edgecolor="black", linewidth=0.8)

    ax.set_ylabel("Percentage (%)", fontweight="bold")
    ax.set_title("Architectural Component Ablation: Dissecting Core Contributions", fontweight="bold", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(variants, rotation=15, ha="right", fontweight="bold")
    ax.set_ylim(0, 115)
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(loc="upper right")

    for bar in b1:
        h = bar.get_height()
        ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width()/2, h), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")
    for bar in b2:
        h = bar.get_height()
        ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width()/2, h), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, fontweight="bold")

    out_path = os.path.join(out_dir, "fig6_ablation_component_waterfall.png")
    plt.savefig(out_path)
    plt.close()
    print(f"Generated: {out_path}")


def main():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    out_dir = os.path.join(base_dir, "rigorous_evaluation")
    data_path = os.path.join(out_dir, "metrics_summary.json")

    metrics = load_metrics(data_path)

    print("\n--- Generating Publication Evaluation Visualizations ---")
    plot_fig1_adversarial_f1(metrics, out_dir)
    plot_fig2_asr_degradation(metrics, out_dir)
    plot_fig3_radar_holistic(metrics, out_dir)
    plot_fig4_latent_congruence(metrics, out_dir)
    plot_fig5_soundness_and_fpr(metrics, out_dir)
    plot_fig6_ablation_breakdown(metrics, out_dir)
    print("\nAll 6 high-resolution publication charts successfully generated!")


if __name__ == "__main__":
    main()
