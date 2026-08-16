"""
XKCD-style line+band variant of the processing-latency figure.

Renders mean processing latency vs point count as a line, with a translucent
min/max band across the 10 runs per point count. Cleaner than the bar+scatter
version for showing the scaling trend.

Run:
    python end-to-end/generators/plots/plot_processing_latency_xkcd_band.py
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
OUT_PATH = ROOT / "plots" / "processing_latency_xkcd_band.png"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal — mean line
C2_TRACK    = "#7332EB"   # vivid violet — trend
C2_BOXCOLOR = "#5A6482"   # slate blue — grid / spines
C2_EMPHTEXT = "#BE1E2D"   # NASA red — band


def main():
    with open(RESULTS_PATH) as f:
        results = json.load(f)

    counts = np.array(results["point_counts"])
    raw_dl = np.array(results["raw_dl"])         # shape (n_pts, n_runs)
    raw_pipe = np.array(results["raw_pipeline"])
    runs = raw_dl + raw_pipe                     # processing per run

    mean = runs.mean(axis=1)
    lo = runs.min(axis=1)
    hi = runs.max(axis=1)

    tick_labels = [str(c) if c % 25 == 0 else "" for c in counts]
    Y_CAP = 1.5

    with plt.xkcd():
        fig, ax = plt.subplots(figsize=(10, 6.19))
        ax.set_axisbelow(True)

        # Min/max band across 10 runs
        ax.fill_between(counts, lo, hi, color=C2_EMPHTEXT, alpha=0.18,
                        linewidth=0, label="Run-to-run range (min–max, n=10)",
                        zorder=2)

        # Mean line
        ax.plot(counts, mean, '-', color=C2_CALCOLOR, linewidth=3.0,
                label="Mean latency", zorder=4)

        # Quadratic trend
        z = np.polyfit(counts, mean, 2)
        x_smooth = np.linspace(counts[0], counts[-1], 200)
        ax.plot(x_smooth, np.polyval(z, x_smooth), '--', color=C2_TRACK,
                linewidth=2.0, alpha=0.7, zorder=5, label="Quadratic trend")

        # Annotate clipped peaks — collapse runs of consecutive clipped
        # points into a single label at the group's max value.
        clipped = hi > Y_CAP
        i = 0
        while i < len(hi):
            if not clipped[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(hi) and clipped[j + 1]:
                j += 1
            # Group spans [i, j]; pick the index of the max value
            seg = hi[i:j + 1]
            k = i + int(np.argmax(seg))
            ax.annotate(f"{round(hi[k])}", (counts[k], Y_CAP),
                        textcoords="offset points", xytext=(0, -4),
                        fontsize=14, fontweight="bold",
                        color=C2_EMPHTEXT, ha="center", va="top")
            i = j + 1

        ax.set_ylim(0, Y_CAP)
        ax.set_xlim(counts[0], counts[-1])
        ax.set_xticks([c for c in counts if c % 25 == 0])
        ax.set_xticklabels([str(c) for c in counts if c % 25 == 0],
                           fontsize=20, fontweight="bold")
        ax.set_xlabel("Point Count (N)", fontsize=22, fontweight="bold")
        ax.set_ylabel("Latency (ms)", fontsize=22, fontweight="bold")
        ax.tick_params(axis="y", labelsize=18)
        ax.set_title("Processing Latency vs Point Density",
                     fontsize=27, fontweight="bold",
                     color=C2_CALCOLOR, pad=12)
        ax.legend(fontsize=16, loc="lower right",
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
