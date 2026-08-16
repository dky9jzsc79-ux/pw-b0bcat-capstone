"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Generate qualitative segmentation overlay grids from the test split and
         the unlabeled real_moon_images subset.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import tensorflow as tf
from PIL import Image

from src.data_pipeline import build_dataset
from src.losses import bce_dice_loss, dice_coefficient
from src.metrics import standard_metrics
from src.utils.io import ensure_dir, load_yaml, read_json
from src.utils.viz import overlay_mask, save_grid


def _denormalize(img: np.ndarray, mean, std) -> np.ndarray:
    return np.clip(img * std + mean, 0.0, 1.0)


def _predict_real(model, image_paths, h, w, mean, std, threshold: float):
    rows = []
    for p in image_paths:
        img = np.asarray(Image.open(p).convert("RGB").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
        x = (img - mean) / std
        prob = model.predict(x[None, ...], verbose=0)[0, ..., 0]
        mask = (prob >= threshold).astype(np.uint8)
        rows.append([img, mask, overlay_mask(img, mask)])
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    ap.add_argument("--checkpoint", type=Path, default=None)
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--real-dir", type=Path, default=Path("data/processed/real"))
    args = ap.parse_args()

    cfg = load_yaml(args.config)
    h = int(cfg["input"]["height"])
    w = int(cfg["input"]["width"])
    bs = int(cfg["train"]["batch_size"])
    norm = read_json(cfg["data"]["norm_stats"])
    mean = np.array(norm["mean"], dtype=np.float32)
    std = np.array([max(s, 1e-6) for s in norm["std"]], dtype=np.float32)

    threshold = args.threshold
    if threshold is None:
        m_path = Path(cfg["paths"]["metrics"]) / "test_metrics.json"
        threshold = float(read_json(m_path)["best_threshold"]) if m_path.exists() else 0.5
    print(f"[infer] threshold={threshold}")

    ckpt = args.checkpoint or (Path(cfg["paths"]["best"]) / "best_val_dice.keras")
    model = tf.keras.models.load_model(
        ckpt,
        custom_objects={
            "bce_dice_loss": bce_dice_loss,
            "dice_coefficient": dice_coefficient,
            "dice": standard_metrics()[0],
        },
        compile=False,
    )

    overlays_dir = ensure_dir(Path(cfg["paths"]["overlays"]))

    # Test grid: input | GT | pred | overlay
    test_ds = build_dataset(Path(cfg["data"]["processed_dir"]) / "test", h, w, bs, Path(cfg["data"]["norm_stats"]))
    rows = []
    for x, y in test_ds.take(args.n):
        probs = model.predict(x, verbose=0)
        for k in range(min(args.n - len(rows), x.shape[0])):
            img_n = x[k].numpy()
            img = _denormalize(img_n, mean, std)
            gt = y[k].numpy().astype(np.uint8).squeeze()
            pred = (probs[k, ..., 0] >= threshold).astype(np.uint8)
            rows.append([img, gt, pred, overlay_mask(img, pred)])
            if len(rows) >= args.n:
                break
        if len(rows) >= args.n:
            break
    save_grid(rows, ["input", "GT", "pred", "overlay"], overlays_dir / "test_grid.png")
    print(f"[infer] wrote {overlays_dir / 'test_grid.png'}")

    # Real grid: input | pred | overlay
    real_dir = args.real_dir
    if real_dir.is_dir():
        real_paths = sorted(p for p in real_dir.glob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg"})[: args.n]
        if real_paths:
            real_rows = _predict_real(model, real_paths, h, w, mean, std, threshold)
            save_grid(real_rows, ["input", "pred", "overlay"], overlays_dir / "real_grid.png")
            print(f"[infer] wrote {overlays_dir / 'real_grid.png'}")
        else:
            print(f"[infer] no real images found in {real_dir}")
    else:
        print(f"[infer] real dir {real_dir} not present; skipping real grid")


if __name__ == "__main__":
    main()
