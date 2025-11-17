# Pipeline Algorithm Complexity Analysis

This document provides the computational and time complexity (using Big O notation) for the core algorithm in each stage of the spatial intelligence pipeline.

## Variable Definitions

-   `N`: The total number of points in the initial point cloud.
-   `N_ng`: The number of non-ground points after Stage 1.
-   `N_p`: The number of positive (above-plane) points fed into Stage 3.
-   `N_g`: The number of ground points fed into Stage 4.
-   `k`: The number of iterations for RANSAC (a fixed constant, e.g., 1000).
-   `G`: The total number of cells in the 2D grid used for the depth map.

---

## Time Complexity by Stage

### 1. Stage 1: Ground Plane Segmentation (RANSAC)

-   **Algorithm:** `segment_plane` (RANSAC)
-   **Complexity:** **O(k * N)**, which simplifies to **O(N)**.
-   **Explanation:** The RANSAC algorithm runs for a fixed number of iterations (`k`). In each iteration, it must check every one of the `N` points to determine if it is an inlier. Since `k` is a constant configuration parameter, the complexity is effectively linear with respect to the number of input points.

### 2. Stage 2: Pre-cluster Filtering

-   **Algorithm:** Vectorized distance calculation and filtering.
-   **Complexity:** **O(N_ng)**.
-   **Explanation:** This stage performs a single, linear pass over the `N_ng` non-ground points to calculate their distance from the ground plane and separate them.

### 3. Stage 3: Positive Hazard Detection (DBSCAN)

-   **Algorithm:** `cluster_dbscan` (DBSCAN)
-   **Complexity:** Average case is **O(N_p * log(N_p))**.
-   **Explanation:** While a naive DBSCAN implementation is O(N²), optimized versions (like Open3D's) use spatial indexing structures (e.g., k-d trees) to perform efficient neighborhood searches. This brings the average-case time complexity down to `N log N` relative to the `N_p` points being clustered. The worst-case complexity remains O(N_p²), but is unlikely for this type of data.

### 4. Stage 4: Negative Hazard Detection (Hybrid Depth Map)

-   **Algorithm:** Grid quantization, `grey_dilation`, and `distance_transform_edt`.
-   **Complexity:** **O(N_g + G)**.
-   **Explanation:** The performance of this stage is driven by two main factors:
    1.  A linear pass over the `N_g` ground points to place them into the grid (O(N_g)).
    2.  Several image processing operations (dilation, distance transform) whose complexity is linear relative to the number of cells `G` in the grid (O(G)).

### 5. Stage 5: Hazard Classification

-   **Algorithm:** Iteration over clusters and depth map cells.
-   **Complexity:** **O(N_p + G)**.
-   **Explanation:** This final classification stage involves two independent linear scans:
    1.  Iterating through the `G` cells of the depth map to identify craters.
    2.  Iterating through the found clusters and their points (`N_p` total points) to identify rocks.
    The total complexity is the sum of these two operations.
