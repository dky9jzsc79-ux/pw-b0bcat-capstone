"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Custom 4-stage encoder-decoder CNN for binary lunar large-rock segmentation.

Architecture:
- Encoder stages: 32, 64, 128, 256 filters, each (Conv-BN-ReLU)x2 + MaxPool 2x2.
- Bottleneck: 512 filters (Conv-BN-ReLU)x2 with Dropout(0.3).
- Decoder: mirrored Conv2DTranspose upsampling + skip concat from each encoder stage.
- Head: Conv 1x1 -> sigmoid producing a single-channel rock-probability map.
"""

from __future__ import annotations

from tensorflow.keras import layers, models


def _conv_block(x, filters: int, name: str):
    x = layers.Conv2D(filters, 3, padding="same", use_bias=False, name=f"{name}_conv1")(x)
    x = layers.BatchNormalization(name=f"{name}_bn1")(x)
    x = layers.ReLU(name=f"{name}_relu1")(x)
    x = layers.Conv2D(filters, 3, padding="same", use_bias=False, name=f"{name}_conv2")(x)
    x = layers.BatchNormalization(name=f"{name}_bn2")(x)
    x = layers.ReLU(name=f"{name}_relu2")(x)
    return x


def _encoder_stage(x, filters: int, name: str):
    feat = _conv_block(x, filters, name=name)
    pooled = layers.MaxPool2D(2, name=f"{name}_pool")(feat)
    return feat, pooled


def _decoder_stage(x, skip, filters: int, name: str):
    x = layers.Conv2DTranspose(filters, 2, strides=2, padding="same", name=f"{name}_up")(x)
    x = layers.Concatenate(name=f"{name}_concat")([x, skip])
    x = _conv_block(x, filters, name=name)
    return x


def build_model(input_shape=(256, 256, 3), dropout: float = 0.3) -> models.Model:
    """Build the encoder-decoder model. Output shape = (..., 1) sigmoid."""
    inputs = layers.Input(shape=input_shape, name="input")

    s1, p1 = _encoder_stage(inputs, 32, name="enc1")
    s2, p2 = _encoder_stage(p1, 64, name="enc2")
    s3, p3 = _encoder_stage(p2, 128, name="enc3")
    s4, p4 = _encoder_stage(p3, 256, name="enc4")

    b = _conv_block(p4, 512, name="bottleneck")
    b = layers.Dropout(dropout, name="bottleneck_dropout")(b)

    d4 = _decoder_stage(b, s4, 256, name="dec4")
    d3 = _decoder_stage(d4, s3, 128, name="dec3")
    d2 = _decoder_stage(d3, s2, 64, name="dec2")
    d1 = _decoder_stage(d2, s1, 32, name="dec1")

    # Force the head output to float32 so mixed-precision training stays numerically stable.
    logits = layers.Conv2D(1, 1, padding="same", name="head_conv")(d1)
    outputs = layers.Activation("sigmoid", dtype="float32", name="sigmoid")(logits)

    return models.Model(inputs=inputs, outputs=outputs, name="lunar_seg_unet")


if __name__ == "__main__":
    m = build_model((256, 256, 3))
    m.summary()
