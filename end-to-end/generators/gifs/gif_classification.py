"""
Animated GIF: Hazard Classification (Stage 5)

Side-view (Y forward vs Z up) with two DBSCAN clusters — one above
the baseline plane (rock) and one below (crater).  Mirrors the simple
two-cluster style of the DBSCAN eps GIF.

Phases:
  1. Two clusters shown in DBSCAN colours (teal + violet).
  2. Baseline plane sweeps in as a horizontal dashed line.
  3. Wireframe AABB bounding boxes grow around each cluster:
     red for the rock (above), orange for the crater (below).
  4. Hold final state.

Output:  end-to-end/plots/gifs/classification.gif
Run:     cd end-to-end && python generators/gifs/gif_classification.py
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import Rectangle

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal
C2_TRACK    = "#7332EB"   # vivid violet
C2_BOXCOLOR = "#5A6482"   # slate blue
C2_EMPHTEXT = "#BE1E2D"   # NASA red

ROCK_COLOR   = "#E03030"  # red — rocks (above baseline)
CRATER_COLOR = "#F5A623"  # orange — craters (below baseline)

CLUSTER_COLORS = [C2_CALCOLOR, C2_TRACK]

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "classification.gif"

FPS = 3
DPI = 120

# ── Synthetic scene (side view: Y forward, Z up) ─────────────────────
BASELINE_Z = -2.0  # metres — ground plane

np.random.seed(42)

# Cluster A (teal): rock — above baseline
#   5 pts centred at Y≈3.0, Z≈-1.65
A = np.array([
    [2.6, -1.55],
    [3.0, -1.70],
    [3.3, -1.60],
    [2.9, -1.80],
    [3.4, -1.50],
])

# Cluster B (violet): crater — below baseline
#   5 pts centred at Y≈5.5, Z≈-2.30
B = np.array([
    [5.0, -2.25],
    [5.4, -2.35],
    [5.7, -2.20],
    [5.3, -2.40],
    [5.8, -2.30],
    [5.1, -2.15],
])

# Pre-compute AABB for each cluster (Y, Z)
def _aabb(pts, pad=0.06):
    y_min, z_min = pts.min(axis=0) - pad
    y_max, z_max = pts.max(axis=0) + pad
    return y_min, z_min, y_max, z_max

A_BBOX = _aabb(A)
B_BBOX = _aabb(B)

# ── Animation phases ─────────────────────────────────────────────────
# Phase 1 (frames 0–3):   DBSCAN clusters in teal / violet
# Phase 2 (frames 4–7):   Baseline plane sweeps in from left
# Phase 3 (frames 8–13):  Wireframe bounding boxes grow; points recolour
# Hold    (frames 14–17): Final state

P1_END = 4
P2_END = 8
P3_END = 14
HOLD   = 4
N_FRAMES = P3_END + HOLD

# ── Styling ───────────────────────────────────────────────────────────
def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)

# ── Figure ────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(7, 5), facecolor="white")

Y_LIM = (1.5, 7.0)
Z_LIM = (-2.8, -1.1)

fig.subplots_adjust(left=0.15)
fig.tight_layout(rect=[0.05, 0.05, 1, 1])

# ── Update ────────────────────────────────────────────────────────────
def update(frame):
    ax.cla()
    ax.set_xlim(*Y_LIM)
    ax.set_ylim(*Z_LIM)
    ax.set_xlabel("Y  (forward, m)", fontsize=10)
    ax.set_ylabel("Z  (up, m)", fontsize=10)
    ax.set_aspect("auto")
    _style_ax(ax)

    in_p1 = frame < P1_END
    in_p2 = P1_END <= frame < P2_END
    in_p3 = frame >= P2_END  # bbox phase + hold

    # ── Baseline plane (Phase 2+) ────────────────────────────────────
    if in_p2:
        # Sweep from left edge toward full width
        progress = (frame - P1_END + 1) / (P2_END - P1_END)
        x_end = Y_LIM[0] + (Y_LIM[1] - Y_LIM[0]) * progress
        ax.plot([Y_LIM[0], x_end], [BASELINE_Z, BASELINE_Z],
                color=C2_EMPHTEXT, ls="--", lw=2.5, alpha=0.9, zorder=5)
    elif in_p3:
        ax.axhline(BASELINE_Z, color=C2_EMPHTEXT, ls="--", lw=2.5,
                    alpha=0.9, zorder=5)

    # ── Point colours ────────────────────────────────────────────────
    if in_p1 or in_p2:
        color_a, color_b = CLUSTER_COLORS[0], CLUSTER_COLORS[1]
    else:
        color_a, color_b = ROCK_COLOR, CRATER_COLOR

    # Draw points
    ax.scatter(A[:, 0], A[:, 1], s=160, c=color_a,
               edgecolors="black", linewidths=0.7, zorder=6)
    ax.scatter(B[:, 0], B[:, 1], s=160, c=color_b,
               edgecolors="black", linewidths=0.7, zorder=6)

    # ── AABB wireframe boxes (Phase 3) ───────────────────────────────
    if in_p3:
        grow_frames = P3_END - P2_END
        t = min(1.0, (frame - P2_END + 1) / grow_frames)

        for bbox, color in [(A_BBOX, ROCK_COLOR), (B_BBOX, CRATER_COLOR)]:
            y0, z0, y1, z1 = bbox
            cy = (y0 + y1) / 2
            cz = (z0 + z1) / 2
            hw = (y1 - y0) / 2 * t
            hh = (z1 - z0) / 2 * t
            rect = Rectangle(
                (cy - hw, cz - hh), 2 * hw, 2 * hh,
                linewidth=2.5, edgecolor=color,
                facecolor="none", linestyle="-", zorder=4,
            )
            ax.add_patch(rect)

    return []


# ── Render ────────────────────────────────────────────────────────────
anim = animation.FuncAnimation(fig, update, frames=N_FRAMES,
                               interval=1000 / FPS, blit=False)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)

print(f"Saved → {OUTPUT}  ({N_FRAMES} frames @ {FPS} fps, ~{N_FRAMES / FPS:.1f}s)")
