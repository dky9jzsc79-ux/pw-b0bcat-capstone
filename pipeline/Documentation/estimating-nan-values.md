In Stage 4, NaN values in the depth map are handled in a multi-step process to distinguish between estimated values before grey dilation and inferred values after. Here's a breakdown:

### Estimating NaN Values Before Grey Dilation

1.  **Initial Height Map Creation**: A 2D height map is generated from the ground points. This map has `NaN` (Not a Number) values in grid cells where there are no ground points, such as in a crater.

2.  **Adding Partial Measurements**: The `negative_points` (points below the ground plane, likely part of a crater) are projected onto this height map. This fills some of the `NaN` holes with actual measured depth data.

3.  **Plane-Based Estimation for Dilation**: Before applying grey dilation, the remaining `NaN` cells in the height map are filled with estimated height values. These estimates are calculated from the **RANSAC ground plane equation** found in Stage 1. This step is crucial because it provides a realistic ground surface for the grey dilation to work on, preventing the grid artifacts that were previously an issue.

At this point, the `NaN` values have been replaced with *estimates* based on the surrounding ground plane.

### Inferring Values in the Final Depth Map

1.  **Baseline Map and Initial Depth Calculation**: A `baseline_map` is created using `grey_dilation` on the filled height map. The initial depth map is then calculated as `depth_map = baseline_map - height_map`.

2.  **Inference of Remaining Unmeasured Areas**: Even after the steps above, some cells in the final depth map might still be `NaN` if they were too far from any measurements. The depth for these remaining `NaN` areas is **inferred** using one of two methods:
    *   **Nearest Neighbor**: The algorithm uses a distance transform (`distance_transform_edt`) to find the nearest valid depth value from a neighboring cell and assigns that value to the `NaN` cell.
    *   **Default Value**: If a `NaN` cell has no measured neighbors to draw from, it is assigned a default small depth value (`depth_threshold + epsilon`), ensuring there are no `NaN`s in the final output.

In summary, the key difference is:
*   **Before grey dilation**, `NaN`s are *estimated* using the global ground plane equation to create a complete surface.
*   **In the final depth map**, any remaining `NaN`s have their depth *inferred* from local, measured neighbor cells or a default value.
