"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Train the lunar large-rock segmentation CNN with mixed-precision and standard callbacks.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import tensorflow as tf

from src.data_pipeline import build_dataset, count_examples
from src.losses import bce_dice_loss
from src.metrics import standard_metrics
from src.model import build_model
from src.utils.io import ensure_dir, load_yaml


def _maybe_enable_mixed_precision(enabled: bool) -> None:
    if not enabled:
        return
    try:
        from tensorflow.keras import mixed_precision

        mixed_precision.set_global_policy("mixed_float16")
        print("[train] mixed precision enabled (mixed_float16)")
    except Exception as e:
        print(f"[train] mixed precision unavailable: {e}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    ap.add_argument("--tag", type=str, default="baseline", help="Run tag used in checkpoint filenames")
    args = ap.parse_args()

    cfg = load_yaml(args.config)
    tf.random.set_seed(int(cfg["seed"]))

    h = int(cfg["input"]["height"])
    w = int(cfg["input"]["width"])
    bs = int(cfg["train"]["batch_size"])
    epochs = int(cfg["train"]["epochs"])
    lr = float(cfg["train"]["learning_rate"])
    norm_path = Path(cfg["data"]["norm_stats"])
    proc = Path(cfg["data"]["processed_dir"])

    _maybe_enable_mixed_precision(bool(cfg["train"]["mixed_precision"]))

    train_ds = build_dataset(
        proc / "train", h, w, bs, norm_path,
        shuffle=True, shuffle_buffer=int(cfg["train"]["shuffle_buffer"]),
        augment_cfg=cfg["augment"], repeat=True,
    )
    val_ds = build_dataset(proc / "val", h, w, bs, norm_path)

    n_train = count_examples(proc / "train")
    steps_per_epoch = max(1, n_train // bs)
    print(f"[train] n_train={n_train} steps_per_epoch={steps_per_epoch}")

    model = build_model((h, w, 3), dropout=float(cfg["model"]["dropout"]))
    opt = tf.keras.optimizers.Adam(learning_rate=lr)
    model.compile(optimizer=opt, loss=bce_dice_loss, metrics=standard_metrics())
    model.summary(print_fn=print)

    ckpt_dir = ensure_dir(Path(cfg["paths"]["checkpoints"]))
    best_dir = ensure_dir(Path(cfg["paths"]["best"]))
    log_dir = ensure_dir(Path(cfg["paths"]["logs"]))

    cbs = [
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(best_dir / "best_val_dice.keras"),
            monitor="val_dice", mode="max", save_best_only=True, verbose=1,
        ),
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(ckpt_dir / (args.tag + "_epoch{epoch:03d}.keras")),
            save_best_only=False, save_weights_only=False, verbose=0,
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_dice", mode="max",
            factor=float(cfg["train"]["callbacks"]["reduce_lr_factor"]),
            patience=int(cfg["train"]["callbacks"]["reduce_lr_patience"]),
            min_lr=float(cfg["train"]["callbacks"]["min_lr"]), verbose=1,
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_dice", mode="max",
            patience=int(cfg["train"]["callbacks"]["early_stopping_patience"]),
            restore_best_weights=True, verbose=1,
        ),
        tf.keras.callbacks.CSVLogger(str(log_dir / "train_history.csv"), append=False),
    ]

    model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=epochs,
        steps_per_epoch=steps_per_epoch,
        callbacks=cbs,
        verbose=2,
    )
    print("[train] DONE")


if __name__ == "__main__":
    main()
