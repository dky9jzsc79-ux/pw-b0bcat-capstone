"""
Animated GIF: Hazard Tracker — IoU Matching & EMA Smoothing

Demonstrates the HazardTracker from hazard_tracker.py:

  - Left panel:  top-down view (X vs Y) showing raw detections (dots)
                 and smoothed bounding boxes.  Boxes are colour-coded by
                 track ID.  When a detection disappears for a frame the
                 track coasts (dashed outline) and is pruned after
                 max_coast_frames.
  - Right panel: Y-extent of Track 1 over time — raw detection bounds
                 as thin markers, EMA-smoothed bounds as bold lines,
                 illustrating the smoothing effect.

A rock drifts slowly forward (simulating vehicle motion), a second rock
appears midway then vanishes, triggering coast → prune.

Output:  end-to-end/plots/gifs/hazard_tracker.gif
Run:     cd end-to-end && python generators/gifs/gif_hazard_tracker.py
"""

import os
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
from matplotlib.colors import LinearSegmentedColormap

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_DARKBG   = "#141414"
C2_CALCOLOR = "#0AA0C8"
C2_TRACK    = "#7332EB"
C2_BOXCOLOR = "#5A6482"
C2_EMPHTEXT = "#BE1E2D"
C2_EMERALD  = "#64AABE"
C2_CLUSTER  = "#3255E1"
C2_SENSOR   = "#1E5FDC"
C2_MODE     = "#B9648C"
C2_TEXTMAIN = "#E6EBF0"

C2_PALETTE = [C2_CALCOLOR, C2_TRACK, C2_EMPHTEXT, "#F5A623",
              "#4CAF50", "#9C27B0", "#FF5722", "#607D8B"]

C2_CMAP = LinearSegmentedColormap.from_list(
    "c2_latency", ["#7DD4E8", "#B08CF5", "#E07A83"]
)

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "hazard_tracker.gif"

# ── Bring in the real tracker ─────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent / "spatial-intelligence"))
from pipeline.hazard_tracker import HazardTracker

# ── Config ────────────────────────────────────────────────────────────
TRACKER_CFG = {
    "tracking": {
        "iou_threshold": 0.15,
        "ema_alpha": 0.5,
        "max_coast_frames": 2,
        "enabled": True,
    }
}
N_FRAMES = 16
FPS = 3
HOLD_FRAMES = 6
TOTAL = N_FRAMES + HOLD_FRAMES

# ── Synthetic detection sequences ─────────────────────────────────────
# Rock A: drifts forward (decreasing Y in sensor frame = approaching)
# Rock B: appears at frame 5, disappears at frame 10 → coasts → pruned
np.random.seed(77)

def _make_bbox(cx, cy, cz, wx, wy, wz, htype="rock"):
    return {
        "min_bound": [cx - wx/2, cy - wy/2, cz - wz/2],
        "max_bound": [cx + wx/2, cy + wy/2, cz + wz/2],
        "center": [cx, cy, cz],
        "extent": [wx, wy, wz],
        "type": htype,
        "num_points": 8,
    }

frames_detections = []
for i in range(N_FRAMES):
    dets = []
    # Rock A — drifts forward, slight lateral wobble
    ax = 0.3 + np.random.normal(0, 0.04)
    ay = 3.0 - i * 0.12 + np.random.normal(0, 0.06)
    az = -1.8
    dets.append(_make_bbox(ax, ay, az, 0.35, 0.40, 0.25, "rock"))

    # Rock B — appears frames 5-9 only
    if 5 <= i <= 9:
        bx = -0.6 + np.random.normal(0, 0.03)
        by = 2.2 + np.random.normal(0, 0.05)
        bz = -1.8
        dets.append(_make_bbox(bx, by, bz, 0.30, 0.30, 0.20, "rock"))

    frames_detections.append(dets)

# ── Run tracker to collect history ────────────────────────────────────
tracker = HazardTracker(TRACKER_CFG)
history = []  # list of (frame_idx, tracker_output, raw_dets)
for i, dets in enumerate(frames_detections):
    out = tracker.update(dets)
    history.append((i, out, dets))

# ── Collect per-track smoothed bounds over time for right panel ───────
# Track the first track (Rock A, track_id=1) Y bounds
track1_frames = []
track1_raw_ymin = []
track1_raw_ymax = []
track1_smooth_ymin = []
track1_smooth_ymax = []

for i, (fidx, out, raw) in enumerate(history):
    # Find track 1 in output
    t1_out = [b for b in out if b.get("track_id") == 1]
    if t1_out:
        t1 = t1_out[0]
        track1_frames.append(fidx + 1)
        track1_smooth_ymin.append(t1["min_bound"][1])
        track1_smooth_ymax.append(t1["max_bound"][1])
        # Raw detection for track 1 = first det (Rock A is always first)
        if raw:
            track1_raw_ymin.append(raw[0]["min_bound"][1])
            track1_raw_ymax.append(raw[0]["max_bound"][1])
        else:
            track1_raw_ymin.append(np.nan)
            track1_raw_ymax.append(np.nan)


# ── Styling helper ────────────────────────────────────────────────────
def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)


# ── Figure setup (2 panels) ──────────────────────────────────────────
fig, (ax_map, ax_ema) = plt.subplots(
    1, 2, figsize=(13, 5.5),
    gridspec_kw={"width_ratios": [1, 1]}
)
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.30, left=0.06, right=0.96, top=0.88, bottom=0.13)

# ── Left: top-down X vs Y ────────────────────────────────────────────
ax_map.set_xlim(-1.8, 1.8)
ax_map.set_ylim(0.0, 4.5)
ax_map.set_xlabel("X  (lateral, m)", fontsize=10)
ax_map.set_ylabel("Y  (forward, m)", fontsize=10)
ax_map.set_title("IoU Track Association", fontsize=12, fontweight="bold")
_style_ax(ax_map)
ax_map.plot(0, 0, "^", ms=12, color=C2_BOXCOLOR, zorder=10)

# ── Right: EMA smoothing timeline ────────────────────────────────────
ax_ema.set_xlim(0, N_FRAMES + 1)
y_lo = min(track1_smooth_ymin + track1_raw_ymin) - 0.15
y_hi = max(track1_smooth_ymax + track1_raw_ymax) + 0.15
ax_ema.set_ylim(y_lo, y_hi)
ax_ema.set_xlabel("Frame", fontsize=10)
ax_ema.set_ylabel("Y Bounds  (m)", fontsize=10)
ax_ema.set_title("EMA Smoothing — Track 1", fontsize=12, fontweight="bold")
_style_ax(ax_ema)

# Static line artists for right panel
raw_ymin_dots, = ax_ema.plot([], [], "v", ms=5, color=C2_CALCOLOR, alpha=0.5, zorder=3)
raw_ymax_dots, = ax_ema.plot([], [], "^", ms=5, color=C2_CALCOLOR, alpha=0.5, zorder=3)
smooth_ymin_line, = ax_ema.plot([], [], "-", lw=2.5, color=C2_TRACK, zorder=5)
smooth_ymax_line, = ax_ema.plot([], [], "-", lw=2.5, color=C2_EMPHTEXT, zorder=5)

# Track colour map (by track_id)
_track_colors = {}
def _color_for_track(tid):
    if tid not in _track_colors:
        _track_colors[tid] = C2_PALETTE[len(_track_colors) % len(C2_PALETTE)]
    return _track_colors[tid]


# ── Animation ─────────────────────────────────────────────────────────
def update(frame_idx):
    # Clear dynamic artists from left panel
    while len(ax_map.patches) > 0:
        ax_map.patches[0].remove()
    # Remove old scatter collections (keep the sensor triangle)
    to_remove = [c for c in ax_map.collections]
    for c in to_remove:
        c.remove()
    ax_map.plot(0, 0, "^", ms=12, color=C2_BOXCOLOR, zorder=10)

    i = min(frame_idx, N_FRAMES - 1)
    fidx, out, raw = history[i]

    # Raw detections as dots
    if raw:
        rx = [d["center"][0] for d in raw]
        ry = [d["center"][1] for d in raw]
        ax_map.scatter(rx, ry, s=30, color=C2_CALCOLOR, alpha=0.6, zorder=4)

    # Tracked bboxes
    for bbox in out:
        tid = bbox.get("track_id", 0)
        col = _color_for_track(tid)
        mn = bbox["min_bound"]
        mx = bbox["max_bound"]
        x0, y0 = mn[0], mn[1]
        w = mx[0] - mn[0]
        h = mx[1] - mn[1]

        # Determine if coasting (no raw detection matched)
        is_coasting = all(
            abs(bbox["center"][0] - d["center"][0]) > 0.5 or
            abs(bbox["center"][1] - d["center"][1]) > 0.5
            for d in raw
        ) if raw else True

        ls = "--" if is_coasting else "-"
        lw = 1.5 if is_coasting else 2.5
        alpha = 0.4 if is_coasting else 0.9

        rect = patches.Rectangle(
            (x0, y0), w, h,
            linewidth=lw, edgecolor=col, facecolor=col,
            alpha=alpha * 0.15, linestyle=ls, zorder=6
        )
        ax_map.add_patch(rect)
        # Bold border
        rect_border = patches.Rectangle(
            (x0, y0), w, h,
            linewidth=lw, edgecolor=col, facecolor="none",
            alpha=alpha, linestyle=ls, zorder=7
        )
        ax_map.add_patch(rect_border)

    # Right panel: progressive reveal of EMA data up to frame i
    n_pts = min(i + 1, len(track1_frames))
    raw_ymin_dots.set_data(track1_frames[:n_pts], track1_raw_ymin[:n_pts])
    raw_ymax_dots.set_data(track1_frames[:n_pts], track1_raw_ymax[:n_pts])
    smooth_ymin_line.set_data(track1_frames[:n_pts], track1_smooth_ymin[:n_pts])
    smooth_ymax_line.set_data(track1_frames[:n_pts], track1_smooth_ymax[:n_pts])

    # Fill between smooth bounds
    # Remove old fills
    while len(ax_ema.collections) > 0:
        ax_ema.collections[0].remove()
    if n_pts > 1:
        ax_ema.fill_between(
            track1_frames[:n_pts],
            track1_smooth_ymin[:n_pts],
            track1_smooth_ymax[:n_pts],
            alpha=0.10, color=C2_TRACK, zorder=2,
        )

    return []


anim = animation.FuncAnimation(fig, update, frames=TOTAL,
                               interval=600, blit=False, repeat=True)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved: {OUTPUT}  ({TOTAL} frames, ~{TOTAL / FPS:.1f}s @ {FPS} fps)")
