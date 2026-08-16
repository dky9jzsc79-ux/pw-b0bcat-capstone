"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: TFRecord parsing, normalization, and tf.data input pipelines for train/val/test.
"""

from __future__ import annotations

from pathlib import Path

import tensorflow as tf

from src.utils.io import read_json

_FEATURE_SPEC = {
    "image": tf.io.FixedLenFeature([], tf.string),
    "mask": tf.io.FixedLenFeature([], tf.string),
    "id": tf.io.FixedLenFeature([], tf.string),
}


def _make_parser(height: int, width: int):
    def parse(example_proto):
        feats = tf.io.parse_single_example(example_proto, _FEATURE_SPEC)
        image = tf.io.decode_raw(feats["image"], tf.float32)
        image = tf.reshape(image, (height, width, 3))
        mask = tf.io.decode_raw(feats["mask"], tf.uint8)
        mask = tf.reshape(mask, (height, width, 1))
        mask = tf.cast(mask, tf.float32)
        return image, mask

    return parse


def _augment(image, mask, cfg):
    if cfg.get("hflip", False):
        do = tf.random.uniform([]) < 0.5
        image = tf.cond(do, lambda: tf.image.flip_left_right(image), lambda: image)
        mask = tf.cond(do, lambda: tf.image.flip_left_right(mask), lambda: mask)
    if cfg.get("vflip", False):
        do = tf.random.uniform([]) < 0.5
        image = tf.cond(do, lambda: tf.image.flip_up_down(image), lambda: image)
        mask = tf.cond(do, lambda: tf.image.flip_up_down(mask), lambda: mask)
    if cfg.get("rot90", False):
        k = tf.random.uniform([], minval=0, maxval=4, dtype=tf.int32)
        image = tf.image.rot90(image, k=k)
        mask = tf.image.rot90(mask, k=k)
    bd = float(cfg.get("brightness_delta", 0.0))
    if bd > 0:
        image = tf.image.random_brightness(image, max_delta=bd)
    cr = cfg.get("contrast_range", None)
    if cr:
        image = tf.image.random_contrast(image, lower=cr[0], upper=cr[1])
    image = tf.clip_by_value(image, 0.0, 1.0)
    return image, mask


def _normalize(image, mask, mean, std):
    image = (image - mean) / std
    return image, mask


def build_dataset(
    split_dir: Path,
    height: int,
    width: int,
    batch_size: int,
    norm_stats_path: Path,
    shuffle: bool = False,
    shuffle_buffer: int = 1024,
    augment_cfg: dict | None = None,
    repeat: bool = False,
) -> tf.data.Dataset:
    files = sorted(str(p) for p in Path(split_dir).glob("shard-*.tfrecord"))
    if not files:
        raise FileNotFoundError(f"No TFRecord shards under {split_dir}")
    norm = read_json(norm_stats_path)
    mean = tf.constant(norm["mean"], dtype=tf.float32)
    std = tf.constant([max(s, 1e-6) for s in norm["std"]], dtype=tf.float32)

    ds = tf.data.TFRecordDataset(files, num_parallel_reads=tf.data.AUTOTUNE)
    ds = ds.map(_make_parser(height, width), num_parallel_calls=tf.data.AUTOTUNE)
    if shuffle:
        ds = ds.shuffle(shuffle_buffer, reshuffle_each_iteration=True)
    if augment_cfg and augment_cfg.get("enable", False):
        ds = ds.map(lambda i, m: _augment(i, m, augment_cfg), num_parallel_calls=tf.data.AUTOTUNE)
    ds = ds.map(lambda i, m: _normalize(i, m, mean, std), num_parallel_calls=tf.data.AUTOTUNE)
    if repeat:
        ds = ds.repeat()
    ds = ds.batch(batch_size).prefetch(tf.data.AUTOTUNE)
    return ds


def count_examples(split_dir: Path) -> int:
    files = sorted(str(p) for p in Path(split_dir).glob("shard-*.tfrecord"))
    n = 0
    for _ in tf.data.TFRecordDataset(files):
        n += 1
    return n
