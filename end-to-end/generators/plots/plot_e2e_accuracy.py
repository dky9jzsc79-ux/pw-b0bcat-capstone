"""
Plot end-to-end accuracy results from the intermediate JSON.

Reads:   results/e2e_accuracy.json
Writes:  plots/accuracy_by_config.png
         plots/accuracy_by_material.png
         plots/distance_error_distribution.png

Run standalone:
    cd end-to-end && python generators/plots/plot_e2e_accuracy.py

Or via pytest:
    cd end-to-end && python -m pytest generators/plots/plot_e2e_accuracy.py -v -s --save-plots
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Path setup (same as conftest) ─────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = SCRIPT_DIR / "results"
PLOT_DIR = SCRIPT_DIR / "plots"

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red
C2_PALETTE  = [C2_CALCOLOR, C2_TRACK, C2_EMPHTEXT, "#F5A623", "#4CAF50",
               "#9C27B0", "#FF5722", "#607D8B"]


def _style_ax(ax):
    """Apply consistent styling to an axis."""
    ax.tick_params(axis="both", labelsize=11)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(fontsize=10, loc="best", framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.2)


def load_results():
    """Load the accuracy results JSON."""
    path = RESULTS_DIR / "e2e_accuracy.json"
    if not path.exists():
        print(f"ERROR: results file not found: {path}")
        print("Run the accuracy test first:")
        print("  cd end-to-end && python -m pytest test_e2e_accuracy.py -v -s")
        sys.exit(1)
    with open(path) as f:
        return json.load(f)


def plot_accuracy_by_config(results):
    """Bar chart: detection rate & precision per config variant."""
    trials = results["trials"]
    if not trials:
        print("  No trials to plot.")
        return

    # Group metrics by config label
    by_config = defaultdict(list)
    for t in trials:
        by_config[t["config_label"]].append(t["metrics"])

    labels = list(by_config.keys())
    det_rates = [np.mean([m["detection_rate"] for m in by_config[l]]) for l in labels]
    precisions = [np.mean([m["precision"] for m in by_config[l]]) for l in labels]

    x = np.arange(len(labels))
    w = 0.35

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(x - w/2, det_rates, w, color=C2_CALCOLOR, alpha=0.85, label="Detection Rate")
    ax.bar(x + w/2, precisions, w, color=C2_TRACK, alpha=0.85, label="Precision")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=12, fontweight="bold", rotation=15, ha="right")
    ax.set_ylabel("Score (0–1)", fontsize=13, fontweight="bold")
    ax.set_ylim(0, 1.15)
    ax.set_title("Detection Accuracy by Config Variant",
                 fontsize=16, fontweight="bold", color=C2_CALCOLOR, pad=10)

    # Value labels on bars
    for i, (dr, pr) in enumerate(zip(det_rates, precisions)):
        ax.text(i - w/2, dr + 0.03, f"{dr:.2f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_CALCOLOR)
        ax.text(i + w/2, pr + 0.03, f"{pr:.2f}", ha="center", fontsize=9,
                fontweight="bold", color=C2_TRACK)

    _style_ax(ax)
    plt.tight_layout()
    path = PLOT_DIR / "accuracy_by_config.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Plot saved → {path}")


def plot_accuracy_by_material(results):
    """Bar chart: detection rate per material, grouped by config."""
    trials = results["trials"]
    if not trials:
        return

    # Build: material → config → [detection_rate, ...]
    # Each GT object has a material; we attribute the trial's detection rate
    # to the materials present in that trial.
    mat_config_rates = defaultdict(lambda: defaultdict(list))
    for t in trials:
        materials = set(obj.get("material", "unknown") for obj in t["ground_truth"])
        for mat in materials:
            mat_config_rates[mat][t["config_label"]].append(
                t["metrics"]["detection_rate"]
            )

    materials = sorted(mat_config_rates.keys())
    configs = sorted({t["config_label"] for t in trials})

    if not materials or not configs:
        return

    x = np.arange(len(materials))
    total_w = 0.8
    bar_w = total_w / len(configs)

    fig, ax = plt.subplots(figsize=(8, 5))
    for ci, cfg in enumerate(configs):
        rates = []
        for mat in materials:
            vals = mat_config_rates[mat].get(cfg, [])
            rates.append(np.mean(vals) if vals else 0.0)
        offset = (ci - len(configs)/2 + 0.5) * bar_w
        color = C2_PALETTE[ci % len(C2_PALETTE)]
        ax.bar(x + offset, rates, bar_w * 0.9, color=color, alpha=0.85,
               label=cfg)

    ax.set_xticks(x)
    ax.set_xticklabels(materials, fontsize=12, fontweight="bold")
    ax.set_ylabel("Detection Rate", fontsize=13, fontweight="bold")
    ax.set_ylim(0, 1.15)
    ax.set_title("Detection Rate by Material",
                 fontsize=16, fontweight="bold", color=C2_TRACK, pad=10)
    _style_ax(ax)
    plt.tight_layout()
    path = PLOT_DIR / "accuracy_by_material.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Plot saved → {path}")


def plot_distance_error_distribution(results):
    """Box plot + strip plot of distance errors across all trials."""
    trials = results["trials"]
    if not trials:
        return

    # Group distance errors by config
    by_config = defaultdict(list)
    for t in trials:
        errors = t["metrics"].get("distance_errors_m", [])
        by_config[t["config_label"]].extend(errors)

    configs = sorted(by_config.keys())
    data = [by_config[c] for c in configs]

    # Skip if no matched detections at all
    if not any(data):
        print("  No distance errors to plot (no matched detections).")
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    bp = ax.boxplot(data, tick_labels=configs, patch_artist=True, widths=0.5)
    for i, patch in enumerate(bp["boxes"]):
        color = C2_PALETTE[i % len(C2_PALETTE)]
        patch.set_facecolor(color)
        patch.set_alpha(0.6)

    # Overlay individual points
    for i, d in enumerate(data):
        if d:
            jitter = np.random.default_rng(42).uniform(-0.12, 0.12, len(d))
            ax.scatter(np.full(len(d), i + 1) + jitter, d,
                       s=25, color=C2_EMPHTEXT, alpha=0.7, zorder=5,
                       edgecolors="white", linewidths=0.5)

    ax.set_ylabel("Distance Error (m)", fontsize=13, fontweight="bold")
    ax.set_title("Detection Distance Error by Config",
                 fontsize=16, fontweight="bold", color=C2_EMPHTEXT, pad=10)
    _style_ax(ax)
    plt.tight_layout()
    path = PLOT_DIR / "distance_error_distribution.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Plot saved → {path}")


def plot_accuracy_by_distance(results):
    """Scatter + line: detection rate vs forward distance, one line per config."""
    trials = results["trials"]
    if not trials:
        return

    # For each trial, compute per-distance detection success (1 or 0 per GT obj)
    # config → distance → [1/0, ...]
    config_dist_hits = defaultdict(lambda: defaultdict(list))
    for t in trials:
        cfg = t["config_label"]
        gt_objs = t["ground_truth"]
        matched_gt_idxs = {m["gt_idx"] for m in t["matches"]}
        for gi, gt in enumerate(gt_objs):
            dist = gt["approx_distance_m"]
            config_dist_hits[cfg][dist].append(1 if gi in matched_gt_idxs else 0)

    configs = sorted(config_dist_hits.keys())
    if not configs:
        return

    fig, ax = plt.subplots(figsize=(9, 5.5))
    for ci, cfg in enumerate(configs):
        dist_hits = config_dist_hits[cfg]
        distances = sorted(dist_hits.keys())
        rates = [np.mean(dist_hits[d]) for d in distances]
        color = C2_PALETTE[ci % len(C2_PALETTE)]
        ax.plot(distances, rates, 'o-', color=color, markersize=8,
                linewidth=2, alpha=0.85, label=cfg)

    ax.set_xlabel("Forward Distance (m)", fontsize=13, fontweight="bold")
    ax.set_ylabel("Detection Rate", fontsize=13, fontweight="bold")
    ax.set_ylim(-0.05, 1.15)
    ax.set_title("Detection Rate vs Distance",
                 fontsize=16, fontweight="bold", color=C2_CALCOLOR, pad=10)
    _style_ax(ax)
    plt.tight_layout()
    path = PLOT_DIR / "accuracy_by_distance.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  Plot saved → {path}")


def plot_position_accuracy_vs_range(results):
    """Poster-ready scatter: position error (m) vs ground truth range.

    Each point is one trial, coloured by sensor config, annotated with
    material.  A dashed trend line connects the means.
    """
    trials = results["trials"]
    if not trials:
        return

    # ── Collect records including physical size ────────────────────────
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
            "mat": gt.get("material", "unknown"),
            "face_m2": largest_face,
        })
    if not records:
        return

    configs = sorted({r["cfg"] for r in records})
    SALMON = "#E07A83"  # matches p2n_3_heatmap top-of-colormap
    palette = [C2_CALCOLOR, C2_TRACK, SALMON]
    cmap = {c: palette[i % len(palette)] for i, c in enumerate(configs)}
    friendly = {
        "high_res_med_noise": "High Res Sensor Config",
        "high_res_med_noise_high_range": "Med Noise Sensor Config",
        "New30m": "High Range Sensor Config",
    }

    def _short(mat):
        return mat.split("(")[-1].rstrip(")") if "(" in mat else mat.split()[0]

    # ── Compute min tested face area per config for legend ──────────
    from collections import defaultdict
    grouped = defaultdict(lambda: {"errors": [], "faces": [], "mats": []})
    for r in records:
        key = (r["cfg"], r["dist"])
        grouped[key]["errors"].append(r["error"])
        grouped[key]["faces"].append(r["face_m2"])
        grouped[key]["mats"].append(r["mat"])
    deduped = []
    for (cfg, dist), v in grouped.items():
        deduped.append({"cfg": cfg, "dist": dist,
                        "error": np.mean(v["errors"]),
                        "face_m2": min(v["faces"]),
                        "mat": v["mats"][np.argmin(v["faces"])]})

    min_face_by_cfg = defaultdict(lambda: float("inf"))
    for r in records:
        min_face_by_cfg[r["cfg"]] = min(min_face_by_cfg[r["cfg"]], r["face_m2"])

    deduped.sort(key=lambda r: r["dist"])

    # ── Horizontal bar chart ──────────────────────────────────────────
    plt.xkcd()
    fig, ax = plt.subplots(figsize=(10, 5.63))
    fig.patch.set_facecolor("white")

    y_labels = [f"{r['dist']} m" for r in deduped]
    y_pos = np.arange(len(deduped))
    errors = [r["error"] for r in deduped]
    colors = [cmap[r["cfg"]] for r in deduped]

    bars = ax.barh(y_pos, errors, height=0.6, color=colors, alpha=0.85,
                   edgecolor="white", linewidth=1.5, zorder=5)

    # Value labels at end of each bar
    for i, (bar, r) in enumerate(zip(bars, deduped)):
        w = bar.get_width()
        ax.text(w + 0.04, bar.get_y() + bar.get_height() / 2,
                f"{r['error']:.2f} m", va="center", ha="left",
                fontsize=18, fontweight="bold", color=colors[i])

    ax.set_yticks(y_pos)
    ax.set_yticklabels(y_labels, fontsize=21, fontweight="bold")
    ax.invert_yaxis()  # nearest range at top
    ax.set_xlabel("Ranging Error (m)", fontsize=22, fontweight="bold")
    ax.set_title("Average Ranging Error vs Distance",
                 fontsize=27, fontweight="bold", color=C2_CALCOLOR, pad=12)
    ax.set_xlim(0, max(errors) * 1.25)
    ax.tick_params(axis="x", labelsize=20)

    # Legend: config name + min object face area
    from matplotlib.patches import Patch
    legend_handles = []
    for cfg in configs:
        face = min_face_by_cfg[cfg]
        legend_handles.append(
            Patch(facecolor=cmap[cfg], edgecolor="white", alpha=0.85,
                  label=f"{friendly.get(cfg, cfg)}  (min x-section: {face:.2f} m²)"))
    ax.legend(handles=legend_handles, fontsize=16, loc="upper right",
              framealpha=0.9, edgecolor=C2_BOXCOLOR)

    ax.grid(True, axis="x", alpha=0.25, color=C2_BOXCOLOR, linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for spine in ["bottom", "left"]:
        ax.spines[spine].set_color(C2_BOXCOLOR)
        ax.spines[spine].set_linewidth(1.5)

    path = PLOT_DIR / "position_accuracy_vs_range.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    plt.rcdefaults()  # restore after xkcd
    print(f"  Plot saved → {path}")


def plot_combined_accuracy(results):
    """Two-panel poster figure: detection consistency + measured-vs-true distance.

    Top:    Per-frame detection rate (%) vs ground truth range.
    Bottom: Measured distance vs true distance (y=x = perfect accuracy).
    """
    trials = results["trials"]
    if not trials:
        return

    # ── Collect per-trial data ────────────────────────────────────────
    records = []
    for t in trials:
        cfg_raw = t["config_label"]
        cfg = cfg_raw.split("/")[-1].replace(".cfg", "")
        gt = t["ground_truth"][0]
        dist = gt["approx_distance_m"]
        mat = gt.get("material", "unknown")
        fdr = t.get("frame_detection_rate", 0)
        source = t.get("detection_source", "tracked")
        calibrated = t.get("baseline_z") is not None
        if t["matches"]:
            det = t["detections"][t["matches"][0]["det_idx"]]
            det_y = det["center"][1]
            err = t["matches"][0]["distance_error_m"]
        else:
            det_y = None
            err = None
        records.append({
            "cfg": cfg, "dist": dist, "mat": mat, "fdr": fdr,
            "source": source, "calibrated": calibrated,
            "det_y": det_y, "error": err,
        })

    # ── Colour map per config ─────────────────────────────────────────
    configs = sorted({r["cfg"] for r in records})
    palette = [C2_CALCOLOR, C2_TRACK, C2_EMPHTEXT]
    cmap = {c: palette[i % len(palette)] for i, c in enumerate(configs)}

    # ── Helper: short material name ───────────────────────────────────
    def _short_mat(mat):
        if "(" in mat:
            return mat.split("(")[-1].rstrip(")")
        return mat.split()[0]

    # ── Style helper (matches poster plots) ───────────────────────────
    def _poster_style(ax):
        ax.tick_params(axis="both", labelsize=13)
        handles, lbls = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=11, loc="best",
                      framealpha=0.9, edgecolor=C2_BOXCOLOR)
        ax.grid(True, alpha=0.25, color=C2_BOXCOLOR, linewidth=0.8)
        for spine in ax.spines.values():
            spine.set_color(C2_BOXCOLOR)
            spine.set_linewidth(1.5)

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(10, 8.5), sharex=False,
        gridspec_kw={"height_ratios": [1, 1.2], "hspace": 0.35},
    )
    fig.patch.set_facecolor("white")

    # ══════════════════════════════════════════════════════════════════
    # Top panel: Frame Detection Rate (%) vs Range
    # ══════════════════════════════════════════════════════════════════
    legend_added = set()
    ann_idx = 0
    offsets_top = [
        (8, -14), (8, 8), (-50, -14), (-50, 8),  # cycle for overlap
        (8, -14), (8, 8), (-50, -14), (-50, 8), (8, -14),
    ]
    for r in records:
        color = cmap[r["cfg"]]
        lbl = r["cfg"] if r["cfg"] not in legend_added else None
        marker = "o" if r["calibrated"] else "D"
        ax1.scatter(r["dist"], r["fdr"] * 100, s=130, color=color,
                    alpha=0.85, marker=marker, edgecolors="white",
                    linewidths=1.2, zorder=5, label=lbl)
        # Material annotation — stagger to avoid overlap
        ax1.annotate(
            _short_mat(r["mat"]), (r["dist"], r["fdr"] * 100),
            textcoords="offset points", xytext=offsets_top[ann_idx % len(offsets_top)],
            fontsize=9, color=color, fontweight="bold", alpha=0.8,
        )
        if lbl:
            legend_added.add(r["cfg"])
        ann_idx += 1

    ax1.set_xlabel("Ground Truth Distance (m)", fontsize=15, fontweight="bold")
    ax1.set_ylabel("Frame Detection Rate (%)", fontsize=15, fontweight="bold")
    ax1.set_ylim(-5, 115)
    ax1.set_xlim(0, 33)
    ax1.set_title("Detection Consistency vs Range",
                  fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)
    # Mark filled circle = calibrated, diamond = uncalibrated
    from matplotlib.lines import Line2D
    legend_handles = [
        Line2D([0], [0], marker="o", color="gray", linestyle="None",
               markersize=8, label="calibrated baseline"),
        Line2D([0], [0], marker="D", color="gray", linestyle="None",
               markersize=8, label="no calibration"),
    ]
    # Add config-color handles
    for cfg in configs:
        legend_handles.append(
            Line2D([0], [0], marker="s", color=cmap[cfg], linestyle="None",
                   markersize=8, label=cfg),
        )
    ax1.legend(handles=legend_handles, fontsize=10, loc="center left",
               framealpha=0.9, edgecolor=C2_BOXCOLOR)
    ax1.grid(True, alpha=0.25, color=C2_BOXCOLOR, linewidth=0.8)
    for spine in ax1.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.5)

    # ══════════════════════════════════════════════════════════════════
    # Bottom panel: Measured Distance vs True Distance
    # ══════════════════════════════════════════════════════════════════
    max_dist = max(r["dist"] for r in records) + 3
    # Perfect accuracy reference line
    ax2.plot([0, max_dist], [0, max_dist], "--", color=C2_BOXCOLOR,
             alpha=0.5, linewidth=1.5, label="perfect accuracy")

    legend_added = set()
    ann_idx = 0
    offsets_bot = [
        (8, 6), (8, -14), (-60, 6), (-60, -14),
        (8, 6), (8, -14), (-60, 6), (-60, -14), (8, 6),
    ]
    for r in records:
        if r["det_y"] is None:
            continue
        color = cmap[r["cfg"]]
        lbl = r["cfg"] if r["cfg"] not in legend_added else None
        marker = "o" if r["calibrated"] else "D"
        ax2.scatter(r["dist"], r["det_y"], s=130, color=color,
                    alpha=0.85, marker=marker, edgecolors="white",
                    linewidths=1.2, zorder=5, label=lbl)
        # Annotate with material + error
        err_str = f"Δ{r['error']:.2f}m" if r["error"] is not None else ""
        ax2.annotate(
            f"{_short_mat(r['mat'])} {err_str}",
            (r["dist"], r["det_y"]),
            textcoords="offset points",
            xytext=offsets_bot[ann_idx % len(offsets_bot)],
            fontsize=9, color=color, fontweight="bold", alpha=0.8,
        )
        if lbl:
            legend_added.add(r["cfg"])
        ann_idx += 1

    ax2.set_xlabel("Ground Truth Distance (m)", fontsize=15, fontweight="bold")
    ax2.set_ylabel("Measured Distance (m)", fontsize=15, fontweight="bold")
    ax2.set_xlim(0, max_dist)
    ax2.set_ylim(0, max_dist)
    ax2.set_title("Measured vs True Distance",
                  fontsize=18, fontweight="bold", color=C2_TRACK, pad=12)
    _poster_style(ax2)

    path = PLOT_DIR / "accuracy_combined.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Plot saved → {path}")


# ═══════════════════════════════════════════════════════════════════════
# Entry points
# ═══════════════════════════════════════════════════════════════════════

def generate_all_plots():
    """Generate all accuracy plots from the results JSON."""
    os.makedirs(PLOT_DIR, exist_ok=True)
    results = load_results()
    print(f"Loaded {len(results.get('trials', []))} trials.\n")
    plot_accuracy_by_config(results)
    plot_accuracy_by_material(results)
    plot_distance_error_distribution(results)
    plot_accuracy_by_distance(results)
    plot_position_accuracy_vs_range(results)
    plot_combined_accuracy(results)
    print("\nDone.")


# ── Pytest entry (only runs if --save-plots) ──────────────────────────
class TestPlotAccuracy:
    def test_generate_plots(self):
        # Import conftest to check the flag
        try:
            import conftest as ct
            if not ct.SAVE_PLOTS:
                pytest.skip("Plots not requested (pass --save-plots)")
        except Exception:
            pass
        generate_all_plots()


# ── Standalone entry ──────────────────────────────────────────────────
if __name__ == "__main__":
    generate_all_plots()
