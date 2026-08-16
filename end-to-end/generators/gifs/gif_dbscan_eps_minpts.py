"""
Animated GIF: DBSCAN — Why eps Matters

Two hand-placed clusters (3 pts and 5 pts).  Both eps circles grow at
the same rate from their seed point.  After the larger cluster is fully
captured the animation pauses, then continues growing until the circles
touch and DBSCAN merges everything into one cluster.

Output:  end-to-end/plots/gifs/dbscan_eps_minpts.gif
Run:     cd end-to-end && python generators/gifs/gif_dbscan_eps_minpts.py
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import Circle
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist, cdist

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"
C2_TRACK    = "#7332EB"
C2_BOXCOLOR = "#5A6482"
NOISE_COLOR = "#C0C0C0"
MERGED_COLOR = "#BE1E2D"          # red when they merge
CLUSTER_COLORS = [C2_CALCOLOR, C2_TRACK]

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "dbscan_eps_minpts.gif"

FPS = 3
DPI = 120
MIN_PTS = 2

# ── Two clusters (close together so merge happens quickly) ────────────
A = np.array([[-1.0, 1.0], [-0.5, 1.7], [-0.3, 0.9]])
B = np.array([[ 1.2, 1.0], [ 1.7, 1.5], [ 2.1, 1.1], [ 1.8, 0.3], [ 1.3, 0.4]])
points = np.vstack([A, B])
NA, NB = len(A), len(B)
SEED_A, SEED_B = 0, NA

# Max distance from seed to farthest member of each cluster
max_r_a = np.linalg.norm(A - A[0], axis=1).max()   # ≈ 0.94
max_r_b = np.linalg.norm(B - B[0], axis=1).max()   # ≈ 1.36

# eps at which clusters touch: min distance between any A pt and B pt
gap = cdist(A, B).min()                              # ≈ 2.12
# Both circles need radius ≥ gap/2 to bridge the gap (from nearest pts)
# But DBSCAN checks from every core point, so find the actual merge eps:
# merge when eps ≥ min dist between any A-pt and any B-pt
merge_eps = cdist(A, B).min() + 0.05

# The larger cluster locks after eps covers its farthest member
lock_eps = max(max_r_a, max_r_b) + 0.05

# ── DBSCAN ────────────────────────────────────────────────────────────
def dbscan_labels(pts, eps, min_pts):
    tree = cKDTree(pts)
    n = len(pts)
    labels = np.full(n, -1, dtype=int)
    visited = np.zeros(n, dtype=bool)
    cid = 0
    for i in range(n):
        if visited[i]:
            continue
        nbrs = tree.query_ball_point(pts[i], eps)
        if len(nbrs) < min_pts:
            continue
        visited[i] = True
        labels[i] = cid
        seeds = list(nbrs)
        j = 0
        while j < len(seeds):
            q = seeds[j]
            if not visited[q]:
                visited[q] = True
                qn = tree.query_ball_point(pts[q], eps)
                if len(qn) >= min_pts:
                    seeds.extend(qn)
            if labels[q] == -1:
                labels[q] = cid
            j += 1
        cid += 1
    return labels

# ── Frame schedule (strictly monotonic, no dips) ─────────────────────
STEP = 0.12
# Phase 1: grow from tiny up to lock_eps (inclusive)
phase1_raw = np.arange(0.1, lock_eps, STEP)
phase1 = np.append(phase1_raw, lock_eps)     # end exactly at lock_eps
# Phase 2: hold at lock_eps
HOLD = 4
phase2 = np.full(HOLD, lock_eps)
# Phase 3: grow from lock_eps to past merge_eps
phase3 = np.arange(lock_eps + STEP, merge_eps + 0.6, STEP)
# Phase 4: hold merged
phase4 = np.full(3, phase3[-1])

eps_all = np.concatenate([phase1, phase2, phase3, phase4])
N_FRAMES = len(eps_all)

P1_END = len(phase1)
P2_END = P1_END + len(phase2)
P3_END = P2_END + len(phase3)

all_labels = [dbscan_labels(points, e, MIN_PTS) for e in eps_all]

# ── Colour assignment ─────────────────────────────────────────────────
def color_for(labels):
    # "merged" = both seeds share the same label AND all points are in it
    both_seeds_clustered = (labels[SEED_A] >= 0 and labels[SEED_B] >= 0)
    merged = both_seeds_clustered and (labels[SEED_A] == labels[SEED_B])
    colors = []
    for idx, lb in enumerate(labels):
        if lb == -1:
            colors.append(NOISE_COLOR)
        elif merged:
            colors.append(MERGED_COLOR)
        else:
            # keep A=teal, B=violet via seed membership
            if labels[SEED_A] == lb and labels[SEED_A] != -1:
                colors.append(CLUSTER_COLORS[0])
            elif labels[SEED_B] == lb and labels[SEED_B] != -1:
                colors.append(CLUSTER_COLORS[1])
            else:
                colors.append(NOISE_COLOR)
    return colors

# ── Figure ────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(7, 5), facecolor="white")

def _style(ax):
    ax.set_xlim(-3.5, 5.0)
    ax.set_ylim(-1.5, 3.5)
    ax.set_aspect("equal")
    ax.set_xlabel("X  (m)", fontsize=10)
    ax.set_ylabel("Y  (m)", fontsize=10)
    ax.tick_params(labelsize=9)
    ax.grid(True, alpha=0.12, color=C2_BOXCOLOR, linewidth=0.5)
    for sp in ax.spines.values():
        sp.set_color(C2_BOXCOLOR)
        sp.set_linewidth(1.0)

fig.subplots_adjust(left=0.15)
fig.tight_layout(rect=[0.05, 0, 1, 1])

# ── Update ────────────────────────────────────────────────────────────
def update(frame):
    ax.cla()
    _style(ax)

    eps_val = eps_all[frame]
    labels  = all_labels[frame]
    colors  = color_for(labels)
    n_clusters = len({lb for lb in labels if lb >= 0})
    n_noise = int((labels == -1).sum())

    ax.scatter(points[:, 0], points[:, 1],
               c=colors, s=160, zorder=3,
               edgecolors="black", linewidths=0.7)

    # Eps circles — same radius, centred on each seed
    both_up = (labels[SEED_A] >= 0 and labels[SEED_B] >= 0)
    merged = both_up and (labels[SEED_A] == labels[SEED_B])
    for seed, ccolor in [(SEED_A, CLUSTER_COLORS[0]),
                         (SEED_B, CLUSTER_COLORS[1])]:
        ec = MERGED_COLOR if merged else ccolor
        circ = Circle(points[seed], eps_val,
                      fill=False, linewidth=2.0, linestyle="--",
                      edgecolor=ec, alpha=0.7)
        ax.add_patch(circ)

    return []

# ── Render ────────────────────────────────────────────────────────────
anim = animation.FuncAnimation(fig, update, frames=N_FRAMES,
                                interval=1000 / FPS, blit=False)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)

print(f"Saved → {OUTPUT}  ({N_FRAMES} frames @ {FPS} fps)")
