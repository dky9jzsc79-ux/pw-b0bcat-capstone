"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Keras-compatible segmentation metrics (Dice, MeanIoU, Precision, Recall).
"""

from __future__ import annotations

import tensorflow as tf
from tensorflow.keras import backend as K


def dice(y_true, y_pred, smooth: float = 1.0):
    """Hard-thresholded Dice for monitoring (threshold 0.5)."""
    y_true_f = K.cast(K.flatten(y_true), tf.float32)
    y_pred_f = K.cast(K.flatten(K.cast(y_pred > 0.5, tf.float32)), tf.float32)
    intersection = K.sum(y_true_f * y_pred_f)
    return (2.0 * intersection + smooth) / (K.sum(y_true_f) + K.sum(y_pred_f) + smooth)


class BinaryMeanIoU(tf.keras.metrics.MeanIoU):
    """MeanIoU(num_classes=2) that thresholds sigmoid outputs at 0.5."""

    def __init__(self, threshold: float = 0.5, name: str = "mean_io_u", **kwargs):
        super().__init__(num_classes=2, name=name, **kwargs)
        self.threshold = threshold

    def update_state(self, y_true, y_pred, sample_weight=None):
        y_pred_b = tf.cast(y_pred > self.threshold, tf.int32)
        y_true_b = tf.cast(y_true > 0.5, tf.int32)
        return super().update_state(y_true_b, y_pred_b, sample_weight)


def standard_metrics():
    """Metrics used for training/validation monitoring."""
    return [
        dice,
        BinaryMeanIoU(name="mean_io_u"),
        tf.keras.metrics.Precision(name="precision", thresholds=0.5),
        tf.keras.metrics.Recall(name="recall", thresholds=0.5),
        tf.keras.metrics.BinaryAccuracy(name="binary_accuracy", threshold=0.5),
    ]
