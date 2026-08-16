"""
Animated GIF: LTV Rock Approach — Washout-Avoidance Dimming

Demonstrates the lighting-array plugin's distance-dimming behaviour in
ECLIPSED solar state.  As the LTV drives toward a rock (forward distance
decreasing), the low-angle spotlights dim their PWM proportionally to
avoid retroreflective washout on the rock surface.

  - Left panel:  top-down view (X vs Y).  The LTV is at origin; the rock
                 drifts toward the vehicle (simulating approach).  Two
                 light-beam cones emanate from the LTV's low-spot pair,
                 their opacity tracks PWM intensity.  The rock's AABB is
                 drawn as a filled box.
  - Right panel: 2D front-chassis schematic with the 8 light indicators.
                 Active lights glow yellow with radius & opacity proportional
                 to PWM; inactive lights stay dark gray.

Solar state: ECLIPSED (sun_angle_deg = 20°), so the LTV's shadow falls
forward.  The plugin fires low_spot_l/r with distance-dimmed PWM.

Output:  end-to-end/plots/gifs/ltv_approach_dimming.gif
Run:     cd end-to-end && python generators/gifs/gif_ltv_approach_dimming.py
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
from matplotlib.patches import FancyArrowPatch, Wedge, Circle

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

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "ltv_approach_dimming.gif"

# ── Import the real lighting plugin ───────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent / "lighting-array"))
from light_array_plugin import compute_light_states, ALL_LIGHTS, LIGHT_PAIRS

# ── Config ────────────────────────────────────────────────────────────
N_FRAMES = 40
FPS = 12
HOLD_FRAMES = 18          # freeze on last frame
TOTAL = N_FRAMES + HOLD_FRAMES
SUN_ANGLE = 20.0          # ECLIPSED state
MAX_RANGE = 30.0

# Rock trajectory: starts at Y=28 m, approaches to Y=2 m
ROCK_Y_START = 28.0
ROCK_Y_END = 2.0
ROCK_X = 0.3              # slightly off-centre
ROCK_HALF_W = 0.6
ROCK_HALF_D = 0.7
ROCK_HALF_H = 0.4


def _rock_bbox(y_center):
    """Build a bbox dict the plugin expects."""
    return {
        "type": "rock",
        "center": [ROCK_X, y_center, 0.0],
        "size": [ROCK_HALF_W * 2, ROCK_HALF_D * 2, ROCK_HALF_H * 2],
        "min_bound": [ROCK_X - ROCK_HALF_W, y_center - ROCK_HALF_D, -ROCK_HALF_H],
        "max_bound": [ROCK_X + ROCK_HALF_W, y_center + ROCK_HALF_D,  ROCK_HALF_H],
    }


# Pre-compute rock positions and light states for each frame
rock_ys = np.linspace(ROCK_Y_START, ROCK_Y_END, N_FRAMES)
frame_bboxes = [_rock_bbox(y) for y in rock_ys]
frame_lights = [compute_light_states([bb], SUN_ANGLE, MAX_RANGE) for bb in frame_bboxes]


# ── Axis styling ──────────────────────────────────────────────────────
def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)


# ── Light-indicator positions on the chassis schematic ────────────────
# Chassis drawn as a rectangle; lights placed at named positions.
CHASSIS_W = 3.0
CHASSIS_H = 2.0

# Positions (x, y) on the schematic — front of LTV faces up
LIGHT_POS = {
    "high_spot_l":   (-1.0,  0.7),
    "high_spot_r":   ( 1.0,  0.7),
    "low_spot_l":    (-1.2,  0.0),
    "low_spot_r":    ( 1.2,  0.0),
    "far_flood_l":   (-0.6,  0.7),
    "far_flood_r":   ( 0.6,  0.7),
    "close_flood_l": (-0.6, -0.3),
    "close_flood_r": ( 0.6, -0.3),
}

LIGHT_LABELS = {
    "high_spot_l": "HS-L", "high_spot_r": "HS-R",
    "low_spot_l": "LS-L",  "low_spot_r": "LS-R",
    "far_flood_l": "FF-L", "far_flood_r": "FF-R",
    "close_flood_l": "CF-L", "close_flood_r": "CF-R",
}


# ── Build figure ──────────────────────────────────────────────────────
fig, (ax_top, ax_dash) = plt.subplots(1, 2, figsize=(11, 5.5),
                                       gridspec_kw={"width_ratios": [1.3, 1]})
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.30, left=0.07, right=0.95, top=0.90, bottom=0.10)

# -- Left pane: top-down approach view ---------------------------------
ax_top.set_xlim(-5, 5)
ax_top.set_ylim(-2, 32)
ax_top.set_xlabel("X  (lateral, m)", fontsize=10)
ax_top.set_ylabel("Y  (forward, m)", fontsize=10)
_style_ax(ax_top)

# Static: LTV body (triangle pointing up)
ltv_tri = plt.Polygon([[-0.6, -0.3], [0.6, -0.3], [0.0, 0.8]],
                       closed=True, fc=C2_SENSOR, ec="black", lw=1.2, zorder=5)
ax_top.add_patch(ltv_tri)

# Mutable artists: rock box, two beam wedges, distance line
rock_patch = patches.Rectangle((0, 0), 1, 1,
                                fc=C2_EMPHTEXT, ec="black", lw=1.2, alpha=0.85, zorder=4)
ax_top.add_patch(rock_patch)

beam_l = patches.Wedge((-0.4, 0.0), 1, 70, 100, fc=C2_CALCOLOR, alpha=0.0, zorder=2)
beam_r = patches.Wedge(( 0.4, 0.0), 1, 80, 110, fc=C2_CALCOLOR, alpha=0.0, zorder=2)
ax_top.add_patch(beam_l)
ax_top.add_patch(beam_r)

# Shadow region (grey wedge in front of LTV — the eclipsed shadow)
shadow_patch = patches.Wedge((0.0, 0.0), 32, 60, 120, fc="black", alpha=0.06, zorder=1)
ax_top.add_patch(shadow_patch)

# -- Right pane: hardware dashboard ------------------------------------
ax_dash.set_xlim(-2.2, 2.2)
ax_dash.set_ylim(-1.5, 2.0)
ax_dash.set_aspect("equal")
ax_dash.axis("off")

# Chassis outline
chassis_rect = patches.FancyBboxPatch((-CHASSIS_W / 2, -CHASSIS_H / 2),
                                       CHASSIS_W, CHASSIS_H,
                                       boxstyle="round,pad=0.15",
                                       fc="#F0F0F0", ec=C2_BOXCOLOR, lw=2)
ax_dash.add_patch(chassis_rect)

# "FRONT" indicator
ax_dash.annotate("FRONT", xy=(0, CHASSIS_H / 2 + 0.18), ha="center", va="bottom",
                 fontsize=8, color=C2_BOXCOLOR, fontstyle="italic")

# Light indicators — two layers: outer glow circle (changes) + inner dot
glow_circles = {}
pct_texts = {}
for name in ALL_LIGHTS:
    x, y = LIGHT_POS[name]
    # Outer glow (initially invisible)
    glow = Circle((x, y), 0.28, fc="#FFD54F", ec="none", alpha=0.0, zorder=3)
    ax_dash.add_patch(glow)
    glow_circles[name] = glow
    # Inner dot
    dot = Circle((x, y), 0.10, fc="#555555", ec="black", lw=0.6, zorder=4)
    ax_dash.add_patch(dot)
    # Label below
    ax_dash.text(x, y - 0.45, LIGHT_LABELS[name], ha="center", va="top",
                 fontsize=6, color="black", fontweight="bold")
    # PWM percentage above
    txt = ax_dash.text(x, y + 0.38, "", ha="center", va="bottom",
                       fontsize=7, color=C2_EMPHTEXT, fontweight="bold")
    pct_texts[name] = txt


# ── Animation update ──────────────────────────────────────────────────
def update(i):
    idx = min(i, N_FRAMES - 1)
    bb = frame_bboxes[idx]
    ls = frame_lights[idx]
    y_c = bb["center"][1]

    # -- Update rock position ------------------------------------------
    rock_patch.set_xy((ROCK_X - ROCK_HALF_W, y_c - ROCK_HALF_D))
    rock_patch.set_width(ROCK_HALF_W * 2)
    rock_patch.set_height(ROCK_HALF_D * 2)

    # -- Update beam wedges --------------------------------------------
    pwm_low = ls["low_spot_l"]          # same for L and R
    beam_len = max(y_c * 0.9, 1.0)     # beam reaches toward rock

    # Remove old wedges and redraw (Wedge doesn't support set_r easily)
    beam_l.set_visible(False)
    beam_r.set_visible(False)

    # Draw new beams as filled polygons (triangle fan)
    for art in list(ax_top.patches):
        if getattr(art, "_is_beam", False):
            art.remove()

    if pwm_low > 0.01:
        for x_origin, ang_lo, ang_hi in [(-0.4, 80, 100), (0.4, 80, 100)]:
            angles = np.linspace(np.radians(ang_lo), np.radians(ang_hi), 20)
            xs = [x_origin] + [x_origin + beam_len * np.cos(a) for a in angles] + [x_origin]
            ys = [0.3]      + [0.3      + beam_len * np.sin(a) for a in angles] + [0.3]
            tri = plt.Polygon(list(zip(xs, ys)), closed=True,
                              fc=C2_CALCOLOR, ec="none",
                              alpha=pwm_low * 0.35, zorder=2)
            tri._is_beam = True
            ax_top.add_patch(tri)

    # -- Update dashboard glow -----------------------------------------
    for name in ALL_LIGHTS:
        pwm = ls[name]
        glow = glow_circles[name]
        txt = pct_texts[name]
        if pwm > 0.01:
            glow.set_alpha(pwm * 0.7)
            glow.set_radius(0.15 + pwm * 0.20)
            txt.set_text(f"{int(round(pwm * 100))}%")
        else:
            glow.set_alpha(0.0)
            glow.set_radius(0.15)
            txt.set_text("")

    return []


# ── Render ────────────────────────────────────────────────────────────
anim = animation.FuncAnimation(fig, update, frames=TOTAL,
                                interval=1000 / FPS, blit=False)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved → {OUTPUT}  ({TOTAL} frames @ {FPS} fps ≈ {TOTAL / FPS:.1f}s)")
