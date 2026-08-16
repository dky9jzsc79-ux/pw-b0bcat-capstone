"""
CFAR Level vs Point Detections — formal style.

Run:
    cd end-to-end && python generators/plots/plot_cfar_detections.py
"""

import os
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Paths ─────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "formal"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red

# ── Data ──────────────────────────────────────────────────────────────
cfar_level  = np.array([0, 5, 10, 15, 20, 25, 30, 35, 40])
detections  = np.array([88, 51, 45, 42, 32, 29, 3, 3, 0])


def plot_cfar_detections():
    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    bars = ax.bar(cfar_level, detections, width=4, color=C2_CALCOLOR,
                  alpha=0.85, edgecolor="white", linewidth=1.5, zorder=5)

    # Value labels on bars
    for bar in bars:
        h = bar.get_height()
        if h > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.5,
                    str(int(h)), ha="center", va="bottom",
                    fontsize=11, fontweight="bold", color=C2_CALCOLOR)

    # Trendline
    z = np.polyfit(cfar_level, detections, 2)
    x_smooth = np.linspace(cfar_level[0], cfar_level[-1], 200)
    y_smooth = np.polyval(z, x_smooth)
    y_smooth = np.clip(y_smooth, 0, None)
    ax.plot(x_smooth, y_smooth, "-", color=C2_EMPHTEXT, linewidth=2.5,
            alpha=0.5, zorder=6, label="Trend")

    ax.set_xlabel("CFAR Threshold Level (dB)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Detections (Points)", fontsize=15, fontweight="bold")
    ax.set_title("Radar Point Detections vs CFAR Threshold Level",
                 fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)

    ax.set_xticks(cfar_level)
    ax.set_xticklabels(cfar_level, fontsize=13, fontweight="bold")
    ax.tick_params(axis="y", labelsize=12)
    ax.set_ylim(0, max(detections) * 1.15)

    ax.legend(fontsize=12, loc="upper right", framealpha=0.9,
              edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_cfar_detections.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


if __name__ == "__main__":
    os.makedirs(PLOT_DIR, exist_ok=True)
    plot_cfar_detections()
