"""
Plot radar configuration tradeoff tables from
  results/# Ranges given desirable configurations.md

Writes:
  plots/best_range_resolution.png   – Table 1: range & velocity vs resolution
  plots/best_range.png              – Table 2: resolution bounds vs max range

Run:
    cd end-to-end && python plot_config_tradeoffs.py
"""

import os
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Paths ─────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).parent / "plots"

# ── Poster C2 palette (matches plot_e2e_accuracy.py) ─────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red


def _poster_style(ax):
    """Apply consistent poster styling to an axis."""
    ax.tick_params(axis="both", labelsize=13)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(fontsize=12, loc="best", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)


# ══════════════════════════════════════════════════════════════════════
# Table 1: Best Range Resolution
# ══════════════════════════════════════════════════════════════════════
def plot_best_range_resolution():
    res   = np.array([0.039, 0.040, 0.041, 0.042, 0.043, 0.044, 0.045, 0.046, 0.047])
    r_min = np.array([9.49, 7.17, 5.78, 4.84, 3.86, 3.38, 2.88, 2.95, 2.41])
    r_max = np.array([15.97, 16.38, 16.79, 17.20, 17.61, 18.02, 17.56, 15.67, 15.04])
    v_max = np.array([2.48, 3.40, 4.30, 5.16, 5.99, 6.79, 7.56, 8.31, 8.68])

    fig, ax1 = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    # ── Range band (min → max) ────────────────────────────────────────
    ax1.fill_between(res * 100, r_min, r_max, alpha=0.15, color=C2_CALCOLOR,
                     label="Range envelope")
    ax1.plot(res * 100, r_max, "o-", color=C2_CALCOLOR, markersize=8,
             linewidth=2.5, label="Max range", zorder=5)
    ax1.plot(res * 100, r_min, "s--", color=C2_CALCOLOR, markersize=6,
             linewidth=1.8, alpha=0.65, label="Min range", zorder=5)

    ax1.set_xlabel("Range Resolution (cm)", fontsize=15, fontweight="bold")
    ax1.set_ylabel("Maximum Range (m)", fontsize=15, fontweight="bold",
                   color=C2_CALCOLOR)
    ax1.tick_params(axis="y", labelcolor=C2_CALCOLOR, labelsize=13)
    ax1.tick_params(axis="x", labelsize=13)
    ax1.set_ylim(0, 22)

    # ── Secondary axis: velocity ──────────────────────────────────────
    ax2 = ax1.twinx()
    ax2.plot(res * 100, v_max, "D-", color=C2_TRACK, markersize=7,
             linewidth=2.5, label="Max radial velocity", zorder=5)
    ax2.set_ylabel("Max Radial Velocity (m/s)", fontsize=15, fontweight="bold",
                   color=C2_TRACK)
    ax2.tick_params(axis="y", labelcolor=C2_TRACK, labelsize=13)
    ax2.set_ylim(0, 11)

    # ── Combined legend ───────────────────────────────────────────────
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, fontsize=11, loc="upper left",
               framealpha=0.9, edgecolor=C2_BOXCOLOR)

    ax1.set_title("Range & Velocity vs Resolution  (IWR6843)",
                  fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)

    # Style spines
    ax1.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax1.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)
    for spine in ax2.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    path = PLOT_DIR / "best_range_resolution.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Plot saved → {path}")


# ══════════════════════════════════════════════════════════════════════
# Table 2: Best Range
# ══════════════════════════════════════════════════════════════════════
def plot_best_range():
    max_range = np.array([5, 10, 15, 20, 25, 30])
    res_max   = np.array([0.098, 0.195, 0.293, 0.391, 0.488, 0.586])

    # ── Cross-reference Table 1 to get true finest resolution ─────────
    # Table 1: at each resolution, the max achievable range
    t1_res   = np.array([0.039, 0.040, 0.041, 0.042, 0.043,
                         0.044, 0.045, 0.046, 0.047])
    t1_r_max = np.array([15.97, 16.38, 16.79, 17.20, 17.61,
                         18.02, 17.56, 15.67, 15.04])
    # Table 2's original finest (fallback for ranges beyond Table 1)
    t2_res_min = np.array([0.047, 0.047, 0.047, 0.049, 0.061, 0.073])

    # For each target range, find the finest resolution whose max range
    # can actually reach it; fall back to Table 2 if none can.
    res_min = np.empty_like(max_range, dtype=float)
    for i, target in enumerate(max_range):
        candidates = t1_res[t1_r_max >= target]
        if len(candidates) > 0:
            res_min[i] = candidates.min()       # finest that reaches target
        else:
            res_min[i] = t2_res_min[i]          # beyond Table 1 coverage

    plt.xkcd()
    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    # ── Shaded feasible band ──────────────────────────────────────────
    ax.fill_between(max_range, res_min * 100, res_max * 100,
                    alpha=0.15, color=C2_TRACK, label="Feasible resolution band")
    ax.plot(max_range, res_max * 100, "o-", color=C2_TRACK, markersize=8,
            linewidth=2.5, label="Coarsest resolution", zorder=5)
    ax.plot(max_range, res_min * 100, "s-", color=C2_CALCOLOR, markersize=8,
            linewidth=2.5, label="Finest resolution", zorder=5)

    # Value labels
    for x, ymin, ymax in zip(max_range, res_min * 100, res_max * 100):
        ax.text(x, ymax + 1.2, f"{ymax:.1f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_TRACK)
        ax.text(x, ymin - 3.5, f"{ymin:.1f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_CALCOLOR)

    ax.set_xlabel("Maximum Range (m)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Range Resolution (cm)", fontsize=15, fontweight="bold")
    ax.set_ylim(-6, 65)
    ax.set_title("Achievable Resolution vs Maximum Range",
                 fontsize=18, fontweight="bold", color=C2_TRACK, pad=12)
    _poster_style(ax)

    plt.tight_layout()
    path = PLOT_DIR / "best_range.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    plt.rcdefaults()  # restore after xkcd
    print(f"  Plot saved → {path}")


# ══════════════════════════════════════════════════════════════════════
# Combined: both tables on shared (resolution, range) axes
# ══════════════════════════════════════════════════════════════════════
def plot_combined_tradeoff():
    # ── Table 1 data (resolution → range bounds) ─────────────────────
    t1_res   = np.array([0.039, 0.040, 0.041, 0.042, 0.043,
                         0.044, 0.045, 0.046, 0.047]) * 100  # cm
    t1_r_min = np.array([9.49, 7.17, 5.78, 4.84, 3.86,
                         3.38, 2.88, 2.95, 2.41])
    t1_r_max = np.array([15.97, 16.38, 16.79, 17.20, 17.61,
                         18.02, 17.56, 15.67, 15.04])

    # ── Table 2 data (range → resolution bounds) ─────────────────────
    t2_range   = np.array([5, 10, 15, 20, 25, 30])
    t2_res_min = np.array([0.047, 0.047, 0.047, 0.049, 0.061, 0.073]) * 100
    t2_res_max = np.array([0.098, 0.195, 0.293, 0.391, 0.488, 0.586]) * 100

    fig, ax = plt.subplots(figsize=(10, 6))
    fig.patch.set_facecolor("white")

    # ── Table 1: range envelope (vertical band at fine resolutions) ──
    ax.fill_betweenx(t1_r_min, t1_res, t1_res, alpha=0)  # dummy for bounds
    ax.fill_between(t1_res, t1_r_min, t1_r_max, alpha=0.12, color=C2_CALCOLOR,
                    label="Range envelope (Table 1)")
    ax.plot(t1_res, t1_r_max, "o-", color=C2_CALCOLOR, markersize=7,
            linewidth=2.5, label="Max achievable range", zorder=5)
    ax.plot(t1_res, t1_r_min, "s--", color=C2_CALCOLOR, markersize=5,
            linewidth=1.8, alpha=0.65, label="Min configurable range", zorder=5)

    # ── Table 2: resolution bounds (horizontal band at each range) ───
    ax.fill_betweenx(t2_range, t2_res_min, t2_res_max, alpha=0.10,
                     color=C2_TRACK, label="Resolution envelope (Table 2)")
    ax.plot(t2_res_min, t2_range, "D-", color=C2_TRACK, markersize=7,
            linewidth=2.5, label="Finest resolution", zorder=5)
    ax.plot(t2_res_max, t2_range, "v--", color=C2_TRACK, markersize=6,
            linewidth=1.8, alpha=0.65, label="Coarsest resolution", zorder=5)

    # ── Annotations ──────────────────────────────────────────────────
    # Mark the sweet spot
    peak_idx = np.argmax(t1_r_max)
    ax.annotate(f"Peak: {t1_r_max[peak_idx]:.0f} m @ {t1_res[peak_idx]:.1f} cm",
                xy=(t1_res[peak_idx], t1_r_max[peak_idx]),
                xytext=(t1_res[peak_idx] + 6, t1_r_max[peak_idx] + 2),
                fontsize=11, fontweight="bold", color=C2_EMPHTEXT,
                arrowprops=dict(arrowstyle="->", color=C2_EMPHTEXT, lw=1.5),
                zorder=10)

    ax.set_xlabel("Range Resolution (cm)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Maximum Range (m)", fontsize=15, fontweight="bold")
    ax.set_xlim(2, 62)
    ax.set_ylim(0, 35)
    ax.set_title("IWR6843 Configuration Feasibility Space",
                 fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)

    ax.legend(fontsize=10, loc="upper left", framealpha=0.9,
              edgecolor=C2_BOXCOLOR, ncol=2)
    ax.grid(True, alpha=0.25, color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    path = PLOT_DIR / "config_feasibility.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Plot saved → {path}")


# ══════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    os.makedirs(PLOT_DIR, exist_ok=True)
    print("Generating config tradeoff plots …")
    plot_best_range_resolution()
    plot_best_range()
    plot_combined_tradeoff()
    print("Done.")
