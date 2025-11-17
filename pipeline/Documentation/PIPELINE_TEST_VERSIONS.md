# Refactoring `pipeline-test.ipynb` for a Coding Agent

This document outlines two refactored versions of the `pipeline-test.ipynb` notebook. The goal is to create two distinct test files for a coding agent to implement, each with a specific focus. The original notebook will be renamed to `pipeline-test-original.ipynb`.

## Version 1: Performance Analysis Notebook (`pipeline-test-performance.ipynb`)

This version focuses on instrumentation and performance metrics. It removes all 3D visualizations and explanatory plotting to create a streamlined test that measures execution time and data flow between pipeline stages.

### Key Changes from `pipeline-test.ipynb`:

1.  **Remove All Visualization Cells:** All cells that generate graphical output (both Open3D and Matplotlib) will be removed. This includes:
    *   `Visualize Test Data` (cell `2268b558`)
    *   `Visualize Positive Hazards` (cell `211fd42a`)
    *   `Demonstrate DBSCAN Parameters` (cell `beecd784`)
    *   All `matplotlib` plotting cells within Stage 4 (`ccd0d3d1`, `8301b03c`, `adbc2382`, `189ca2c6`, `7ab770bc`, `f49b0a38`).

2.  **Add Performance Timers:** At the beginning and end of each pipeline stage (Stages 1-5), add code to record the timestamp. Calculate and print the duration for each stage.

    *   **Example (Stage 1):**
        ```python
        import time
        stage1_start = time.time()
        # ... Stage 1 code ...
        stage1_duration = time.time() - stage1_start
        print(f"Stage 1 execution time: {stage1_duration:.4f} seconds")
        ```

3.  **Add Data Flow Metrics:** After each stage, add code to print the size and shape of the data being passed to the next stage.

    *   **Example (Output of Stage 1):**
        ```python
        # ... after splitting into ground_PC and non_ground_PC
        print(f"Data to Stage 4: ground_PC ({len(ground_PC.points)} points)")
        print(f"Data to Stage 2: non_ground_PC ({len(non_ground_PC.points)} points)")
        ```
    *   **Example (Output of Stage 4):**
        ```python
        # ... after creating depth_map_array
        import sys
        print(f"Data to Stage 5: depth_map_array (shape: {depth_map_array.shape}, size: {depth_map_array.nbytes} bytes)")
        ```

### New Filename Structure:
*   `pipeline-test.ipynb` -> `pipeline-test-original.ipynb`
*   New notebook -> `pipeline-test-performance.ipynb`

## Version 2: Algorithm Explanation Notebook (`pipeline-test-algorithm-explanation.ipynb`)

This version focuses on explaining the *how* and *why* of the algorithms used in the pipeline. It removes high-level 3D visualizations in favor of more detailed, explanatory content similar to the deep-dive visualizations in Stage 4 of the original notebook.

### Key Changes from `pipeline-test.ipynb`:

1.  **Remove High-Level 3D Visualizations:**
    *   Remove the `Visualize Positive Hazards` cell (`211fd42a`). This is a simple visualization of the final clusters.
    *   Modify the `Demonstrate DBSCAN Parameters` cell (`beecd784`):
        *   Keep the textual explanation and the calculations (pairwise distances, core points analysis).
        *   Remove the final 3D visualization code block that uses `o3d.visualization.draw_geometries`. The goal is to explain the parameters with text and numbers, not just a picture.

2.  **Enhance Algorithm Explanations:** Add new markdown cells to explain the core concepts of algorithms in other stages, similar to the detailed breakdown provided for Stage 4.

    *   **New Cell (Before Stage 1):** Add a markdown cell explaining the RANSAC algorithm.
        *   **Content Idea:** Explain what `distance_threshold`, `ransac_n`, and `num_iterations` mean. Describe how RANSAC iteratively finds the best-fit plane and classifies points as inliers or outliers. Explain why it's robust to outliers (like our rock cluster).

    *   **New Cell (Before Stage 3):** Add a markdown cell explaining DBSCAN in more detail.
        *   **Content Idea:** Define `eps` and `min_points` conceptually. Explain the concepts of core points, border points, and noise points. Walk through how the algorithm starts with a point, finds its neighbors within `eps`, and expands the cluster if the `min_points` condition is met. This will complement the existing "Demonstrate DBSCAN Parameters" cell.

### New Filename Structure:
*   `pipeline-test.ipynb` -> `pipeline-test-original.ipynb`
*   New notebook -> `pipeline-test-algorithm-explanation.ipynb`
