"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Pair Kaggle lunar renders with ground-truth masks, extract the binary
         large-rock channel, resize, normalize, deterministically split 80/10/10,
         and write TFRecord shards plus manifests.

Expected dataset layout (per Pessia & Jamieson, Kaggle):
    images/render/renderNNNN.png   -- 480x720 RGB renders
    images/clean/cleanNNNN.png     -- (unused; identical content as render)
    images/ground/groundNNNN.png   -- 480x720 RGB masks; channels encode classes

The large-rock channel index is configurable (default: blue, index 2). A
preprocess sanity check confirms the chosen channel is non-empty.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

import numpy as np
import tensorflow as tf
from PIL import Image

from src.utils.io import ensure_dir, load_yaml, write_json


# -----------------------------------------------------------------------------
# Pairing
# -----------------------------------------------------------------------------

_NUM_RE = re.compile(r"(\d+)")


def _stem_id(p: Path) -> str | None:
    m = _NUM_RE.search(p.stem)
    return m.group(1) if m else None


def _read_id_list(path: Path) -> set[str]:
    """Parse ID-list text file; return set of digit-only IDs."""
    ids: set[str] = set()
    if not path.is_file():
        return ids
    for line in path.read_text().splitlines():
        m = _NUM_RE.search(line)
        if m:
            ids.add(m.group(1))
    return ids


def find_pairs(raw_dir: Path, exclude_ids: set[str] | None = None) -> list[tuple[Path, Path, str]]:
    """Return (image_path, mask_path, id) triples found under raw_dir."""
    img_dir_candidates = [raw_dir / "images" / "render", raw_dir / "render"]
    msk_dir_candidates = [raw_dir / "images" / "ground", raw_dir / "ground"]

    img_dir = next((d for d in img_dir_candidates if d.is_dir()), None)
    msk_dir = next((d for d in msk_dir_candidates if d.is_dir()), None)
    if img_dir is None or msk_dir is None:
        sys.exit(f"[preprocess] could not find render/ground dirs under {raw_dir}")

    masks = {_stem_id(p): p for p in msk_dir.glob("*.png") if _stem_id(p)}
    pairs: list[tuple[Path, Path, str]] = []
    n_excluded = 0
    for img in sorted(img_dir.glob("*.png")):
        i = _stem_id(img)
        if i and i in masks:
            if exclude_ids and i in exclude_ids:
                n_excluded += 1
                continue
            pairs.append((img, masks[i], i))
    if not pairs:
        sys.exit(f"[preprocess] no image/mask pairs found under {raw_dir}")
    msg = f"[preprocess] paired {len(pairs)} examples (img: {img_dir}, mask: {msk_dir})"
    if exclude_ids:
        msg += f"; excluded {n_excluded} of {len(exclude_ids)} flagged IDs"
    print(msg)
    return pairs


# -----------------------------------------------------------------------------
# IO helpers
# -----------------------------------------------------------------------------


def _load_image(path: Path, size_hw: tuple[int, int]) -> np.ndarray:
    """Bilinear-resize an RGB image to (H, W, 3) float32 in [0, 1]."""
    img = Image.open(path).convert("RGB").resize((size_hw[1], size_hw[0]), Image.BILINEAR)
    return np.asarray(img, dtype=np.float32) / 255.0


def _load_mask(path: Path, size_hw: tuple[int, int], channel: int) -> np.ndarray:
    """Nearest-resize a mask, threshold the chosen channel, return (H, W, 1) uint8 in {0,1}."""
    msk = Image.open(path).convert("RGB").resize((size_hw[1], size_hw[0]), Image.NEAREST)
    arr = np.asarray(msk, dtype=np.uint8)
    binary = (arr[..., channel] > 127).astype(np.uint8)
    return binary[..., None]


# -----------------------------------------------------------------------------
# TFRecord shards
# -----------------------------------------------------------------------------


def _bytes_feature(value: bytes) -> tf.train.Feature:
    return tf.train.Feature(bytes_list=tf.train.BytesList(value=[value]))


def _example(image: np.ndarray, mask: np.ndarray, ex_id: str) -> tf.train.Example:
    feature = {
        "image": _bytes_feature(image.astype(np.float32).tobytes()),
        "mask": _bytes_feature(mask.astype(np.uint8).tobytes()),
        "id": _bytes_feature(ex_id.encode("utf-8")),
    }
    return tf.train.Example(features=tf.train.Features(feature=feature))


def write_split(
    pairs: list[tuple[Path, Path, str]],
    out_dir: Path,
    size_hw: tuple[int, int],
    mask_channel: int,
    shard_size: int,
    accumulate_stats: bool,
) -> tuple[int, np.ndarray | None, np.ndarray | None]:
    """Write a split's TFRecord shards. Returns (count, sum, sumsq) of pixel stats
    when `accumulate_stats=True`, else (count, None, None)."""
    ensure_dir(out_dir)
    n = len(pairs)
    pixel_sum = np.zeros(3, dtype=np.float64) if accumulate_stats else None
    pixel_sumsq = np.zeros(3, dtype=np.float64) if accumulate_stats else None
    n_pixels = 0

    shard_idx = 0
    writer = None
    for i, (img_path, msk_path, ex_id) in enumerate(pairs):
        if i % shard_size == 0:
            if writer is not None:
                writer.close()
            shard_path = out_dir / f"shard-{shard_idx:05d}.tfrecord"
            writer = tf.io.TFRecordWriter(str(shard_path))
            shard_idx += 1

        img = _load_image(img_path, size_hw)
        msk = _load_mask(msk_path, size_hw, mask_channel)
        if accumulate_stats:
            flat = img.reshape(-1, 3).astype(np.float64)
            pixel_sum += flat.sum(axis=0)
            pixel_sumsq += (flat ** 2).sum(axis=0)
            n_pixels += flat.shape[0]

        writer.write(_example(img, msk, ex_id).SerializeToString())

    if writer is not None:
        writer.close()
    print(f"[preprocess] wrote {n} examples in {shard_idx} shard(s) -> {out_dir}")
    if accumulate_stats:
        mean = pixel_sum / max(n_pixels, 1)
        var = pixel_sumsq / max(n_pixels, 1) - mean ** 2
        return n, mean, np.sqrt(np.clip(var, 0, None))
    return n, None, None


# -----------------------------------------------------------------------------
# Splitting
# -----------------------------------------------------------------------------


def split_pairs(
    pairs: list[tuple[Path, Path, str]],
    fractions: dict,
    seed: int,
) -> dict[str, list[tuple[Path, Path, str]]]:
    rng = random.Random(seed)
    shuffled = pairs[:]
    rng.shuffle(shuffled)
    n = len(shuffled)
    n_train = int(round(fractions["train"] * n))
    n_val = int(round(fractions["val"] * n))
    splits = {
        "train": shuffled[:n_train],
        "val": shuffled[n_train : n_train + n_val],
        "test": shuffled[n_train + n_val :],
    }
    print(f"[preprocess] split sizes: " + ", ".join(f"{k}={len(v)}" for k, v in splits.items()))
    return splits


def write_manifest(split_name: str, items: list[tuple[Path, Path, str]], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"id": i, "image": str(img), "mask": str(msk)} for img, msk, i in items]
    with open(out_dir / f"{split_name}.json", "w") as f:
        json.dump(rows, f, indent=2)


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    ap.add_argument("--in", dest="in_dir", type=Path, default=None)
    ap.add_argument("--out", dest="out_dir", type=Path, default=None)
    ap.add_argument("--smoke", action="store_true", help="Use only the first 8 pairs; write to --out")
    ap.add_argument(
        "--mask-channel",
        type=int,
        default=None,
        help="Index of large-rock channel (overrides config; Pessia & Jamieson convention is 0 / red).",
    )
    args = ap.parse_args()

    cfg = load_yaml(args.config)
    raw_dir = Path(args.in_dir or cfg["data"]["raw_dir"])
    processed_dir = Path(args.out_dir or cfg["data"]["processed_dir"])
    manifest_dir = Path(cfg["data"]["manifest_dir"])
    size_hw = (cfg["input"]["height"], cfg["input"]["width"])
    shard_size = int(cfg["data"]["shard_size"])
    fractions = cfg["data"]["splits"]
    seed = int(cfg["seed"])

    mask_channel = args.mask_channel if args.mask_channel is not None else int(cfg["data"].get("mask_channel", 0))

    exclude_ids: set[str] = set()
    for rel in cfg["data"].get("exclude_id_files", []):
        p = raw_dir / rel if not Path(rel).is_absolute() else Path(rel)
        before = len(exclude_ids)
        exclude_ids |= _read_id_list(p)
        print(f"[preprocess] loaded {len(exclude_ids) - before} IDs from {p}")

    pairs = find_pairs(raw_dir, exclude_ids=exclude_ids or None)

    if args.smoke:
        pairs = pairs[:8]
        size_hw = (128, 128)
        shard_size = 4
        print(f"[preprocess] SMOKE MODE: {len(pairs)} pairs, size {size_hw}, shard {shard_size}")

    splits = split_pairs(pairs, fractions, seed=seed)

    counts = {}
    norm_mean = norm_std = None
    for name in ("train", "val", "test"):
        n, m, s = write_split(
            splits[name],
            processed_dir / name,
            size_hw=size_hw,
            mask_channel=mask_channel,
            shard_size=shard_size,
            accumulate_stats=(name == "train"),
        )
        counts[name] = n
        if name == "train":
            norm_mean, norm_std = m, s
        write_manifest(name, splits[name], manifest_dir)

    norm_stats = {
        "mean": [float(x) for x in (norm_mean if norm_mean is not None else [0.0, 0.0, 0.0])],
        "std": [float(x) for x in (norm_std if norm_std is not None else [1.0, 1.0, 1.0])],
        "size_hw": list(size_hw),
        "mask_channel": mask_channel,
        "counts": counts,
    }
    norm_path = Path(cfg["data"]["norm_stats"]) if not args.smoke else (processed_dir / "norm_stats.json")
    write_json(norm_stats, norm_path)
    print(f"[preprocess] wrote norm stats -> {norm_path}")
    print(f"[preprocess] DONE counts={counts} mean={norm_stats['mean']} std={norm_stats['std']}")

    # Sanity-check grid: 4 random training pairs, side-by-side image + mask
    if not args.smoke:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            rng = random.Random(seed)
            sample = rng.sample(splits["train"], min(4, len(splits["train"])))
            fig, axes = plt.subplots(2, 4, figsize=(16, 8))
            for col, (img_p, msk_p, ex_id) in enumerate(sample):
                img = _load_image(img_p, size_hw)
                msk = _load_mask(msk_p, size_hw, mask_channel)[..., 0]
                axes[0, col].imshow(img)
                axes[0, col].set_title(f"render {ex_id}")
                axes[0, col].axis("off")
                axes[1, col].imshow(msk, cmap="gray", vmin=0, vmax=1)
                axes[1, col].set_title(f"mask ch={mask_channel} (frac={msk.mean():.3f})")
                axes[1, col].axis("off")
            fig_path = Path("outputs/figures/preprocess_check.png")
            ensure_dir(fig_path.parent)
            fig.tight_layout()
            fig.savefig(fig_path, dpi=120)
            plt.close(fig)
            print(f"[preprocess] wrote sanity grid -> {fig_path}")
        except Exception as e:
            print(f"[preprocess] WARN: sanity grid failed: {e}")


if __name__ == "__main__":
    main()
