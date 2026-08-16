"""
Animated GIF: Intersection over Union (IoU) — Visual Explainer

Two axis-aligned bounding boxes in a top-down view. Box B slides
horizontally through stationary Box A.  The intersection region is
shaded in teal, the union outline is drawn in slate.

Lower panel plots the resulting IoU value as Box B moves, forming
a classic bell curve that peaks when the boxes overlap most.

Context: HazardTracker uses 3D IoU (_compute_3d_iou) to associate
detections across frames.  This GIF teaches what IoU *is*.

Output:  end-to-end/plots/gifs/iou_explainer.gif
Run:     cd end-to-end && python generators/gifs/gif_iou_explainer.py
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal — intersection
C2_TRACK    = "#7332EB"   # vivid violet — Box A
C2_BOXCOLOR = "#5A6482"   # slate blue — union / grid
C2_EMPHTEXT = "#BE1E2D"   # NASA red — IoU dot
C2_CLUSTER  = "#3255E1"   # vivid blue — Box B
C2_EMERALD  = "#64AABE"   # secondary accent

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "iou_explainer.gif"

FPS = 15
DPI = 120

# ── Geometry ──────────────────────────────────────────────────────────
# Box A: fixed  (x0, y0, width, height)
AX0, AY0, AW, AH = 0.0, 0.0, 2.0, 1.5

# Box B: slides from left to right
BW, BH = 1.6, 1.2
BY0 = 0.15  # slight Y offset so overlap is partial in both axes

# Box B center-X travels from far left (no overlap) to far right (no overlap)
BX_START = AX0 - BW - 0.8
BX_END   = AX0 + AW + 0.8
N_SLIDE  = 80               # frames for the slide
HOLD     = 15               # hold frames at end
TOTAL    = N_SLIDE + HOLD

bx_positions = np.linspace(BX_START, BX_END, N_SLIDE)


def _compute_2d_iou(bx0):
    """IoU of Box A and Box B (2D) given Box B's left edge x."""
    # Intersection
    ix0 = max(AX0, bx0)
    iy0 = max(AY0, BY0)
    ix1 = min(AX0 + AW, bx0 + BW)
    iy1 = min(AY0 + AH, BY0 + BH)
    iw = max(ix1 - ix0, 0.0)
    ih = max(iy1 - iy0, 0.0)
    inter = iw * ih
    union = AW * AH + BW * BH - inter
    return (inter / union) if union > 0 else 0.0, (ix0, iy0, iw, ih)


# Pre-compute IoU curve
iou_values = []
for bx in bx_positions:
    iou, _ = _compute_2d_iou(bx)
    iou_values.append(iou)
iou_values = np.array(iou_values)


# ── Styling ───────────────────────────────────────────────────────────
def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)


# ── Figure ────────────────────────────────────────────────────────────
fig, (ax_boxes, ax_iou) = plt.subplots(
    2, 1, figsize=(7, 7),
    gridspec_kw={"height_ratios": [2, 1]},
)
fig.patch.set_facecolor("white")
fig.subplots_adjust(hspace=0.32, left=0.10, right=0.94, top=0.93, bottom=0.09)

# ── Top panel: bounding boxes ────────────────────────────────────────
margin = 1.0
ax_boxes.set_xlim(BX_START - margin, BX_END + BW + margin)
ax_boxes.set_ylim(-0.8, AH + 0.8)
ax_boxes.set_xlabel("X  (lateral, m)", fontsize=10)
ax_boxes.set_ylabel("Y  (forward, m)", fontsize=10)
ax_boxes.set_title("Intersection over Union", fontsize=13, fontweight="bold")
ax_boxes.set_aspect("equal")
_style_ax(ax_boxes)

# Static Box A
rect_a = patches.Rectangle(
    (AX0, AY0), AW, AH,
    linewidth=2.5, edgecolor=C2_TRACK, facecolor=C2_TRACK,
    alpha=0.12, zorder=2,
)
rect_a_border = patches.Rectangle(
    (AX0, AY0), AW, AH,
    linewidth=2.5, edgecolor=C2_TRACK, facecolor="none",
    alpha=0.9, zorder=4,
)
ax_boxes.add_patch(rect_a)
ax_boxes.add_patch(rect_a_border)

# Dynamic artists (created once, updated in animate)
rect_b = patches.Rectangle(
    (BX_START, BY0), BW, BH,
    linewidth=2.5, edgecolor=C2_CLUSTER, facecolor=C2_CLUSTER,
    alpha=0.12, zorder=2,
)
rect_b_border = patches.Rectangle(
    (BX_START, BY0), BW, BH,
    linewidth=2.5, edgecolor=C2_CLUSTER, facecolor="none",
    alpha=0.9, zorder=4,
)
ax_boxes.add_patch(rect_b)
ax_boxes.add_patch(rect_b_border)

# Intersection patch (will be updated each frame)
inter_patch = patches.Rectangle(
    (0, 0), 0, 0,
    linewidth=0, facecolor=C2_CALCOLOR, alpha=0.45, zorder=5,
)
ax_boxes.add_patch(inter_patch)

# ── Bottom panel: IoU curve ──────────────────────────────────────────
ax_iou.set_xlim(0, N_SLIDE - 1)
ax_iou.set_ylim(-0.02, max(iou_values) * 1.15)
ax_iou.set_xlabel("Frame", fontsize=10)
ax_iou.set_ylabel("IoU", fontsize=10)
_style_ax(ax_iou)

# Threshold line
ax_iou.axhline(y=0.3, color=C2_EMPHTEXT, linewidth=1.2, linestyle="--",
               alpha=0.5, zorder=2)

# Progressive IoU line + current-value dot
iou_line, = ax_iou.plot([], [], "-", lw=2.2, color=C2_CALCOLOR, zorder=4)
iou_dot,  = ax_iou.plot([], [], "o", ms=8, color=C2_EMPHTEXT, zorder=6)
# Filled area under curve
fill_collection = None


# ── Animation ─────────────────────────────────────────────────────────
def update(frame_idx):
    global fill_collection

    i = min(frame_idx, N_SLIDE - 1)
    bx = bx_positions[i]

    # Move Box B
    rect_b.set_x(bx)
    rect_b_border.set_x(bx)

    # Intersection geometry
    _, (ix0, iy0, iw, ih) = _compute_2d_iou(bx)
    inter_patch.set_xy((ix0, iy0))
    inter_patch.set_width(iw)
    inter_patch.set_height(ih)

    # IoU curve (progressive reveal up to frame i)
    n = i + 1
    xs = np.arange(n)
    iou_line.set_data(xs, iou_values[:n])
    iou_dot.set_data([i], [iou_values[i]])

    # Fill under curve
    if fill_collection is not None:
        fill_collection.remove()
    fill_collection = ax_iou.fill_between(
        xs, iou_values[:n], alpha=0.12, color=C2_CALCOLOR, zorder=2,
    )

    return []


anim = animation.FuncAnimation(
    fig, update, frames=TOTAL, interval=1000 / FPS, blit=False, repeat=True,
)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved: {OUTPUT}  ({TOTAL} frames, ~{TOTAL / FPS:.1f}s @ {FPS} fps)")
