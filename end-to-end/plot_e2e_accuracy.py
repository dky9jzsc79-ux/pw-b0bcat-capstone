"""
Plot end-to-end accuracy results from the intermediate JSON.

Reads:   results/e2e_accuracy.json
Writes:  plots/accuracy_by_config.png
         plots/accuracy_by_material.png
         plots/distance_error_distribution.png

Run standalone:
    cd end-to-end && python plot_e2e_accuracy.py

Or via pytest:
    cd end-to-end && python -m pytest plot_e2e_accuracy.py -v -s --save-plots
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
SCRIPT_DIR = Path(__file__).parent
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


def plot_combined_accuracy(results):
    """Single poster-ready figure: Position Error vs Range.

    Style matches processing_latency.png (C2 poster palette, white bg, bold labels).
    """
    trials = results["trials"]
    if not trials:
        return

    # ── Collect per-match records with run index ──────────────────────
    # records: (config, run_idx, distance, error)
    records = []
    for t in trials:
        cfg = t["config_label"]
        run_idx = t.get("run_idx", 0)
        gt_objs = t["ground_truth"]
        for m in t["matches"]:
            gt = gt_objs[m["gt_idx"]]
            records.append((cfg, run_idx,
                            gt["approx_distance_m"], m["distance_error_m"]))

    configs = sorted({r[0] for r in records})

    # Short display names for legend
    _display = {"high_res_less_noise": "high_res"}
    def _dn(cfg):
        return _display.get(cfg, cfg)

    # ── Style helper (matches latency plots) ──────────────────────────
    def _poster_style(ax):
        ax.tick_params(axis="both", labelsize=13)
        handles, lbls = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=12, loc="upper left",
                      framealpha=0.9, edgecolor=C2_BOXCOLOR)
        ax.grid(True, alpha=0.25, axis="y", color=C2_BOXCOLOR, linewidth=0.8)
        for spine in ax.spines.values():
            spine.set_color(C2_BOXCOLOR)
            spine.set_linewidth(1.5)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    fig.patch.set_facecolor("white")

    for ci, cfg in enumerate(configs):
        cfg_recs = [r for r in records if r[0] == cfg]
        # Group by distance for mean/σ
        dist_errs = defaultdict(list)
        for _, _, d, e in cfg_recs:
            dist_errs[d].append(e)
        dists = sorted(dist_errs)
        means = [np.mean(dist_errs[d]) for d in dists]
        stds  = [np.std(dist_errs[d]) for d in dists]
        color = C2_PALETTE[ci % len(C2_PALETTE)]

        # Group by run index for connected lines
        runs = defaultdict(dict)  # run_idx → {dist: error}
        for _, run_idx, d, e in cfg_recs:
            runs[run_idx][d] = e
        run_indices = sorted(runs)
        n_runs = len(run_indices)

        # ±σ band
        ax.fill_between(dists,
                        [max(0, m - s) for m, s in zip(means, stds)],
                        [m + s for m, s in zip(means, stds)],
                        alpha=0.12, color=color,
                        label=f"±1σ ({_dn(cfg)})")

        # Mean line
        ax.plot(dists, means, "o-", color=color, markersize=8,
                linewidth=2.5, alpha=0.90, label=f"Mean ({_dn(cfg)})", zorder=6)

    ax.set_xlabel("Forward Distance (m)", fontsize=15, fontweight="bold")
    ax.set_ylabel("Distance Error (m)", fontsize=15, fontweight="bold")
    ax.set_ylim(bottom=0)
    ax.set_title("Position Error vs Range",
                 fontsize=18, fontweight="bold", color=C2_CALCOLOR, pad=12)
    _poster_style(ax)

    plt.tight_layout()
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
