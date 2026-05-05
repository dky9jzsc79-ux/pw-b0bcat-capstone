"""
Animated GIF: Exponential Moving Average (EMA) — Visual Explainer

A noisy 1D signal (simulating a bounding-box Y-bound jittering across
frames due to radar noise) is smoothed with two different alpha values
side-by-side:

  Left panel:   alpha = 0.3  (heavy smoothing — slow to react)
  Right panel:  alpha = 0.8  (light smoothing — responsive)

Raw measurements appear as dots; the EMA-smoothed line builds up
frame-by-frame so the viewer sees the filter in action.

Context: TrackedHazard.update() in hazard_tracker.py applies EMA on
min_bound / max_bound each frame.  This GIF teaches *how* the alpha
parameter controls the smoothing behaviour.

Output:  end-to-end/plots/gifs/ema_explainer.gif
Run:     cd end-to-end && python generators/gifs/gif_ema_explainer.py
"""

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.animation as animation

# ── Poster C2 palette ─────────────────────────────────────────────────
C2_CALCOLOR = "#0AA0C8"   # bright teal — raw signal
C2_TRACK    = "#7332EB"   # vivid violet — smoothed line
C2_BOXCOLOR = "#5A6482"   # slate blue — grid/spines
C2_EMPHTEXT = "#BE1E2D"   # NASA red — emphasis
C2_CLUSTER  = "#3255E1"   # vivid blue
C2_EMERALD  = "#64AABE"

# ── Output ────────────────────────────────────────────────────────────
PLOT_DIR = Path(__file__).resolve().parent.parent.parent / "plots" / "gifs"
PLOT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = PLOT_DIR / "ema_explainer.gif"

FPS = 8
DPI = 120

# ── Generate noisy signal ────────────────────────────────────────────
# Simulate a bounding-box Y-bound that drifts slowly with radar jitter.
np.random.seed(42)
N_FRAMES = 40
HOLD = 20
TOTAL = N_FRAMES + HOLD

# Ground-truth: slow sinusoidal drift (object approaching + slight sway)
t = np.arange(N_FRAMES, dtype=float)
true_signal = 2.8 - 0.03 * t + 0.15 * np.sin(t * 0.4)

# Noisy measurements
noise = np.random.normal(0, 0.12, N_FRAMES)
# Add a couple of larger outlier-like jumps
noise[12] += 0.35
noise[25] -= 0.30
raw_signal = true_signal + noise

# Pre-compute EMA for two alpha values
ALPHAS = [0.3, 0.8]
ALPHA_LABELS = ["\u03b1 = 0.3  (heavy smoothing)", "\u03b1 = 0.8  (responsive)"]
SMOOTH_COLORS = [C2_TRACK, C2_EMPHTEXT]

ema_signals = {}
for alpha in ALPHAS:
    ema = np.zeros(N_FRAMES)
    ema[0] = raw_signal[0]
    for i in range(1, N_FRAMES):
        ema[i] = alpha * raw_signal[i] + (1 - alpha) * ema[i - 1]
    ema_signals[alpha] = ema


# ── Styling ───────────────────────────────────────────────────────────
def _style_ax(ax):
    ax.tick_params(axis="both", labelsize=9, colors="black")
    ax.grid(True, alpha=0.15, color=C2_BOXCOLOR, linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color(C2_BOXCOLOR)
        spine.set_linewidth(1.0)


# ── Figure (two side-by-side panels) ─────────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
fig.patch.set_facecolor("white")
fig.subplots_adjust(wspace=0.12, left=0.07, right=0.97, top=0.88, bottom=0.13)

y_lo = min(raw_signal) - 0.3
y_hi = max(raw_signal) + 0.3

# Set up each panel
raw_dots = []
ema_lines = []
ema_dots = []
fill_collections = [None, None]

for idx, (ax, alpha) in enumerate(zip(axes, ALPHAS)):
    ax.set_xlim(-1, N_FRAMES + 1)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xlabel("Frame", fontsize=10)
    if idx == 0:
        ax.set_ylabel("Y Bound  (m)", fontsize=10)
    ax.set_title(ALPHA_LABELS[idx], fontsize=12, fontweight="bold")
    _style_ax(ax)

    # Raw measurement dots (progressive)
    dots, = ax.plot([], [], "o", ms=5, color=C2_CALCOLOR, alpha=0.45, zorder=3)
    raw_dots.append(dots)

    # EMA smooth line (progressive)
    line, = ax.plot([], [], "-", lw=2.8, color=SMOOTH_COLORS[idx], zorder=5)
    ema_lines.append(line)

    # Current EMA value dot
    dot, = ax.plot([], [], "o", ms=9, color=SMOOTH_COLORS[idx], zorder=6)
    ema_dots.append(dot)


# ── Animation ─────────────────────────────────────────────────────────
def update(frame_idx):
    i = min(frame_idx, N_FRAMES - 1)
    n = i + 1
    xs = t[:n]

    for idx, alpha in enumerate(ALPHAS):
        ax = axes[idx]
        ema = ema_signals[alpha]

        # Raw dots up to current frame
        raw_dots[idx].set_data(xs, raw_signal[:n])

        # Smoothed line up to current frame
        ema_lines[idx].set_data(xs, ema[:n])

        # Current-value dot
        ema_dots[idx].set_data([t[i]], [ema[i]])

        # Fill between raw and smoothed to show the "correction"
        if fill_collections[idx] is not None:
            fill_collections[idx].remove()
        fill_collections[idx] = ax.fill_between(
            xs, raw_signal[:n], ema[:n],
            alpha=0.10, color=SMOOTH_COLORS[idx], zorder=2,
        )

    return []


anim = animation.FuncAnimation(
    fig, update, frames=TOTAL, interval=1000 / FPS, blit=False, repeat=True,
)
anim.save(str(OUTPUT), writer="pillow", fps=FPS,
          savefig_kwargs={"facecolor": fig.get_facecolor()})
plt.close(fig)
print(f"Saved: {OUTPUT}  ({TOTAL} frames, ~{TOTAL / FPS:.1f}s @ {FPS} fps)")
