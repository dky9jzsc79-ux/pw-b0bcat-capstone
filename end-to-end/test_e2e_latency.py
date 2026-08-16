"""
End-to-end pipeline latency test — data-link → spatial-intelligence → interface.

Chains the full processing path at realistic radar point counts (5–200 pts):
  PointCloudGenerator → to_xyz_array (float32) → xyz_to_pointcloud (Open3D)
  → process_frame (DBSCAN pipeline) → create_visualization_figure (Matplotlib)

Produces:
  results/e2e_latency.json   — always (machine-readable for notebook/CI)
  plots/fig7_e2e_latency.png — when --save-plots is passed

Run:
  cd end-to-end && python -m pytest test_e2e_latency.py -v -s [--save-plots]
"""

import json, os, time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import pytest

import conftest

# ── Imports: data-link ────────────────────────────────────────────────
from read_tlv_terminal import to_xyz_array, xyz_to_pointcloud

# ── Imports: spatial-intelligence ─────────────────────────────────────
from testing.test_data_gen import PointCloudGenerator
from pipeline.manager import process_frame

# ── Imports: interface ────────────────────────────────────────────────
from interface.visualization import create_visualization_figure

# ── Constants ─────────────────────────────────────────────────────────
GROUND_Z = -2.0
BUDGET_MS = 80.0
POINT_COUNTS = list(range(5, 205, 5))
WARM_UP_RUNS = 1
BENCH_RUNS = 10

PIPELINE_CFG = {
    "sensor": {
        "height_m": 2.0, "tilt_deg": 0.0, "expected_ground_z_m": GROUND_Z,
        "max_range_m": 30.0, "min_range_m": 2.19,
        "fov_azimuth_deg": 55.0, "fov_elevation_deg": 40.0,
        "orientation": "standard",
    },
    "dbscan": {"eps": 0.08, "min_points": 5},
    "thresholds": {"voxel_size": 0.04, "min_hazard_size": 0.20},
    "differential": {"calibration_y_max": 2.0},
}


def _table(headers, rows, col_widths=None):
    """Print a simple ASCII table."""
    if col_widths is None:
        col_widths = [max(len(h), *(len(str(r[i])) for r in rows))
                      for i, h in enumerate(headers)]
    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in col_widths) + " |"
    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for row in rows:
        print(fmt.format(*row))
    print(sep)


def _build_scene(n_points, seed=42):
    """Build a mixed scene (ground + rock + crater) with total ~n_points."""
    gen = PointCloudGenerator(ground_z=GROUND_Z, seed=seed)
    n_rock = max(3, n_points // 10)
    n_crater = max(3, n_points // 10)
    n_ground = max(1, n_points - n_rock - n_crater)

    ground = gen.flat_ground(num_points=n_ground, extent_x=4.0, extent_y=6.0)
    rock = gen.rock(width=0.5, depth=0.5, height=0.3,
                    center=(1.0, 4.0, GROUND_Z), num_points=n_rock)
    crater = gen.crater(diameter=0.8, depth=0.25,
                        center=(-1.0, 3.0, GROUND_Z), num_points=n_crater)
    return gen.combine(ground, rock, crater)


def _run_e2e(pcd_source):
    """
    Full end-to-end pass: data-link conversion → pipeline → interface render.

    Returns (dl_ms, pipeline_ms, render_ms, render_dict).
    """
    pts = np.asarray(pcd_source.points)
    x, y, z = pts[:, 0].tolist(), pts[:, 1].tolist(), pts[:, 2].tolist()

    # Simulate velocity + SNR metadata (as the radar would produce)
    rng = np.random.default_rng(0)
    velocity = rng.uniform(-5, 5, len(x))
    snr = rng.uniform(0, 30, len(x))

    # ── Stage 1: data-link conversion (float64 → float32 → Open3D PCD) ──
    t0 = time.perf_counter()
    xyz_f32 = to_xyz_array(x, y, z)
    pcd = xyz_to_pointcloud(xyz_f32, velocity=velocity, snr=snr)
    dl_ms = (time.perf_counter() - t0) * 1000

    # ── Stage 2: spatial-intelligence pipeline ───────────────────────────
    t0 = time.perf_counter()
    render_dict = process_frame(pcd, PIPELINE_CFG, parallel=True,
                                verbose=False, baseline_z=GROUND_Z)
    pipeline_ms = (time.perf_counter() - t0) * 1000

    # ── Stage 3: interface render ────────────────────────────────────────
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t0 = time.perf_counter()
    fig = create_visualization_figure(render_dict, figsize=(8, 6))
    plt.close(fig)
    render_ms = (time.perf_counter() - t0) * 1000

    return dl_ms, pipeline_ms, render_ms, render_dict


# ═══════════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════════

class TestE2ELatencyScaling:
    """End-to-end latency vs. point count (Figure 7 data source)."""

    def test_e2e_scaling(self):
        """Profile full chain at each point count and save results JSON."""
        rows = []
        results = {"point_counts": [], "dl_ms": [], "pipeline_ms": [],
                    "render_ms": [], "total_ms": [],
                    "dl_std": [], "pipeline_std": [], "render_std": [],
                    "total_std": [], "n_hazards": [],
                    "raw_dl": [], "raw_pipeline": [], "raw_render": [],
                    "raw_total": []}

        for n in POINT_COUNTS:
            pcd = _build_scene(n)

            # Warm-up
            for _ in range(WARM_UP_RUNS):
                _run_e2e(pcd)

            dls, pipes, renders, totals = [], [], [], []
            last_rd = None
            for _ in range(BENCH_RUNS):
                dl, pipe, rend, rd = _run_e2e(pcd)
                dls.append(dl)
                pipes.append(pipe)
                renders.append(rend)
                totals.append(dl + pipe + rend)
                last_rd = rd

            n_haz = last_rd.get("hazard_summary", {}).get("total_hazards", 0)

            results["point_counts"].append(n)
            results["dl_ms"].append(round(np.mean(dls), 3))
            results["pipeline_ms"].append(round(np.mean(pipes), 3))
            results["render_ms"].append(round(np.mean(renders), 3))
            results["total_ms"].append(round(np.mean(totals), 3))
            results["dl_std"].append(round(np.std(dls), 3))
            results["pipeline_std"].append(round(np.std(pipes), 3))
            results["render_std"].append(round(np.std(renders), 3))
            results["total_std"].append(round(np.std(totals), 3))
            results["n_hazards"].append(n_haz)
            results["raw_dl"].append([round(v, 3) for v in dls])
            results["raw_pipeline"].append([round(v, 3) for v in pipes])
            results["raw_render"].append([round(v, 3) for v in renders])
            results["raw_total"].append([round(v, 3) for v in totals])

            rows.append([
                f"{n:>5}", f"{np.mean(dls):>7.2f}", f"{np.mean(pipes):>7.2f}",
                f"{np.mean(renders):>7.2f}", f"{np.mean(totals):>7.2f}",
                f"{n_haz:>3}",
            ])

        _table(["Pts", "DL ms", "Pipe ms", "Rend ms", "Total ms", "Haz"],
               rows, col_widths=[7, 9, 9, 9, 9, 5])

        # ── Save machine-readable results ────────────────────────────
        results["budget_ms"] = BUDGET_MS
        results_path = os.path.join(conftest.RESULTS_DIR, "e2e_latency.json")
        with open(results_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved → {results_path}")

        # ── Generate plot if requested ───────────────────────────────
        if conftest.SAVE_PLOTS:
            self._save_plot(results)

        # ── Assertions ───────────────────────────────────────────────
        # At typical max (50 pts), total pipeline + DL must be < 80 ms
        idx_50 = POINT_COUNTS.index(50)
        pipe_plus_dl = results["dl_ms"][idx_50] + results["pipeline_ms"][idx_50]
        assert pipe_plus_dl < BUDGET_MS, (
            f"50-point DL + pipeline = {pipe_plus_dl:.1f} ms (> {BUDGET_MS} ms budget)")

        # At processing cap (200 pts), total pipeline + DL must be < 80 ms
        idx_200 = POINT_COUNTS.index(200)
        pipe_plus_dl_200 = results["dl_ms"][idx_200] + results["pipeline_ms"][idx_200]
        assert pipe_plus_dl_200 < BUDGET_MS, (
            f"200-point DL + pipeline = {pipe_plus_dl_200:.1f} ms (> {BUDGET_MS} ms budget)")

    @staticmethod
    def _save_plot(results):
        import matplotlib.pyplot as plt

        # ── Poster C2 palette (on white background) ──────────────────
        C2_CALCOLOR  = "#0AA0C8"  # bright teal — processing
        C2_TRACK     = "#7332EB"  # vivid violet — rendering
        C2_BOXCOLOR  = "#5A6482"  # slate blue — grid / secondary
        C2_EMPHTEXT  = "#BE1E2D"  # NASA red — scatter points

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

        def _style_ax(ax, color_box):
            ax.set_xticks(x)
            ax.set_xticklabels(tick_labels, fontsize=20, fontweight="bold")
            ax.set_xlabel("Point Count (N)", fontsize=22, fontweight="bold")
            ax.set_ylabel("Latency (ms)", fontsize=22, fontweight="bold")
            ax.tick_params(axis="y", labelsize=18)
            ax.legend(fontsize=18, loc="lower right",
                      framealpha=0.9, edgecolor=color_box)
            ax.grid(True, alpha=0.25, axis="y", color=color_box,
                    linewidth=0.8)
            for spine in ax.spines.values():
                spine.set_color(color_box)
                spine.set_linewidth(1.5)

        def _scatter_overlay(ax, raw_data, y_cap, combine_fn=None):
            """Draw scatter + lines unclipped, let the axis clip naturally,
            and annotate outliers with their real (rounded) value.
            Only the highest clipped value per x position is annotated."""
            max_clipped = {}  # x_idx → highest clipped value
            for r in range(n_runs):
                if combine_fn:
                    run_vals = [combine_fn(i, r) for i in range(len(counts))]
                else:
                    run_vals = [raw_data[i][r] for i in range(len(counts))]
                ax.plot(x, run_vals, '-', color=C2_EMPHTEXT, alpha=0.35,
                        linewidth=1.2, zorder=4, clip_on=True)
                ax.scatter(x, run_vals, s=30, color=C2_EMPHTEXT, alpha=0.7,
                           zorder=5, linewidths=0.8, edgecolors="white",
                           clip_on=True,
                           label="Individual (10x)" if r == 0 else None)
                for i, v in enumerate(run_vals):
                    if v > y_cap:
                        if i not in max_clipped or v > max_clipped[i]:
                            max_clipped[i] = v
            # Annotate only the highest clipped value at each x position
            for i, v in max_clipped.items():
                ax.annotate(
                    f"{round(v)}", (x[i], y_cap),
                    textcoords="offset points", xytext=(0, -4),
                    fontsize=14, fontweight="bold",
                    color=C2_EMPHTEXT, ha="center", va="top")

        # ── Processing (data-link + pipeline) ─────────────────────────
        PROC_CAP = 3
        fig_p, ax_p = plt.subplots(figsize=(10, 6.19))
        processing = dl + pipe
        proc_avg = processing.mean()
        ax_p.bar(x, processing, w, color=C2_CALCOLOR, alpha=0.85,
                 edgecolor=C2_CALCOLOR, linewidth=0.5,
                 label=f"Mean")
        _scatter_overlay(ax_p, None, PROC_CAP,
                         combine_fn=lambda i, r: raw_dl[i][r] + raw_pipe[i][r])
        # Trendline (polynomial fit)
        z_p = np.polyfit(x, processing, 2)
        x_smooth = np.linspace(x[0], x[-1], 200)
        ax_p.plot(x_smooth, np.polyval(z_p, x_smooth), '-', color=C2_TRACK,
                  linewidth=2.5, alpha=0.5, zorder=6, label="Trend")
        ax_p.set_ylim(0, PROC_CAP)
        ax_p.set_title("Processing Latency vs Point Density", fontsize=27, fontweight="bold",
                       color=C2_CALCOLOR, pad=12)
        _style_ax(ax_p, C2_BOXCOLOR)
        plt.tight_layout()
        path_p = os.path.join(conftest.PLOT_DIR, "processing_latency.png")
        fig_p.savefig(path_p, dpi=200, bbox_inches="tight")
        plt.close(fig_p)
        print(f"  Plot saved → {path_p}")

        # ── Rendering ─────────────────────────────────────────────────
        REND_CAP = 85
        fig_r, ax_r = plt.subplots(figsize=(10, 6.19))
        rend_avg = rend.mean()
        ax_r.bar(x, rend, w, color=C2_TRACK, alpha=0.75,
                 edgecolor=C2_TRACK, linewidth=0.5,
                 label=f"Mean")
        _scatter_overlay(ax_r, raw_rend, REND_CAP)
        # Trendline (polynomial fit)
        z_r = np.polyfit(x, rend, 2)
        x_smooth = np.linspace(x[0], x[-1], 200)
        ax_r.plot(x_smooth, np.polyval(z_r, x_smooth), '-', color=C2_CALCOLOR,
                  linewidth=2.5, alpha=0.5, zorder=6, label="Trend")
        ax_r.set_ylim(0, REND_CAP)
        ax_r.set_title("Rendering Latency vs Point Density", fontsize=27, fontweight="bold",
                       color=C2_TRACK, pad=12)
        _style_ax(ax_r, C2_BOXCOLOR)
        plt.tight_layout()
        path_r = os.path.join(conftest.PLOT_DIR, "rendering_latency.png")
        fig_r.savefig(path_r, dpi=200, bbox_inches="tight")
        plt.close(fig_r)
        print(f"  Plot saved → {path_r}")

        # ── Total Average Latency (processing + rendering side-by-side) ─
        with plt.xkcd():
            fig_t, ax_t = plt.subplots(figsize=(10, 6.19))
            total = processing + rend
            half = w / 2
            ax_t.bar(x - half, processing, half, color=C2_CALCOLOR, alpha=0.85,
                     label="Pipeline")
            ax_t.bar(x + half, rend, half, color=C2_TRACK, alpha=0.75,
                     label="Rendering")
            # Trendline on combined total
            z_t = np.polyfit(x, total, 2)
            if z_t[0] < 0:          # force concave-up (expected for compute scaling)
                z_t = np.polyfit(x, total, 1)   # fall back to linear
            x_smooth = np.linspace(x[0], x[-1], 200)
            ax_t.plot(x_smooth, np.polyval(z_t, x_smooth), '-', color=C2_EMPHTEXT,
                      linewidth=2.5, alpha=0.5, zorder=6, label="Trend (total)")
            ax_t.set_title("Raspberry Pi Processing Latency vs Point Density",
                           fontsize=27, fontweight="bold", color=C2_CALCOLOR, pad=12)
            _style_ax(ax_t, C2_BOXCOLOR)
            ax_t.legend(fontsize=18, loc="right", bbox_to_anchor=(1.0, 0.35),
                        framealpha=0.9, edgecolor=C2_BOXCOLOR)
            plt.tight_layout()
            path_t = os.path.join(conftest.PLOT_DIR, "total_avg_latency.png")
            fig_t.savefig(path_t, dpi=200, bbox_inches="tight")
            plt.close(fig_t)
            print(f"  Plot saved → {path_t}")
