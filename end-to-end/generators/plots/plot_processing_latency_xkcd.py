"""
Render an XKCD-style version of `plots/processing_latency.png`.

Loads the persisted results from `results/e2e_latency.json` (produced by
`TestE2ELatencyScaling.test_e2e_scaling`) and re-draws the processing
latency figure inside a `plt.xkcd()` context, matching the styling of
`plots/total_avg_latency.png`.

Run:
    cd end-to-end && python generators/plots/plot_processing_latency_xkcd.py
"""

import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Paths ─────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_PATH = ROOT / "results" / "e2e_latency.json"
OUT_PATH = ROOT / "plots" / "processing_latency_xkcd.png"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal — processing
C2_TRACK    = "#7332EB"   # vivid violet — trend
C2_BOXCOLOR = "#5A6482"   # slate blue — grid / spines
C2_EMPHTEXT = "#BE1E2D"   # NASA red — scatter points


def main():
    with open(RESULTS_PATH) as f:
        results = json.load(f)

    counts = results["point_counts"]
    dl = np.array(results["dl_ms"])
    pipe = np.array(results["pipeline_ms"])
    raw_dl = results["raw_dl"]
    raw_pipe = results["raw_pipeline"]

    x = np.arange(len(counts))
    w = 0.65
    n_runs = len(raw_dl[0])
    tick_labels = [str(c) if c % 25 == 0 else "" for c in counts]
    processing = dl + pipe
    PROC_CAP = 1.5

    with plt.xkcd():
        fig, ax = plt.subplots(figsize=(10, 6.19))
        ax.set_axisbelow(True)

        # Mean bars
        ax.bar(x, processing, w, color=C2_CALCOLOR, alpha=0.85,
               edgecolor=C2_CALCOLOR, linewidth=0.5, label="Mean", zorder=2)

        # Per-run scatter + connecting lines, with outlier annotations
        # (show a single representative run for clarity)
        max_clipped = {}
        for r in range(1):
            run_vals = [raw_dl[i][r] + raw_pipe[i][r]
                        for i in range(len(counts))]
            ax.plot(x, run_vals, '-', color=C2_EMPHTEXT, alpha=0.5,
                    linewidth=1.4, zorder=4, clip_on=True)
            ax.scatter(x, run_vals, s=30, color=C2_EMPHTEXT, alpha=0.85,
                       zorder=5, linewidths=0.8, edgecolors="white",
                       clip_on=True,
                       label="Single run (1 of 10)" if r == 0 else None)
            for i, v in enumerate(run_vals):
                if v > PROC_CAP:
                    if i not in max_clipped or v > max_clipped[i]:
                        max_clipped[i] = v
        for i, v in max_clipped.items():
            ax.annotate(f"{round(v)}", (x[i], PROC_CAP),
                        textcoords="offset points", xytext=(0, -4),
                        fontsize=14, fontweight="bold",
                        color=C2_EMPHTEXT, ha="center", va="top")

        # Quadratic trend line
        z = np.polyfit(x, processing, 2)
        x_smooth = np.linspace(x[0], x[-1], 200)
        ax.plot(x_smooth, np.polyval(z, x_smooth), '-', color=C2_TRACK,
                linewidth=2.5, alpha=0.5, zorder=6, label="Trend")

        ax.set_ylim(0, PROC_CAP)
        ax.set_title("Processing Latency vs Point Density",
                     fontsize=27, fontweight="bold",
                     color=C2_CALCOLOR, pad=12)
        ax.set_xticks(x)
        ax.set_xticklabels(tick_labels, fontsize=20, fontweight="bold")
        ax.set_xlabel("Point Count (N)", fontsize=22, fontweight="bold")
        ax.set_ylabel("Latency (ms)", fontsize=22, fontweight="bold")
        ax.tick_params(axis="y", labelsize=18)
        ax.legend(fontsize=18, loc="upper left",
                  framealpha=0.9, edgecolor=C2_BOXCOLOR)
        ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8,
                zorder=0)
        for spine in ax.spines.values():
            spine.set_color(C2_BOXCOLOR)
            spine.set_linewidth(1.5)

        plt.tight_layout()
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(OUT_PATH, dpi=200, bbox_inches="tight")
        plt.close(fig)

    print(f"Plot saved → {OUT_PATH}")


if __name__ == "__main__":
    main()
