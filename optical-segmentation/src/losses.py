"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Combined BCE + Dice loss for binary lunar large-rock segmentation.
"""

from __future__ import annotations

import tensorflow as tf
from tensorflow.keras import backend as K


def dice_coefficient(y_true, y_pred, smooth: float = 1.0):
    """Sorensen-Dice coefficient for soft binary masks."""
    y_true_f = K.cast(K.flatten(y_true), tf.float32)
    y_pred_f = K.cast(K.flatten(y_pred), tf.float32)
    intersection = K.sum(y_true_f * y_pred_f)
    return (2.0 * intersection + smooth) / (K.sum(y_true_f) + K.sum(y_pred_f) + smooth)


def dice_loss(y_true, y_pred, smooth: float = 1.0):
    return 1.0 - dice_coefficient(y_true, y_pred, smooth=smooth)


def bce_dice_loss(y_true, y_pred):
    """0.5 * BCE + 0.5 * (1 - Dice), per the project proposal."""
    bce = tf.keras.losses.binary_crossentropy(y_true, y_pred)
    bce = K.mean(bce)
    return 0.5 * bce + 0.5 * dice_loss(y_true, y_pred, smooth=1.0)
