"""
Generate formal (non-XKCD) versions of the four poster performance figures.

Reads the same data sources as the poster plots but renders with standard
Matplotlib formatting. Outputs are saved to plots/formal/.

Category 1 — Latency:
  formal_total_avg_latency.png       (processing latency vs point density)
  formal_p2n_heatmap.png             (motion-to-photon latency heatmap)

Category 2 — Sensor Characterization:
  formal_position_accuracy.png       (ranging error vs distance)
  formal_best_range.png              (achievable resolution vs max range)

Run:
    cd end-to-end && python generators/plots/generate_formal_figures.py
"""

import json
import os
from collections import defaultdict
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch
import matplotlib.patheffects as pe

# ── Paths ─────────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = SCRIPT_DIR / "results"
PLOT_DIR = SCRIPT_DIR / "plots" / "formal"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red

C2_CMAP = LinearSegmentedColormap.from_list(
    "c2_latency", ["#7DD4E8", "#B08CF5", "#E07A83"]
)


def _style_ax(ax):
    """Apply consistent formal styling to an axis."""
    ax.tick_params(axis="both", labelsize=11)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(fontsize=10, loc="best", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.2)


# ══════════════════════════════════════════════════════════════════════
# Category 1 — Latency
# ══════════════════════════════════════════════════════════════════════

def plot_formal_total_avg_latency():
    """Processing latency vs point density (formal version of total_avg_latency)."""
    path = RESULTS_DIR / "e2e_latency.json"
    if not path.exists():
        print(f"  SKIP: {path} not found. Run test_e2e_latency.py first.")
        return

    with open(path) as f:
        results = json.load(f)

    counts = results["point_counts"]
    dl = np.array(results["dl_ms"])
    pipe = np.array(results["pipeline_ms"])
    rend = np.array(results["render_ms"])
    raw_dl = results["raw_dl"]
    raw_pipe = results["raw_pipeline"]
    raw_rend = results["raw_render"]

    x = np.arange(len(counts))
    w = 0.65
    n_runs = len(raw_dl[0])
    tick_labels = [str(c) if c % 25 == 0 else "" for c in counts]

    processing = dl + pipe
    total = processing + rend

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    half = w / 2
    ax.bar(x - half, processing, half, color=C2_CALCOLOR, alpha=0.85,
           label="Pipeline")
    ax.bar(x + half, rend, half, color=C2_TRACK, alpha=0.75,
           label="Rendering")

    # Trendline on combined total
    z_t = np.polyfit(x, total, 2)
    if z_t[0] < 0:
        z_t = np.polyfit(x, total, 1)
    x_smooth = np.linspace(x[0], x[-1], 200)
    ax.plot(x_smooth, np.polyval(z_t, x_smooth), '-', color=C2_EMPHTEXT,
            linewidth=2.5, alpha=0.5, zorder=6, label="Trend (total)")

    ax.set_xticks(x)
    ax.set_xticklabels(tick_labels, fontsize=13, fontweight="bold")
    ax.set_xlabel("Point Count (N)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Latency (ms)", fontsize=15, fontweight="bold")
    ax.set_title("Raspberry Pi Processing Latency vs Point Density",
                 fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)
    ax.tick_params(axis="y", labelsize=12)
    ax.legend(fontsize=12, loc="right", bbox_to_anchor=(1.0, 0.35),
              framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_total_avg_latency.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


def plot_formal_p2n_heatmap():
    """Motion-to-photon latency heatmap (formal version of p2n_3_heatmap)."""
    RAW = [
        ("high noise filtering", False, 2, 15.5),
        ("high noise filtering", True,  2,  9.0),
        ("high noise filtering", True,  4, 17.0),
        ("less noise filtering", False, 2, 22.0),
        ("less noise filtering", True,  2, 21.0),
        ("less noise filtering", True,  4, 32.0),
    ]
    FPS = 240

    def _to_ms(fc):
        return fc / FPS * 1000

    configs = ["high noise filtering", "less noise filtering"]
    friendly = {
        "high noise filtering": "High Noise Filtering",
        "less noise filtering": "Less Noise Filtering",
    }
    conditions = [
        ("Uncalibrated\n2 m",  False, 2),
        ("Calibrated\n2 m",    True,  2),
        ("Calibrated\n4 m",    True,  4),
    ]

    data = np.zeros((len(configs), len(conditions)))
    for i, cfg in enumerate(configs):
        for j, (_, cal, d) in enumerate(conditions):
            match = [_to_ms(f) for c, ca, di, f in RAW
                     if c == cfg and ca == cal and di == d]
            data[i, j] = match[0] if match else np.nan

    fig, ax = plt.subplots(figsize=(10, 5))
    fig.patch.set_facecolor("white")
    im = ax.imshow(data, cmap=C2_CMAP, aspect="auto",
                   vmin=np.nanmin(data), vmax=np.nanmax(data))

    ax.set_xticks(range(len(conditions)))
    ax.set_xticklabels([c[0] for c in conditions], fontsize=12, fontweight="bold")
    ax.set_yticks(range(len(configs)))
    ax.set_yticklabels([friendly[c] for c in configs],
                       fontsize=12, fontweight="bold")

    for i in range(len(configs)):
        for j in range(len(conditions)):
            rect = plt.Rectangle((j - 0.5, i - 0.5), 1, 1,
                                 linewidth=1, edgecolor="black",
                                 facecolor="none", zorder=2)
            ax.add_patch(rect)

    for i in range(len(configs)):
        for j in range(len(conditions)):
            v = data[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.0f} ms", ha="center", va="center",
                        fontsize=15, fontweight="bold", color="white",
                        path_effects=[
                            pe.withStroke(linewidth=3, foreground="black")
                        ])

    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("Latency (ms)", fontsize=12, fontweight="bold")

    ax.set_title("Motion-to-Photon Latency",
                 fontsize=15, fontweight="bold", color=C2_TRACK, pad=10)

    fig.tight_layout()
    out = PLOT_DIR / "formal_p2n_heatmap.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


# ══════════════════════════════════════════════════════════════════════
# Category 2 — Sensor Characterization
# ══════════════════════════════════════════════════════════════════════

def plot_formal_position_accuracy():
    """Ranging error vs distance (formal version of position_accuracy_vs_range)."""
    path = RESULTS_DIR / "e2e_accuracy.json"
    if not path.exists():
        print(f"  SKIP: {path} not found. Run test_e2e_accuracy.py first.")
        return

    with open(path) as f:
        results = json.load(f)

    trials = results["trials"]
    if not trials:
        return

    records = []
    for t in trials:
        cfg = t["config_label"].split("/")[-1].replace(".cfg", "")
        gt = t["ground_truth"][0]
        if not t["matches"]:
            continue
        dims = sorted(gt.get("physical_dimensions_m", [0, 0, 0]), reverse=True)
        largest_face = dims[0] * dims[1] if len(dims) >= 2 else 0
        records.append({
            "cfg": cfg,
            "dist": gt["approx_distance_m"],
            "error": t["matches"][0]["distance_error_m"],
            "face_m2": largest_face,
        })
    if not records:
        return

    configs = sorted({r["cfg"] for r in records})
    palette = [C2_CALCOLOR, C2_TRACK, C2_EMPHTEXT]
    cmap = {c: palette[i % len(palette)] for i, c in enumerate(configs)}
    friendly = {
        "high_res_med_noise": "High Resolution Sensor Config",
        "high_res_med_noise_high_range": "Medium Noise Sensor Config",
        "New30m": "High Range Sensor Config",
    }

    grouped = defaultdict(lambda: {"errors": [], "faces": []})
    for r in records:
        key = (r["cfg"], r["dist"])
        grouped[key]["errors"].append(r["error"])
        grouped[key]["faces"].append(r["face_m2"])
    deduped = []
    for (cfg, dist), v in grouped.items():
        deduped.append({"cfg": cfg, "dist": dist,
                        "error": np.mean(v["errors"]),
                        "face_m2": min(v["faces"])})

    min_face_by_cfg = defaultdict(lambda: float("inf"))
    for r in records:
        min_face_by_cfg[r["cfg"]] = min(min_face_by_cfg[r["cfg"]], r["face_m2"])

    deduped.sort(key=lambda r: r["dist"])

    fig, ax = plt.subplots(figsize=(10, 5))
    fig.patch.set_facecolor("white")

    y_labels = [f"{r['dist']} m" for r in deduped]
    y_pos = np.arange(len(deduped))
    errors = [r["error"] for r in deduped]
    colors = [cmap[r["cfg"]] for r in deduped]

    bars = ax.barh(y_pos, errors, height=0.6, color=colors, alpha=0.85,
                   edgecolor="white", linewidth=1.5, zorder=5)

    for i, (bar, r) in enumerate(zip(bars, deduped)):
        w = bar.get_width()
        ax.text(w + 0.04, bar.get_y() + bar.get_height() / 2,
                f"{r['error']:.2f} m", va="center", ha="left",
                fontsize=12, fontweight="bold", color=colors[i])

    ax.set_yticks(y_pos)
    ax.set_yticklabels(y_labels, fontsize=14, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlabel("Ranging Error (m)", fontsize=15, fontweight="bold")
    ax.set_title("Average Ranging Error vs Distance",
                 fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)
    ax.set_xlim(0, max(errors) * 1.25)
    ax.tick_params(axis="x", labelsize=13)

    legend_handles = []
    for cfg in configs:
        face = min_face_by_cfg[cfg]
        legend_handles.append(
            Patch(facecolor=cmap[cfg], edgecolor="white", alpha=0.85,
                  label=f"{friendly.get(cfg, cfg)}  (min detected: {face:.2f} m²)"))
    ax.legend(handles=legend_handles, fontsize=11, loc="upper right",
              framealpha=0.9, edgecolor=C2_BOXCOLOR)

    ax.grid(True, axis="x", alpha=0.25, color=C2_BOXCOLOR, linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for spine in ["bottom", "left"]:
        ax.spines[spine].set_color(C2_BOXCOLOR)
        ax.spines[spine].set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_position_accuracy.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


def plot_formal_best_range():
    """Achievable resolution vs max range (formal version of best_range)."""
    max_range = np.array([5, 10, 15, 20, 25, 30])
    res_max   = np.array([0.098, 0.195, 0.293, 0.391, 0.488, 0.586])

    t1_res   = np.array([0.039, 0.040, 0.041, 0.042, 0.043,
                         0.044, 0.045, 0.046, 0.047])
    t1_r_max = np.array([15.97, 16.38, 16.79, 17.20, 17.61,
                         18.02, 17.56, 15.67, 15.04])
    t2_res_min = np.array([0.047, 0.047, 0.047, 0.049, 0.061, 0.073])

    res_min = np.empty_like(max_range, dtype=float)
    for i, target in enumerate(max_range):
        candidates = t1_res[t1_r_max >= target]
        if len(candidates) > 0:
            res_min[i] = candidates.min()
        else:
            res_min[i] = t2_res_min[i]

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    ax.fill_between(max_range, res_min * 100, res_max * 100,
                    alpha=0.15, color=C2_TRACK, label="Feasible resolution band")
    ax.plot(max_range, res_max * 100, "o-", color=C2_TRACK, markersize=8,
            linewidth=2.5, label="Coarsest resolution", zorder=5)
    ax.plot(max_range, res_min * 100, "s-", color=C2_CALCOLOR, markersize=8,
            linewidth=2.5, label="Finest resolution", zorder=5)

    for xv, ymin, ymax in zip(max_range, res_min * 100, res_max * 100):
        ax.text(xv, ymax + 1.2, f"{ymax:.1f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_TRACK)
        ax.text(xv, ymin - 3.5, f"{ymin:.1f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_CALCOLOR)

    ax.set_xlabel("Maximum Range (m)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Range Resolution (cm)", fontsize=15, fontweight="bold")
    ax.set_ylim(-6, 65)
    ax.set_title("Achievable Resolution vs Maximum Range",
                 fontsize=18, fontweight="bold", color=C2_TRACK, pad=12)

    ax.tick_params(axis="both", labelsize=13)
    ax.legend(fontsize=12, loc="best", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_best_range.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


def plot_formal_y_coordinate_stability():
    """Average Y coordinate per frame — frame-to-frame position stability."""
    frames = np.array([1, 2, 3, 4, 5, 6])
    avg_y  = np.array([30.74, 30.73, 30.695, 30.79, 30.65, 30.725])

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    ax.plot(frames, avg_y, "o-", color=C2_CALCOLOR, markersize=8,
            linewidth=2.5, zorder=5)

    for i, (xv, yv) in enumerate(zip(frames, avg_y)):
        prev = avg_y[i - 1] if i > 0 else yv
        nxt  = avg_y[i + 1] if i < len(avg_y) - 1 else yv
        is_valley = yv <= prev and yv <= nxt
        offset = -0.018 if is_valley else 0.012
        va = "top" if is_valley else "bottom"
        ax.text(xv, yv + offset, f"{yv}", ha="center", va=va, fontsize=10,
                fontweight="bold", color=C2_CALCOLOR)

    ax.set_xlabel("Frame Number", fontsize=15, fontweight="bold")
    ax.set_ylabel("Average Y Coordinate (m)", fontsize=15, fontweight="bold")
    ax.set_title("Average Y Coordinate vs Frame Number",
                 fontsize=18, fontweight="bold", color=C2_TRACK, pad=12)

    ax.set_xticks(range(1, 8))
    ax.set_xlim(0.5, 7.5)
    ax.set_ylim(30.55, 30.85)

    ax.tick_params(axis="both", labelsize=13)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_y_coordinate_stability.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


def plot_formal_best_range_finest_only():
    """Finest achievable resolution vs max range (coarsest line removed)."""
    # Raw measured configuration points: (resolution_m, max_range_m)
    raw_res   = np.array([0.039, 0.040, 0.041, 0.042, 0.043,
                          0.044, 0.049, 0.061, 0.073])
    raw_range = np.array([15.97, 16.38, 16.79, 17.20, 17.61,
                          18.02, 20.00, 25.00, 30.00])

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    ax.plot(raw_range, raw_res * 100, "s-", color=C2_CALCOLOR, markersize=8,
            linewidth=2.5, label="Finest resolution", zorder=5)

    for xv, yv in zip(raw_range, raw_res * 100):
        ax.text(xv, yv - 0.35, f"{yv:.1f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_CALCOLOR, va="top")

    ax.set_xlabel("Maximum Range (m)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Range Resolution (cm)", fontsize=15, fontweight="bold")
    y_max = max(raw_res * 100) * 1.3
    ax.set_ylim(-1, y_max)
    ax.set_title("Finest Achievable Resolution vs Maximum Range",
                 fontsize=18, fontweight="bold", color=C2_TRACK, pad=12)

    ax.tick_params(axis="both", labelsize=13)
    ax.legend(fontsize=12, loc="best", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    plt.tight_layout()
    out = PLOT_DIR / "formal_best_range_finest_only.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved {out}")


# ══════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    os.makedirs(PLOT_DIR, exist_ok=True)

    print("=" * 60)
    print("Category 1 — Latency")
    print("=" * 60)
    plot_formal_total_avg_latency()
    plot_formal_p2n_heatmap()

    print()
    print("=" * 60)
    print("Category 2 — Sensor Characterization")
    print("=" * 60)
    plot_formal_position_accuracy()
    plot_formal_best_range()
    plot_formal_best_range_finest_only()
    plot_formal_y_coordinate_stability()

    print("\nDone. Formal figures saved to plots/formal/")
