"""
Animated GIF: FIFO vs LIFO Buffer — Why LifoQueue Keeps Data Fresh

Side-by-side comparison of a FIFO buffer (processes stale frames first)
vs a LIFO buffer (processes the newest frame, drops stale ones).

Frames arrive from a producer and stack up while the consumer is busy.
The animation shows:
  1. Frames arriving and filling the buffer
  2. The consumer reading — FIFO reads from the bottom (oldest),
     LIFO reads from the top (newest), greying out dropped frames

Context: ADR-003 chose a LifoQueue so the pipeline always processes the
most recent radar frame, preventing latency accumulation.

Output:  end-to-end/plots/gifs/fifo_vs_lifo.gif
Run:     cd end-to-end && python generators/gifs/gif_fifo_vs_lifo.py
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import FancyBboxPatch

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"
C2_TRACK    = "#7332EB"
C2_BOXCOLOR = "#5A6482"
C2_EMPHTEXT = "#BE1E2D"
C2_CLUSTER  = "#3255E1"
C2_EMERALD  = "#64AABE"
C2_TEXTMAIN = "#E6EBF0"

# Derived colors for the animation
COLOR_FRESH   = "#8BC78B"   # green — newest / being read
COLOR_STALE   = "#E88A8A"   # red — stale, waiting
COLOR_DROPPED = "#C8C8C8"   # grey — dropped
COLOR_EMPTY   = "#F0F0F0"   # light grey — empty slot
COLOR_READ    = "#8BC78B"   # green — frame being consumed

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "fifo_vs_lifo.gif"

FPS = 2
DPI = 120
N_SLOTS = 4

# ── Layout constants ──────────────────────────────────────────────────
SLOT_W = 2.8
SLOT_H = 0.7
SLOT_GAP = 0.15
BOX_PAD = 0.3


def _style_ax(ax):
    ax.set_xlim(-0.5, SLOT_W + 0.5)
    total_h = N_SLOTS * (SLOT_H + SLOT_GAP) + 1.5
    ax.set_ylim(-0.8, total_h)
    ax.set_aspect("equal")
    ax.axis("off")


def _draw_slot(ax, x, y, color, label, alpha=1.0, text_color="black"):
    """Draw a single rounded rectangle slot."""
    rect = FancyBboxPatch(
        (x, y), SLOT_W, SLOT_H,
        boxstyle="round,pad=0.08",
        facecolor=color, edgecolor=C2_BOXCOLOR,
        linewidth=1.5, alpha=alpha, zorder=2,
    )
    ax.add_patch(rect)
    ax.text(
        x + SLOT_W / 2, y + SLOT_H / 2, label,
        ha="center", va="center", fontsize=10, fontweight="bold",
        color=text_color, alpha=alpha, zorder=3,
    )
    return rect


# ── Frame sequence (states) ───────────────────────────────────────────
# Each state: list of (presence, color, label) per slot, bottom→top (0→3)
# Plus an optional "arrow" indicator for which slot is being read.

# Phase 1: Frames arrive one by one (frames 0-3 of animation)
# Phase 2: Show all 4 frames present, highlight difference (frame 4)
# Phase 3-5: Consumer reads — FIFO from bottom, LIFO from top

def build_states():
    """Return list of (fifo_slots, lifo_slots, fifo_arrow, lifo_arrow).

    Each *_slots is a list of N_SLOTS tuples: (visible, color, label).
    *_arrow is the slot index being read, or None.
    """
    E = (True, COLOR_EMPTY, "")           # empty
    states = []

    # --- Phase 1: frames arrive one at a time (4 frames) ---
    for n_arrived in range(1, N_SLOTS + 1):
        fifo = []
        lifo = []
        for i in range(N_SLOTS):
            if i < n_arrived:
                frame_num = i + 1
                if i == n_arrived - 1:
                    # newest
                    fifo.append((True, COLOR_FRESH, f"Frame {frame_num}"))
                    lifo.append((True, COLOR_FRESH, f"Frame {frame_num}"))
                else:
                    fifo.append((True, COLOR_STALE, f"Frame {frame_num}"))
                    lifo.append((True, COLOR_STALE, f"Frame {frame_num}"))
            else:
                fifo.append(E)
                lifo.append(E)
        states.append((fifo, lifo, None, None))

    # --- Phase 2: buffer full — mark newest green, rest stale/grey ---
    fifo_full = [
        (True, COLOR_STALE, "Frame 1 (stale)"),
        (True, COLOR_STALE, "Frame 2 (stale)"),
        (True, COLOR_STALE, "Frame 3 (stale)"),
        (True, COLOR_FRESH, "Frame 4 (newest)"),
    ]
    lifo_full = [
        (True, COLOR_STALE, "Frame 1"),
        (True, COLOR_STALE, "Frame 2"),
        (True, COLOR_STALE, "Frame 3"),
        (True, COLOR_FRESH, "Frame 4"),
    ]
    states.append((fifo_full, lifo_full, None, None))

    # --- Phase 3: Consumer reads — FIFO reads slot 0, LIFO reads slot 3 ---
    fifo_read1 = [
        (True, COLOR_READ, "Frame 1 → read"),
        (True, COLOR_STALE, "Frame 2 (stale)"),
        (True, COLOR_STALE, "Frame 3 (stale)"),
        (True, COLOR_FRESH, "Frame 4 (newest)"),
    ]
    lifo_read1 = [
        (True, COLOR_DROPPED, "Frame 1 (dropped)"),
        (True, COLOR_DROPPED, "Frame 2 (dropped)"),
        (True, COLOR_DROPPED, "Frame 3 (dropped)"),
        (True, COLOR_READ, "Frame 4 → read"),
    ]
    states.append((fifo_read1, lifo_read1, 0, 3))

    # --- Phase 4: FIFO reads frame 2, LIFO already done (all dropped) ---
    fifo_read2 = [
        (True, COLOR_DROPPED, "Frame 1 (done)"),
        (True, COLOR_READ, "Frame 2 → read"),
        (True, COLOR_STALE, "Frame 3 (stale)"),
        (True, COLOR_FRESH, "Frame 4 (newest)"),
    ]
    lifo_done = [
        (True, COLOR_DROPPED, "Frame 1 (dropped)"),
        (True, COLOR_DROPPED, "Frame 2 (dropped)"),
        (True, COLOR_DROPPED, "Frame 3 (dropped)"),
        (True, COLOR_DROPPED, "Frame 4 (done)"),
    ]
    states.append((fifo_read2, lifo_done, 1, None))

    # --- Phase 5: Hold final state ---
    states.append((fifo_read2, lifo_done, 1, None))
    states.append((fifo_read2, lifo_done, 1, None))

    return states


STATES = build_states()
N_FRAMES_ANIM = len(STATES)

# ── Figure setup ──────────────────────────────────────────────────────
fig, (ax_fifo, ax_lifo) = plt.subplots(1, 2, figsize=(8, 4.5))
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.4, top=0.88, bottom=0.05, left=0.05, right=0.95)

_style_ax(ax_fifo)
_style_ax(ax_lifo)

# Titles
ax_fifo.set_title("FIFO Buffer", fontsize=14, fontweight="bold",
                   color=C2_BOXCOLOR, pad=12)
ax_lifo.set_title("LIFO Buffer", fontsize=14, fontweight="bold",
                   color=C2_TRACK, pad=12)


def _draw_arrow(ax, slot_idx, side):
    """Draw a small arrow pointing at the slot being read."""
    y = slot_idx * (SLOT_H + SLOT_GAP) + SLOT_H / 2
    if side == "left":
        ax.annotate(
            "", xy=(0, y), xytext=(-0.4, y),
            arrowprops=dict(arrowstyle="->", color=C2_EMPHTEXT, lw=2.5),
            zorder=4,
        )
    else:
        ax.annotate(
            "", xy=(SLOT_W, y), xytext=(SLOT_W + 0.4, y),
            arrowprops=dict(arrowstyle="->", color=C2_EMPHTEXT, lw=2.5),
            zorder=4,
        )


def update(frame_idx):
    ax_fifo.clear()
    ax_lifo.clear()
    _style_ax(ax_fifo)
    _style_ax(ax_lifo)
    ax_fifo.set_title("FIFO Buffer", fontsize=14, fontweight="bold",
                       color=C2_BOXCOLOR, pad=12)
    ax_lifo.set_title("LIFO Buffer", fontsize=14, fontweight="bold",
                       color=C2_TRACK, pad=12)

    fifo_slots, lifo_slots, fifo_arrow, lifo_arrow = STATES[frame_idx]

    for i, (vis, color, label) in enumerate(fifo_slots):
        y = i * (SLOT_H + SLOT_GAP)
        if vis:
            text_col = "#666666" if color == COLOR_DROPPED else "black"
            _draw_slot(ax_fifo, 0, y, color, label,
                       alpha=0.45 if color == COLOR_DROPPED else 1.0,
                       text_color=text_col)
        else:
            _draw_slot(ax_fifo, 0, y, COLOR_EMPTY, "", alpha=0.3)

    for i, (vis, color, label) in enumerate(lifo_slots):
        y = i * (SLOT_H + SLOT_GAP)
        if vis:
            text_col = "#666666" if color == COLOR_DROPPED else "black"
            _draw_slot(ax_lifo, 0, y, color, label,
                       alpha=0.45 if color == COLOR_DROPPED else 1.0,
                       text_color=text_col)
        else:
            _draw_slot(ax_lifo, 0, y, COLOR_EMPTY, "", alpha=0.3)

    if fifo_arrow is not None:
        _draw_arrow(ax_fifo, fifo_arrow, "left")
    if lifo_arrow is not None:
        _draw_arrow(ax_lifo, lifo_arrow, "right")

    return []


anim = animation.FuncAnimation(
    fig, update, frames=N_FRAMES_ANIM, interval=1000 / FPS, blit=False,
)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved → {OUTPUT}")
