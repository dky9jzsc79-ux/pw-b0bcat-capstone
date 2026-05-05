"""
Plot photon-to-neuron latency results (camera-measured end-to-end delay).

Data source: 240 fps high-speed camera recording of object movement → bbox response.
Latency = avg_frame_count / 240 fps.

Generates 5 plot variants:
  1. Grouped bars — latency by distance (calibrated only)
  2. Grouped bars — calibrated vs uncalibrated at 2 m
  3. Heatmap — all 6 conditions
  4. Horizontal dot/lollipop — all 6 conditions
  5. Interaction line plot — distance × config (calibrated only)

Run:
    cd end-to-end && python generators/plots/plot_photon_to_neuron.py
"""

import os
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
from matplotlib.colors import LinearSegmentedColormap

# ── Paths ─────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red

# Custom C2 colormap: light teal (low) → light violet (mid) → light red (high)
C2_CMAP = LinearSegmentedColormap.from_list(
    "c2_latency", ["#7DD4E8", "#B08CF5", "#E07A83"]
)

# ── Raw data ──────────────────────────────────────────────────────────
# (config, calibrated, distance_m, avg_frame_count_at_240fps)
RAW = [
    ("high noise filtering", False, 2, 15.5),
    ("high noise filtering", True,  2,  9.0),
    ("high noise filtering", True,  4, 17.0),
    ("less noise filtering", False, 2, 22.0),
    ("less noise filtering", True,  2, 21.0),
    ("less noise filtering", True,  4, 32.0),
]

FPS = 240  # camera frame rate

def _to_ms(frame_count):
    return frame_count / FPS * 1000

def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=11)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.2)

CONFIG_COLORS = {
    "high noise filtering": C2_TRACK,
    "less noise filtering": C2_EMPHTEXT,
}
CONFIG_FRIENDLY = {
    "high noise filtering": "High\nNoise Filtering\nConfig",
    "less noise filtering": "Less\nNoise Filtering\nConfig",
}


# ── Plot 1: Grouped bars — latency by distance (calibrated only) ─────
def plot_1_latency_by_distance():
    cal_rows = [(c, d, f) for c, cal, d, f in RAW if cal]
    configs = list(dict.fromkeys(c for c, _, _ in cal_rows))
    distances = sorted(set(d for _, d, _ in cal_rows))

    x = np.arange(len(distances))
    w = 0.32
    fig, ax = plt.subplots(figsize=(7, 5))

    for i, cfg in enumerate(configs):
        vals = [_to_ms(f) for c, d, f in cal_rows if c == cfg]
        offset = (i - (len(configs) - 1) / 2) * w
        bars = ax.bar(x + offset, vals, w, color=CONFIG_COLORS[cfg],
                      alpha=0.88, label=CONFIG_FRIENDLY[cfg])
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 1.5,
                    f"{v:.0f} ms", ha="center", va="bottom",
                    fontsize=10, fontweight="bold", color=CONFIG_COLORS[cfg])

    ax.set_xticks(x)
    ax.set_xticklabels([f"{d} m" for d in distances], fontsize=13, fontweight="bold")
    ax.set_xlabel("Distance", fontsize=13, fontweight="bold")
    ax.set_ylabel("End-to-End Latency (ms)", fontsize=13, fontweight="bold")
    ax.set_title("Motion-to-Photon Latency by Distance\n(Calibrated)",
                 fontsize=15, fontweight="bold", color=C2_TRACK, pad=10)
    ax.set_ylim(0, max(_to_ms(f) for _, _, f in cal_rows) * 1.3)
    ax.legend(fontsize=11, loc="upper left", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    _style_ax(ax)

    fig.tight_layout()
    out = PLOT_DIR / "p2n_1_latency_by_distance.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved {out}")


# ── Plot 2: Grouped bars — calibrated vs uncalibrated at 2 m ─────────
def plot_2_calibration_effect():
    rows_2m = [(c, cal, f) for c, cal, d, f in RAW if d == 2]
    configs = list(dict.fromkeys(c for c, _, _ in rows_2m))

    x = np.arange(len(configs))
    w = 0.32
    fig, ax = plt.subplots(figsize=(7, 5))

    cal_labels = {False: "Uncalibrated", True: "Calibrated"}
    cal_colors = {False: C2_BOXCOLOR, True: C2_CALCOLOR}

    for i, cal_state in enumerate([False, True]):
        vals = [_to_ms(f) for c, cal, f in rows_2m if cal == cal_state]
        offset = (i - 0.5) * w
        bars = ax.bar(x + offset, vals, w, color=cal_colors[cal_state],
                      alpha=0.88, label=cal_labels[cal_state])
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 1.5,
                    f"{v:.0f} ms", ha="center", va="bottom",
                    fontsize=10, fontweight="bold", color=cal_colors[cal_state])

    ax.set_xticks(x)
    ax.set_xticklabels([CONFIG_FRIENDLY[c] for c in configs],
                       fontsize=12, fontweight="bold")
    ax.set_xlabel("Sensor Configuration", fontsize=13, fontweight="bold")
    ax.set_ylabel("End-to-End Latency (ms)", fontsize=13, fontweight="bold")
    ax.set_title("Calibration Effect on Latency (2 m)",
                 fontsize=15, fontweight="bold", color=C2_CALCOLOR, pad=10)
    ax.set_ylim(0, max(_to_ms(f) for _, _, f in rows_2m) * 1.3)
    ax.legend(fontsize=11, loc="upper left", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    _style_ax(ax)

    fig.tight_layout()
    out = PLOT_DIR / "p2n_2_calibration_effect.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved {out}")


# ── Plot 3: Heatmap — all 6 conditions ───────────────────────────────
def plot_3_heatmap():
    configs = ["high noise filtering", "less noise filtering"]
    conditions = [
        ("Uncalibrated\n2 m",  False, 2),
        ("Calibrated\n2 m",    True,  2),
        ("Calibrated\n4 m",    True,  4),
    ]

    data = np.zeros((len(configs), len(conditions)))
    for i, cfg in enumerate(configs):
        for j, (_, cal, d) in enumerate(conditions):
            match = [_to_ms(f) for c, ca, di, f in RAW if c == cfg and ca == cal and di == d]
            data[i, j] = match[0] if match else np.nan

    plt.xkcd()
    fig, ax = plt.subplots(figsize=(10, 5.63))
    im = ax.imshow(data, cmap=C2_CMAP, aspect="auto",
                   vmin=np.nanmin(data), vmax=np.nanmax(data))

    ax.set_xticks(range(len(conditions)))
    ax.set_xticklabels([c[0] for c in conditions], fontsize=18, fontweight="bold")
    ax.set_yticks(range(len(configs)))
    ax.set_yticklabels([CONFIG_FRIENDLY[c] for c in configs],
                       fontsize=18, fontweight="bold")

    # Draw cell outlines for definition
    for i in range(len(configs)):
        for j in range(len(conditions)):
            rect = plt.Rectangle((j - 0.5, i - 0.5), 1, 1,
                                 linewidth=1, edgecolor="black",
                                 facecolor="none", zorder=2)
            ax.add_patch(rect)

    # Annotate cells with dark text + white outline for readability
    for i in range(len(configs)):
        for j in range(len(conditions)):
            v = data[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.0f} ms", ha="center", va="center",
                        fontsize=22, fontweight="bold", color="white",
                        path_effects=[
                            pe.withStroke(linewidth=3, foreground="black")
                        ])

    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("Latency (ms)", fontsize=18, fontweight="bold")

    ax.set_title("Motion-to-Photon Latency",
                 fontsize=22, fontweight="bold", color=C2_TRACK, pad=10)

    fig.tight_layout()
    out = PLOT_DIR / "p2n_3_heatmap.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    plt.rcdefaults()  # restore after xkcd
    print(f"  Saved {out}")


# ── Plot 4: Horizontal lollipop — all 6 conditions ───────────────────
def plot_4_lollipop():
    labels = []
    latencies = []
    colors = []
    for cfg, cal, d, f in RAW:
        cal_str = "Cal" if cal else "Uncal"
        labels.append(f"{CONFIG_FRIENDLY[cfg]}  |  {cal_str}  |  {d} m")
        latencies.append(_to_ms(f))
        colors.append(CONFIG_COLORS[cfg])

    # Sort by latency
    order = np.argsort(latencies)
    labels = [labels[i] for i in order]
    latencies = [latencies[i] for i in order]
    colors = [colors[i] for i in order]

    y = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(9, 5))

    ax.hlines(y, 0, latencies, color=colors, linewidth=2.5, alpha=0.7)
    ax.scatter(latencies, y, color=colors, s=120, zorder=5, edgecolors="white", linewidth=1.2)

    for i, v in enumerate(latencies):
        ax.text(v + 2, i, f"{v:.0f} ms", va="center", fontsize=10,
                fontweight="bold", color=colors[i])

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=10)
    ax.set_xlabel("End-to-End Latency (ms)", fontsize=13, fontweight="bold")
    ax.set_title("Motion-to-Photon Latency",
                 fontsize=15, fontweight="bold", color=C2_TRACK, pad=10)
    ax.set_xlim(0, max(latencies) * 1.25)
    _style_ax(ax)
    ax.grid(True, alpha=0.25, axis="x", color=C2_BOXCOLOR, linewidth=0.8)

    fig.tight_layout()
    out = PLOT_DIR / "p2n_4_lollipop.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved {out}")


# ── Plot 5: Interaction line plot — distance × config (cal only) ──────
def plot_5_interaction_lines():
    cal_rows = [(c, d, f) for c, cal, d, f in RAW if cal]
    configs = list(dict.fromkeys(c for c, _, _ in cal_rows))
    distances = sorted(set(d for _, d, _ in cal_rows))

    fig, ax = plt.subplots(figsize=(7, 5))

    for cfg in configs:
        vals = [_to_ms(f) for c, d, f in cal_rows if c == cfg]
        dists = [d for c, d, _ in cal_rows if c == cfg]
        ax.plot(dists, vals, "o-", color=CONFIG_COLORS[cfg],
                linewidth=2.5, markersize=10, label=CONFIG_FRIENDLY[cfg],
                markeredgecolor="white", markeredgewidth=1.5)
        for d, v in zip(dists, vals):
            ax.text(d + 0.08, v + 2, f"{v:.0f} ms", fontsize=10,
                    fontweight="bold", color=CONFIG_COLORS[cfg])

    ax.set_xticks(distances)
    ax.set_xticklabels([f"{d} m" for d in distances], fontsize=13, fontweight="bold")
    ax.set_xlabel("Distance", fontsize=13, fontweight="bold")
    ax.set_ylabel("End-to-End Latency (ms)", fontsize=13, fontweight="bold")
    ax.set_title("Motion-to-Photon Latency vs Distance\n(Calibrated)",
                 fontsize=15, fontweight="bold", color=C2_TRACK, pad=10)
    ax.set_ylim(0, max(_to_ms(f) for _, _, f in cal_rows) * 1.35)
    ax.set_xlim(1.5, 4.5)
    ax.legend(fontsize=11, loc="upper left", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    _style_ax(ax)

    fig.tight_layout()
    out = PLOT_DIR / "p2n_5_interaction_lines.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved {out}")


# ── Main ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating photon-to-neuron latency plots...")
    plot_1_latency_by_distance()
    plot_2_calibration_effect()
    plot_3_heatmap()
    plot_4_lollipop()
    plot_5_interaction_lines()
    print("Done.")
