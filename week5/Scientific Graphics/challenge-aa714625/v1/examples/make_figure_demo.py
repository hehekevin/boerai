"""Example plotting script: returns a matplotlib Figure via make_figure().

Synthetic demo data (expression fold-change), NOT a real experiment.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def make_figure():
    fig, ax = plt.subplots(figsize=(3.35, 2.6))  # 85 mm x 66 mm single column
    conditions = ["Control", "Drug A", "Drug B", "Drug C"]
    means = [1.00, 0.62, 0.41, 0.83]
    errs = [0.08, 0.06, 0.05, 0.07]
    x = np.arange(len(conditions))
    bars = ax.bar(x, means, yerr=errs, capsize=3, linewidth=0.8,
                  color=["#4C72B0", "#DD8452", "#55A868", "#C44E52"],
                  edgecolor="black", error_kw=dict(lw=0.8))
    ax.set_xticks(x)
    ax.set_xticklabels(conditions, fontsize=7)
    ax.set_ylabel("Expression (fold change)", fontsize=8)
    ax.set_xlabel("Condition", fontsize=8)
    ax.set_title("Relative expression after treatment (demo)", fontsize=9)
    ax.axhline(1.0, ls="--", lw=0.6, color="gray")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_linewidth(0.8)
    ax.tick_params(width=0.8, labelsize=7)
    fig.tight_layout()
    return fig
