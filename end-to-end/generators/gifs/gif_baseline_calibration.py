"""
Animated GIF: Baseline Calibration Convergence

Demonstrates the calibration phase of the hazard-detection pipeline:

  - Left panel:  top-down view (X lateral vs Y forward) of the full
                 DBSCAN-clustered scene.  A dashed line marks
                 ``calibration_y_max``.  The ground cluster (centroid
                 Y in [0, y_max]) is highlighted; far-field clusters
                 beyond the boundary are shown as rejected (grey).
  - Centre panel: side view (Y vs Z) of the accepted ground cluster
                 only, with per-frame mean-Z marked.
  - Right panel:  Z-value convergence timeline — each captured Z,
                 running mean, and final baseline_z.

The ground cluster sits near the sensor origin (low Y) and its Z
drops further from zero as sensor mounting height increases.

Output:  end-to-end/plots/gifs/baseline_calibration.gif
Run:     cd end-to-end && python generators/gifs/gif_baseline_calibration.py
"""

import os
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.colors import LinearSegmentedColormap

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_DARKBG   = "#141414"
C2_CALCOLOR = "#0AA0C8"   # bright teal — calibration accent
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red
C2_EMERALD  = "#64AABE"   # ice teal
C2_CLUSTER  = "#3255E1"   # vivid blue
C2_TEXTMAIN = "#E6EBF0"   # cool light text
C2_REJECTED = "#A0A0A0"   # grey for rejected clusters

C2_CMAP = LinearSegmentedColormap.from_list(
    "c2_latency", ["#7DD4E8", "#B08CF5", "#E07A83"]
)

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "baseline_calibration.gif"

# ── Config ────────────────────────────────────────────────────────────
CALIBRATION_Y_MAX = 1.0   # meters — matches Parameters.json default
SENSOR_HEIGHT     = 2.0   # meters — sensor mounted 2 m above ground
TRUE_GROUND_Z     = -SENSOR_HEIGHT  # ground plane in sensor coords

# ── Synthetic calibration data ────────────────────────────────────────
np.random.seed(42)
N_FRAMES = 10
NOISE_STD = 0.04  # ±4 cm frame-to-frame Z variance

FRAME_Z_VALUES = TRUE_GROUND_Z + np.random.normal(0, NOISE_STD, N_FRAMES)

# Per-frame scene: ground cluster + 1-2 stationary far-field hazards
# Realistic for 60 GHz mmWave — each cluster is only 3-5 points
GROUND_PTS = 5

# Stationary hazards — fixed positions with tiny per-frame measurement jitter
_rng0 = np.random.RandomState(99)
# Hazard 1: rock at ~3 m forward, right of centre
FAR1_CENTRE = np.array([0.5, 2.8])
_n_far1 = 4
FAR1_BASE_XY = FAR1_CENTRE + _rng0.normal(0, 0.10, (_n_far1, 2))
FAR1_BASE_Z  = TRUE_GROUND_Z + 0.30 + _rng0.normal(0, 0.03, _n_far1)

# Hazard 2: rock at ~2 m forward, left of centre (visible every frame)
FAR2_CENTRE = np.array([-0.8, 2.0])
_n_far2 = 3
FAR2_BASE_XY = FAR2_CENTRE + _rng0.normal(0, 0.08, (_n_far2, 2))
FAR2_BASE_Z  = TRUE_GROUND_Z - 0.20 + _rng0.normal(0, 0.03, _n_far2)

FRAME_DATA = []
for i in range(N_FRAMES):
    rng = np.random.RandomState(42 + i)

    # Ground cluster: varies each frame (radar noise)
    n_gnd = rng.randint(3, GROUND_PTS + 1)  # 3-5 points
    gnd_x = rng.normal(0.0, 0.3, n_gnd)
    gnd_y = rng.uniform(0.1, CALIBRATION_Y_MAX * 0.9, n_gnd)
    gnd_z = FRAME_Z_VALUES[i] + rng.normal(0, 0.015, n_gnd)

    # Far-field cluster 1: stationary rock + small measurement jitter
    far1_xy = FAR1_BASE_XY + rng.normal(0, 0.015, (_n_far1, 2))
    far1_x = far1_xy[:, 0]
    far1_y = far1_xy[:, 1]
    far1_z = FAR1_BASE_Z + rng.normal(0, 0.01, _n_far1)

    # Far-field cluster 2: stationary rock (appears every other frame)
    has_far2 = i % 2 == 0
    if has_far2:
        far2_xy = FAR2_BASE_XY + rng.normal(0, 0.015, (_n_far2, 2))
        far2_x = far2_xy[:, 0]
        far2_y = far2_xy[:, 1]
        far2_z = FAR2_BASE_Z + rng.normal(0, 0.01, _n_far2)
    else:
        far2_x = far2_y = far2_z = np.array([])

    FRAME_DATA.append({
        'gnd': (gnd_x, gnd_y, gnd_z),
        'far1': (far1_x, far1_y, far1_z),
        'far2': (far2_x, far2_y, far2_z),
    })

# ── Styling helper ────────────────────────────────────────────────────

def _style_ax(ax):
    """Minimal C2 styling — no text inside axes."""
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)


# ── Figure setup (3 panels) ──────────────────────────────────────────
fig, (ax_top, ax_side, ax_line) = plt.subplots(
    1, 3, figsize=(14.5, 5),
    gridspec_kw={"width_ratios": [1, 1, 1.15]}
)
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.32, left=0.05, right=0.97, top=0.87, bottom=0.14)

# ── Left: top-down X vs Y ────────────────────────────────────────────
ax_top.set_xlim(-1.8, 1.8)
ax_top.set_ylim(-0.3, 4.5)
ax_top.set_xlabel("X  (lateral, m)", fontsize=10)
ax_top.set_ylabel("Y  (forward, m)", fontsize=10)
ax_top.set_title("Top-Down", fontsize=12, fontweight="bold")
_style_ax(ax_top)

# calibration_y_max boundary — bold red, speaks for itself
ax_top.axhline(CALIBRATION_Y_MAX, color=C2_EMPHTEXT, ls="--", lw=2.5, alpha=0.9)

# Shaded accepted / rejected zones
ax_top.axhspan(-0.3, CALIBRATION_Y_MAX, alpha=0.07, color=C2_CALCOLOR)
ax_top.axhspan(CALIBRATION_Y_MAX, 4.5, alpha=0.035, color=C2_REJECTED)

# Sensor origin marker
ax_top.plot(0, 0, "^", ms=12, color=C2_BOXCOLOR, zorder=10)

# Scatter artists
scat_gnd  = ax_top.scatter([], [], s=60, alpha=0.9, color=C2_CALCOLOR, zorder=5)
scat_far1 = ax_top.scatter([], [], s=40, alpha=0.4, color=C2_REJECTED,
                           marker="x", linewidths=1.2, zorder=4)
scat_far2 = ax_top.scatter([], [], s=40, alpha=0.4, color=C2_REJECTED,
                           marker="x", linewidths=1.2, zorder=4)

# ── Centre: side-view Y vs Z (ground only) ───────────────────────────
ax_side.set_xlim(-0.1, CALIBRATION_Y_MAX + 0.15)
ax_side.set_ylim(TRUE_GROUND_Z - 0.15, TRUE_GROUND_Z + 0.15)
ax_side.set_xlabel("Y  (forward, m)", fontsize=10)
ax_side.set_ylabel("Z  (up, m)", fontsize=10)
ax_side.set_title("Side View", fontsize=12, fontweight="bold")
_style_ax(ax_side)

scatter_side = ax_side.scatter([], [], s=60, alpha=0.85, color=C2_CALCOLOR)
frame_z_line = ax_side.axhline(0, color=C2_CALCOLOR, ls="-", lw=2, alpha=0)
baseline_line_side = ax_side.axhline(0, color=C2_TRACK, ls="-", lw=2.5, alpha=0)

# ── Right: Z convergence timeline ────────────────────────────────────
ax_line.set_xlim(0, N_FRAMES + 1)
ax_line.set_ylim(TRUE_GROUND_Z - 0.12, TRUE_GROUND_Z + 0.12)
ax_line.set_xlabel("Calibration Frame", fontsize=10)
ax_line.set_ylabel("Ground Cluster Z  (m)", fontsize=10)
ax_line.set_title("Baseline Z Convergence", fontsize=12, fontweight="bold")
ax_line.axhline(TRUE_GROUND_Z, color=C2_BOXCOLOR, ls=":", lw=1, alpha=0.35)
_style_ax(ax_line)

z_dots, = ax_line.plot([], [], "o", ms=8, color=C2_CALCOLOR, zorder=5)
running_mean_line, = ax_line.plot([], [], "-", lw=2.5, color=C2_TRACK, zorder=4)
final_baseline_line = ax_line.axhline(0, color=C2_EMPHTEXT, ls="-", lw=3,
                                       alpha=0)

# ── Animation ─────────────────────────────────────────────────────────
HOLD_FRAMES = 8
TOTAL = N_FRAMES + 1 + HOLD_FRAMES

collected_xs = []
collected_zs = []
running_means = []


def update(frame_idx):
    artists = []

    if frame_idx <= N_FRAMES - 1:
        # ── New calibration frame arriving ──
        i = frame_idx
        fd = FRAME_DATA[i]
        gx, gy, gz = fd['gnd']
        f1x, f1y, _ = fd['far1']
        f2x, f2y, _ = fd['far2']

        # Top-down: ground cluster (accepted)
        scat_gnd.set_offsets(np.column_stack([gx, gy]))
        artists.append(scat_gnd)

        # Top-down: far-field clusters (rejected / grey)
        scat_far1.set_offsets(np.column_stack([f1x, f1y]))
        artists.append(scat_far1)
        if f2x.size > 0:
            scat_far2.set_offsets(np.column_stack([f2x, f2y]))
        else:
            scat_far2.set_offsets(np.empty((0, 2)))
        artists.append(scat_far2)

        # Side view: ground cluster only
        scatter_side.set_offsets(np.column_stack([gy, gz]))
        artists.append(scatter_side)

        # Per-frame mean Z (from ground cluster only)
        fz = FRAME_Z_VALUES[i]
        frame_z_line.set_ydata([fz, fz])
        frame_z_line.set_alpha(0.9)
        artists.append(frame_z_line)

        # Accumulate
        collected_xs.append(i + 1)
        collected_zs.append(fz)
        running_means.append(np.mean(collected_zs))

        # Running mean on side panel
        rm = running_means[-1]
        baseline_line_side.set_ydata([rm, rm])
        baseline_line_side.set_alpha(0.6)
        artists.append(baseline_line_side)

        # Timeline
        z_dots.set_data(collected_xs, collected_zs)
        running_mean_line.set_data(collected_xs, running_means)
        artists.extend([z_dots, running_mean_line])

        final_baseline_line.set_alpha(0)

    elif frame_idx == N_FRAMES:
        # ── Final baseline computed ──
        final_bz = float(np.mean(FRAME_Z_VALUES))

        # Clear scatters
        scat_gnd.set_offsets(np.empty((0, 2)))
        scat_far1.set_offsets(np.empty((0, 2)))
        scat_far2.set_offsets(np.empty((0, 2)))
        scatter_side.set_offsets(np.empty((0, 2)))
        frame_z_line.set_alpha(0)

        baseline_line_side.set_alpha(0)

        final_baseline_line.set_ydata([final_bz, final_bz])
        final_baseline_line.set_alpha(1.0)

        artists.extend([scat_gnd, scat_far1, scat_far2, scatter_side,
                        frame_z_line, baseline_line_side,
                        final_baseline_line, z_dots,
                        running_mean_line])
    else:
        pass  # hold

    return artists


anim = animation.FuncAnimation(fig, update, frames=TOTAL,
                               interval=600, blit=False, repeat=True)
anim.save(str(OUTPUT), writer="pillow", fps=3,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved: {OUTPUT}  ({TOTAL} frames, ~{TOTAL / 3:.1f}s @ 3 fps)")
