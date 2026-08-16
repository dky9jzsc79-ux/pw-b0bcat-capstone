"""
Animated GIF: IoU Threshold + EMA Smoothing — The Full Story

Three panels, same detection sequence:

  1. High IoU threshold  → track breaks constantly (colour changes)
  2. Low  IoU threshold  → track persists, raw bbox shown (jittery)
  3. Low  IoU + EMA      → track persists, smoothed bbox (stable)

Output:  end-to-end/plots/gifs/iou_continuity.gif
Run:     cd end-to-end && python generators/gifs/gif_iou_continuity.py
"""

import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches

# ── C2 palette ────────────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"
C2_TRACK    = "#7332EB"
C2_BOXCOLOR = "#5A6482"
C2_EMPHTEXT = "#BE1E2D"

C2_PALETTE = [C2_CALCOLOR, C2_TRACK, C2_EMPHTEXT, "#F5A623",
              "#4CAF50", "#9C27B0", "#FF5722", "#607D8B"]

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "iou_continuity.gif"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent / "spatial-intelligence"))
from pipeline.hazard_tracker import HazardTracker, _compute_3d_iou

# ── Tuning ────────────────────────────────────────────────────────────
HIGH_THRESH = 0.85          # so strict almost nothing matches
LOW_THRESH  = 0.05
EMA_ALPHA   = 0.35           # strong smoothing

FPS      = 3
N_FRAMES = 12
TOTAL    = N_FRAMES

np.random.seed(42)

BOX_W, BOX_H, BOX_D = 0.55, 0.55, 0.25

def _bbox(cx, cy):
    return {
        "min_bound": [cx - BOX_W/2, cy - BOX_H/2, -2.0],
        "max_bound": [cx + BOX_W/2, cy + BOX_H/2, -2.0 + BOX_D],
        "center":    [cx, cy, -2.0 + BOX_D/2],
        "extent":    [BOX_W, BOX_H, BOX_D],
        "type": "rock", "num_points": 10,
    }

# ── Shared detection path — aggressive noisy jumps ───────────────────
positions = []
cx, cy = 0.0, 3.2
for i in range(N_FRAMES):
    cx += np.random.normal(0, 0.18)        # big lateral jumps
    cy -= 0.12 + np.random.normal(0, 0.08) # noisy forward drift
    positions.append((cx, cy))

# ── Run three trackers ────────────────────────────────────────────────
def _run(iou_thresh, ema_alpha):
    cfg = {"tracking": {
        "iou_threshold": iou_thresh, "ema_alpha": ema_alpha,
        "max_coast_frames": 0, "enabled": True}}
    tracker = HazardTracker(cfg)
    out_list, raw_list, iou_list = [], [], []
    prev = None
    for cx, cy in positions:
        b = _bbox(cx, cy)
        o = tracker.update([b])
        iou = _compute_3d_iou(prev, b) if prev else 0.0
        out_list.append(o); raw_list.append(b); iou_list.append(iou)
        prev = o[0] if o else b
    return out_list, raw_list, iou_list

hi_out, hi_raw, hi_iou = _run(HIGH_THRESH, EMA_ALPHA)
lo_out, lo_raw, lo_iou = _run(LOW_THRESH,  1.0)       # alpha=1 → no smoothing
sm_out, sm_raw, sm_iou = _run(LOW_THRESH,  EMA_ALPHA)  # alpha=0.4 → smoothed

# ── Per-panel colour maps ─────────────────────────────────────────────
def _cmap():
    d = {}
    def get(tid):
        if tid not in d:
            d[tid] = C2_PALETTE[len(d) % len(C2_PALETTE)]
        return d[tid]
    return get

cm_hi, cm_lo, cm_sm = _cmap(), _cmap(), _cmap()

# ── Figure — 3 columns ───────────────────────────────────────────────
fig, axes = plt.subplots(1, 3, figsize=(14.4, 5.5), sharey=True)
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.024, left=0.04, right=0.98, top=0.86, bottom=0.12)

TITLES = [
    "Raw Detections",
    "IoU Tracking",
    "IoU + EMA Smoothing",
]
TITLE_COLORS = [C2_EMPHTEXT, C2_CALCOLOR, C2_TRACK]

TRAIL = 4

def _style(ax):
    ax.tick_params(labelsize=8, colors="black")
    ax.grid(True, alpha=0.12, color=C2_BOXCOLOR, lw=0.4)
    for s in ax.spines.values():
        s.set_color(C2_BOXCOLOR); s.set_linewidth(0.8)

for idx, ax in enumerate(axes):
    ax.set_xlim(-1.6, 1.6); ax.set_ylim(-0.2, 4.0)
    ax.set_xlabel("X  (m)", fontsize=9)
    ax.set_title(TITLES[idx], fontsize=11, fontweight="bold",
                 color=TITLE_COLORS[idx])
    _style(ax)
    ax.plot(0, 0, "^", ms=9, color=C2_BOXCOLOR, zorder=10, clip_on=False)
    if idx > 0:
        ax.tick_params(labelleft=False)

axes[0].set_ylabel("Y  (m)", fontsize=9)

# ── Drawing ───────────────────────────────────────────────────────────
def _draw(ax, out_list, raw_list, iou_list, fi, cfn, show_raw_ghost=False):
    """Render one panel at frame fi. Returns IoU."""
    while ax.patches:
        ax.patches[0].remove()
    for c in list(ax.collections):
        c.remove()
    ax.plot(0, 0, "^", ms=9, color=C2_BOXCOLOR, zorder=10, clip_on=False)

    i = min(fi, N_FRAMES - 1)
    out, raw, iou = out_list[i], raw_list[i], iou_list[i]

    # Trail
    for t in range(max(0, i - TRAIL), i):
        for b in out_list[t]:
            tid = b.get("track_id", 0)
            col = cfn(tid)
            mn, mx = b["min_bound"], b["max_bound"]
            age = i - t
            a = max(0.06, 0.30 - age * 0.05)
            ax.add_patch(patches.Rectangle(
                (mn[0], mn[1]), mx[0]-mn[0], mx[1]-mn[1],
                lw=0.8, edgecolor=col, facecolor="none",
                alpha=a, ls=":", zorder=3))

    # Optionally show the raw detection as a faint dashed box (for EMA panel)
    if show_raw_ghost:
        mn, mx = raw["min_bound"], raw["max_bound"]
        ax.add_patch(patches.Rectangle(
            (mn[0], mn[1]), mx[0]-mn[0], mx[1]-mn[1],
            lw=1.5, edgecolor=C2_CALCOLOR, facecolor="none",
            alpha=0.35, ls="--", zorder=4))

    # Current tracked box
    for b in out:
        tid = b.get("track_id", 0)
        col = cfn(tid)
        mn, mx = b["min_bound"], b["max_bound"]
        ax.add_patch(patches.Rectangle(
            (mn[0], mn[1]), mx[0]-mn[0], mx[1]-mn[1],
            lw=3.0, edgecolor=col, facecolor=col, alpha=0.12, zorder=5))
        ax.add_patch(patches.Rectangle(
            (mn[0], mn[1]), mx[0]-mn[0], mx[1]-mn[1],
            lw=3.0, edgecolor=col, facecolor="none", alpha=1.0, zorder=6))

    return iou


def update(fi):
    data = [
        (axes[0], hi_out, hi_raw, hi_iou, cm_hi, HIGH_THRESH, False),
        (axes[1], lo_out, lo_raw, lo_iou, cm_lo, LOW_THRESH,  False),
        (axes[2], sm_out, sm_raw, sm_iou, cm_sm, LOW_THRESH,  True),
    ]
    for idx, (ax, ol, rl, il, cfn, thr, ghost) in enumerate(data):
        _draw(ax, ol, rl, il, fi, cfn, show_raw_ghost=ghost)
    return []


anim = animation.FuncAnimation(fig, update, frames=TOTAL,
                               interval=700, blit=False, repeat=True)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved: {OUTPUT}  ({TOTAL} frames, ~{TOTAL/FPS:.1f}s @ {FPS} fps)")
