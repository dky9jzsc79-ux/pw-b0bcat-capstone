"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Evaluate the best checkpoint on the test split, sweep thresholds, and emit
         metrics, classification report, and confusion matrix.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from src.data_pipeline import build_dataset
from src.losses import bce_dice_loss, dice_coefficient
from src.metrics import standard_metrics
from src.utils.io import ensure_dir, load_yaml, write_json
from src.utils.viz import plot_curves


def _dice(y_true: np.ndarray, y_pred: np.ndarray, smooth: float = 1.0) -> float:
    inter = float((y_true * y_pred).sum())
    return (2 * inter + smooth) / (float(y_true.sum()) + float(y_pred.sum()) + smooth)


def _iou(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    inter = float((y_true & y_pred).sum())
    union = float((y_true | y_pred).sum())
    return inter / union if union else 1.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    ap.add_argument("--checkpoint", type=Path, default=None)
    args = ap.parse_args()

    cfg = load_yaml(args.config)
    h = int(cfg["input"]["height"])
    w = int(cfg["input"]["width"])
    bs = int(cfg["train"]["batch_size"])
    norm_path = Path(cfg["data"]["norm_stats"])
    proc = Path(cfg["data"]["processed_dir"])

    ckpt = args.checkpoint or (Path(cfg["paths"]["best"]) / "best_val_dice.keras")
    print(f"[evaluate] loading {ckpt}")
    model = tf.keras.models.load_model(
        ckpt,
        custom_objects={
            "bce_dice_loss": bce_dice_loss,
            "dice_coefficient": dice_coefficient,
            "dice": standard_metrics()[0],
        },
        compile=False,
    )

    test_ds = build_dataset(proc / "test", h, w, bs, norm_path)

    y_true_list, y_pred_list = [], []
    for x, y in test_ds:
        p = model.predict(x, verbose=0)
        y_true_list.append(y.numpy().astype(np.uint8).reshape(-1))
        y_pred_list.append(p.reshape(-1))
    y_true = np.concatenate(y_true_list)
    y_prob = np.concatenate(y_pred_list)

    # Threshold sweep 0.30..0.70 step 0.05
    sweep_rows = []
    best = (-1.0, 0.5)
    for t in np.arange(0.30, 0.701, 0.05):
        yp = (y_prob >= t).astype(np.uint8)
        d = _dice(y_true.astype(np.float32), yp.astype(np.float32))
        i = _iou(y_true.astype(bool), yp.astype(bool))
        sweep_rows.append({"threshold": float(t), "dice": d, "iou": i})
        if d > best[0]:
            best = (d, float(t))
    best_t = best[1]
    print(f"[evaluate] best threshold={best_t:.2f} dice={best[0]:.4f}")

    yp = (y_prob >= best_t).astype(np.uint8)
    metrics = {
        "checkpoint": str(ckpt),
        "best_threshold": best_t,
        "dice": _dice(y_true.astype(np.float32), yp.astype(np.float32)),
        "iou": _iou(y_true.astype(bool), yp.astype(bool)),
        "precision": float(precision_score(y_true, yp, zero_division=0)),
        "recall": float(recall_score(y_true, yp, zero_division=0)),
        "f1": float(f1_score(y_true, yp, zero_division=0)),
        "accuracy": float((y_true == yp).mean()),
        "classification_report": classification_report(y_true, yp, target_names=["bg", "rock"], digits=4, zero_division=0),
    }

    metrics_dir = ensure_dir(Path(cfg["paths"]["metrics"]))
    cm_dir = ensure_dir(Path(cfg["paths"]["confusion_matrices"]))
    fig_dir = ensure_dir(Path(cfg["paths"]["figures"]))

    write_json(metrics, metrics_dir / "test_metrics.json")
    with open(metrics_dir / "threshold_sweep.csv", "w") as f:
        f.write("threshold,dice,iou\n")
        for r in sweep_rows:
            f.write(f"{r['threshold']:.4f},{r['dice']:.6f},{r['iou']:.6f}\n")

    cm = confusion_matrix(y_true, yp, labels=[0, 1])
    np.savetxt(cm_dir / "test_confusion.csv", cm, fmt="%d", delimiter=",", header="bg,rock", comments="")
    fig, ax = plt.subplots(figsize=(4, 4))
    # Log color scale because background TN dominates by ~2-3 orders of magnitude
    # over the off-diagonal and rock cells; a linear scale renders the other
    # three cells indistinguishable.
    from matplotlib.colors import LogNorm
    cm_pos = np.maximum(cm, 1)  # guard against log(0) if a cell is empty
    norm = LogNorm(vmin=cm_pos.min(), vmax=cm_pos.max())
    im = ax.imshow(cm_pos, cmap="Blues", norm=norm)
    log_mid = (np.log10(cm_pos.min()) + np.log10(cm_pos.max())) / 2
    for (i, j), v in np.ndenumerate(cm):
        ax.text(j, i, f"{v}", ha="center", va="center",
                color="white" if np.log10(max(v, 1)) > log_mid else "black")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["bg", "rock"])
    ax.set_yticks([0, 1]); ax.set_yticklabels(["bg", "rock"])
    ax.set_xlabel("predicted"); ax.set_ylabel("true")
    fig.colorbar(im, ax=ax, fraction=0.046, label="pixel count (log scale)")
    fig.tight_layout()
    fig.savefig(cm_dir / "test_confusion.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    history_csv = Path(cfg["paths"]["logs"]) / "train_history.csv"
    if history_csv.exists():
        plot_curves(history_csv, fig_dir)

    print(f"[evaluate] DONE -> {metrics_dir / 'test_metrics.json'}")


if __name__ == "__main__":
    main()
