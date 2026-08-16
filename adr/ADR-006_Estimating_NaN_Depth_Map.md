# **ADR-006: Negative Hazard Depth Map Generation**

**Status: Superseded by [ADR-021](ADR-021_Baseline_Plane_Differential_Analysis.md) (2026-05-18)**

The depth-map / `grey_dilation` / NaN-inference machinery described here is no longer in the active pipeline. Crater detection is now performed by running DBSCAN on the below-baseline subset produced by `segment_by_plane()`. References in this ADR to `pipeline/Documentation/*.md` files no longer exist. See ADR-021 for the current approach.

Date: 2025-11-16
Deciders: Mason
Domain: Software

## **Context**

The initial implementation of the "Stage 4: Negative Hazard Detection" algorithm produced a depth map with severe grid-like visual artifacts. The root cause was identified in how `NaN` (Not a Number) values, representing unmeasured areas like the inside of a crater, were handled. The naive approach of filling these `NaN` cells with a large negative placeholder value (e.g., -999.0) before applying `grey_dilation` resulted in sharp, physically unrealistic boundaries in the computed depth map, rendering it useless for hazard classification.

## **Decision**

We decided to adopt a multi-step strategy to handle `NaN` values, ensuring a physically plausible depth map. The process distinguishes between *estimating* values for a complete surface before dilation and *inferring* depth in the final map.

### **Technical Details**

1.  **Plane-Based Estimation for Dilation:** Before applying `grey_dilation`, any `NaN` cells in the initial 2D height map are filled with *estimated* height values. These estimates are calculated using the global RANSAC ground plane equation derived from Stage 1. This provides a complete, realistic ground surface for the dilation operation to work on, preventing the creation of artifacts.
2.  **Nearest-Neighbor Inference for Final Depth:** After the initial depth map is calculated (`depth = baseline - height`), any remaining `NaN` values (for areas far from any measurement) have their depth *inferred*. This is achieved by using SciPy's `distance_transform_edt` to find the nearest valid (non-NaN) depth value from a neighboring cell and propagating that value into the `NaN` cell. This effectively "smears" the known depth from the edge of a crater across its unmeasured interior.
3.  **Fallback Mechanism:** In the rare case that a `NaN` cell has no valid neighbors, it is assigned a default hazardous depth to ensure it is flagged correctly.

## **Alternatives Considered**

*   **Option A: Large Negative Placeholder Value:**
    *   **Description:** The original implementation replaced `NaN` values with a placeholder like -999.0 before the `grey_dilation` step.
    *   **Rejection Reason:** This approach was explicitly rejected because it was the direct cause of the grid artifacts. As documented in `GREY_DILATION_ARTIFACT_FIX.md`, the `grey_dilation` (a max filter) would create sharp boundaries between the real ground height (~0.0m) and the artificial placeholder (-999.0m). This led to nonsensical depth calculations and a corrupted final depth map.

## **Consequences**

*   **Positive:**
    *   **Artifact Elimination:** This method completely resolves the grid artifact issue, producing a smooth, continuous, and physically realistic depth map.
    *   **Improved Hazard Detection:** By intelligently inferring the depth of unseen areas based on their measured surroundings, the algorithm can accurately identify the full extent of negative hazards like craters, rather than just their visible edges.

*   **Negative:**
    *   **Increased Algorithm Complexity:** The logic for Stage 4 in `pipeline/hazard_detection.py` is more complex. It now involves multiple distinct phases of `NaN` handling: initial projection of negative points, plane-based estimation, grey dilation, and final nearest-neighbor inference. This makes the stage harder to understand and maintain.

## **References**

*   `pipeline/Documentation/GREY_DILATION_ARTIFACT_FIX.md`
*   `pipeline/Documentation/INFERRED_DEPTH_EXPLANATION.md`
*   `pipeline/Documentation/estimating-nan-values.md`
*   `pipeline/hazard_detection.py` (`detect_negative_hazards` function)
