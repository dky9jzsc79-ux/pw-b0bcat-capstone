"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Plot helpers for training curves and qualitative segmentation overlays.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def overlay_mask(image: np.ndarray, mask: np.ndarray, color=(1.0, 0.2, 0.2), alpha: float = 0.45) -> np.ndarray:
    """Blend a binary `mask` over an RGB `image` (both float in [0,1])."""
    img = image.copy()
    if img.dtype != np.float32 and img.dtype != np.float64:
        img = img.astype(np.float32) / 255.0
    m = mask.astype(bool).squeeze()
    overlay = img.copy()
    for c in range(3):
        overlay[..., c] = np.where(m, (1 - alpha) * img[..., c] + alpha * color[c], img[..., c])
    return np.clip(overlay, 0.0, 1.0)


def save_grid(rows: list[list[np.ndarray]], titles: list[str], out_path: str | Path) -> None:
    """Save a grid of images. `rows` is a list of rows; each row is a list of images."""
    n_rows = len(rows)
    n_cols = len(rows[0])
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(3 * n_cols, 3 * n_rows))
    if n_rows == 1:
        axes = np.array([axes])
    for i, row in enumerate(rows):
        for j, img in enumerate(row):
            ax = axes[i][j]
            if img.ndim == 2 or (img.ndim == 3 and img.shape[-1] == 1):
                ax.imshow(np.squeeze(img), cmap="gray", vmin=0, vmax=1)
            else:
                ax.imshow(img)
            ax.set_axis_off()
            if i == 0 and j < len(titles):
                ax.set_title(titles[j], fontsize=10)
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def plot_curves(history_csv: str | Path, out_dir: str | Path) -> None:
    """Render loss / dice / iou curves from a Keras CSVLogger file."""
    import csv

    with open(history_csv, newline="") as f:
        reader = csv.DictReader(f)
        cols: dict[str, list[float]] = {k: [] for k in reader.fieldnames or []}
        for row in reader:
            for k, v in row.items():
                cols[k].append(float(v))

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    epochs = cols.get("epoch", [])
    pairs = [
        ("loss", "val_loss", "loss_curves.png"),
        ("dice", "val_dice", "dice_curves.png"),
        ("mean_io_u", "val_mean_io_u", "iou_curves.png"),
    ]
    for train_key, val_key, fname in pairs:
        if train_key not in cols:
            continue
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(epochs, cols[train_key], label=train_key)
        if val_key in cols:
            ax.plot(epochs, cols[val_key], label=val_key)
        ax.set_xlabel("epoch")
        ax.set_ylabel(train_key)
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / fname, dpi=140, bbox_inches="tight")
        plt.close(fig)
