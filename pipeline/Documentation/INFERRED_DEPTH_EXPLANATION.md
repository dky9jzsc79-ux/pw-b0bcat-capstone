# Depth Map NaN Inferencing Strategy

This document explains the strategy used to infer depth values for `NaN` (Not a Number) cells in the negative hazard detection pipeline. This is a critical step to ensure that unmeasured areas, such as the bottom of a crater that is in a radar shadow, are correctly identified as hazardous.

## High-Level Goal

The primary objective is to fill the `NaN` "holes" in the depth map with realistic depth values. The core assumption is that an unmeasured area within a depression is at least as deep as its closest measured edge.

## Methodology: Nearest Neighbor Propagation

The inference process uses a "nearest neighbor" propagation technique, implemented with SciPy's `distance_transform_edt` function.

### Step-by-Step Process

1.  **Initial Depth Map Creation:**
    *   A height map is generated from the ground point cloud. This map contains `NaN` values wherever the ground was not measured (i.e., inside craters).
    *   A `baseline_map` representing the safe ground level is created using grey dilation.
    *   An initial `depth_map` is calculated as `baseline_map - height_map`. This map now contains valid depth measurements at the crater edges but has `NaN` values in the unmeasured interior.

2.  **Finding the Nearest Measured Neighbor:**
    *   For every cell in the `depth_map` that contains a `NaN` value, the `distance_transform_edt` function is used.
    *   This function efficiently finds the `(x, y)` grid coordinates of the **closest cell that has a valid (non-NaN) depth value**.

3.  **Propagating the Depth Value:**
    *   The depth value from the identified "nearest measured neighbor" is then copied into the `NaN` cell.
    *   This process is repeated for all `NaN` cells.

### Outcome

This technique effectively "smears" or propagates the known depth from the visible edges of a crater across its entire unmeasured interior. For example, if the measured edge of a crater is 5cm deep, the entire `NaN` hole connected to that edge will be filled with a 5cm depth. This ensures the full geometry of the hazard is captured for classification.

### Fallback Mechanism

A safety mechanism is included: in the rare event that a `NaN` cell has no measured neighbors anywhere on the map, it is assigned a default hazardous depth (`depth_threshold` + a small epsilon) to ensure it is flagged as a potential hazard.
