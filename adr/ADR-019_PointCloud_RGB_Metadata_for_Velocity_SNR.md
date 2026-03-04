# ADR-018: Encode Velocity and SNR in Open3D RGB Channels

**Status:** Accepted  
**Date:** 2026-02-28  
**Deciders:** Radar Development Team

## Context

The UART parser pipeline already extracts:

1. **Velocity** from TLV type 1 (`x, y, z, v`)
2. **SNR/Noise** from TLV type 7 (`snr, noise`)

The spatial-intelligence pipeline currently receives an Open3D `PointCloud` with XYZ points only, and does not consume `pcd.colors`. That leaves the RGB channels available as a lightweight metadata transport path without changing pipeline interfaces.

For downstream smoothing/compensation workflows (especially when ground-plane detections are sparse), we need per-point velocity and SNR values carried alongside coordinates.

## Decision

We will encode per-point metadata into the Open3D color buffer as `float64` values:

1. **Red channel (`R`)** = velocity from TLV type 1
2. **Blue channel (`B`)** = SNR from TLV type 7
3. **Green channel (`G`)** = reserved (`0.0`)

This encoding is applied when converting parsed detections to Open3D `PointCloud` objects in `read_tlv_terminal.py`.

## Technical Details

### Parser Contract

`parser_one_mmw_demo_output_packet()` now returns SNR/Noise arrays again:

- `detectedSNR_array`
- `detectedNoise_array`

TLVs are parsed by iterating all `numTlv` entries and handling:

- TLV type 1: point data (`x, y, z, v`)
- TLV type 7: SNR/Noise (`uint16`, `uint16`)

If TLV type 7 is absent, SNR/Noise arrays default to zeros for all detected objects.

### PointCloud Encoding Contract

When a frame is converted to Open3D:

- `pcd.points` keeps XYZ as before
- `pcd.colors[:, 0]` stores velocity
- `pcd.colors[:, 2]` stores SNR
- `pcd.colors[:, 1]` remains `0.0`

All color payload values are stored as `float64`.

### Files Modified

- `data-link/parser_mmw_demo.py`
- `data-link/read_tlv_terminal.py`
- `data-link/mmw_parse_script.py`

## Consequences

### Benefits

- Adds a per-point metadata channel without changing queue interfaces or PointCloud type.
- Preserves compatibility with existing spatial-intelligence consumers that ignore colors.
- Enables downstream processors to access velocity/SNR for smoothing and compensation logic.

### Drawbacks

- RGB channels are no longer guaranteed to represent display colors in UART-generated clouds.
- Any consumer assuming normalized color values in `[0, 1]` must treat UART frames specially.

## Related ADRs

- ADR-016: DataLink/SpatialIntelligence Merge
- ADR-017: Remove TLV Type 7 (SNR/Noise) Parsing
