# Refactoring Plan: Notebook to Production Pipeline

## 1. Objective

This plan outlines the process of refactoring the `pipeline-test.ipynb` notebook into a multi-threaded, production-style Python application. The goal is to create a modular, concurrent pipeline that processes a stream of PointCloud data as specified in `pipeline/PLAN.md`.

## 2. Target File Structure

The final project structure will be:

```
/Users/msmith/pw-b0bcat/
├── pipeline/
│   ├── __init__.py
│   ├── classification.py
│   ├── data_producer.py
│   ├── ground_plane.py
│   ├── hazard_detection.py
│   ├── main.py
│   └── rendering.py
├── Defaults.json
├── ... (other files)
```

- **`data_producer.py`:** Simulates the hardware interface, producing PointCloud frames and pushing them to a queue.
- **`main.py`:** The main application entry point. Manages threads and orchestrates the pipeline flow.
- **`ground_plane.py`:** Module for Stages 1 & 2 (Ground Plane Segmentation and Pre-cluster Filtering). Outputs: ground_PC, positive_points_PC, negative_points_PC, plane_equation.
- **`hazard_detection.py`:** Module for Stages 3 and 4 (Positive and Negative Hazard Detection). Contains two independent functions that run in parallel worker threads.
- **`classification.py`:** Module for Stage 5 (Hazard Classification).
- **`rendering.py`:** Module for Stage 6 (Visualization).

## 3. Refactoring Steps

### Step 1: Create New Files and Functions

1.  **`data_producer.py`:**
    -   Create a `producer` function that continuously loads `golden_test_data.pcd` (to simulate a stream) and puts it into a shared `data_queue`.
2.  **`main.py`:**
    -   This will be the orchestrator.
    -   Initialize shared queues: `data_queue`, `render_queue`.
    -   Start the `producer` thread from `data_producer.py`.
    -   Start the `consumer` thread (defined within `main.py`).
    -   Start the `renderer` thread from `rendering.py`.
3.  **`ground_plane.py`:**
    -   Combine Stages 1 & 2 logic into `segment_and_filter(pcd, config)`.
    -   **Stage 1**: Perform RANSAC ground plane segmentation, reliability check (75% inlier ratio), split into ground_PC and non_ground_PC.
    -   **Stage 2**: Filter non_ground_PC by signed distance from plane into positive_points_PC (above) and negative_points_PC (below).
    -   **Returns**: `ground_pc`, `positive_points_pc`, `negative_points_pc`, `plane_equation`.
4.  **`hazard_detection.py`:**
    -   Extract Stage 3 logic into `detect_positive_hazards(positive_points_pc, config)`.
        -   Runs DBSCAN clustering on positive points.
        -   Returns `positive_cluster_list` (list of PointCloud objects) and `noise_pc`.
    -   Extract Stage 4 logic into `detect_negative_hazards(ground_pc, negative_points_pc, config)`.
        -   Hybrid depth map generation: quantize ground, add partial measurements, grey_dilation baseline, infer unseen depths.
        -   Returns `depth_map_array` (1D NumPy array).
5.  **`classification.py`:**
    -   Extract Stage 5 logic into `classify_hazards(positive_cluster_list, depth_map_array, plane_equation, config)`.
    -   Analyze slope, rocks (bounding boxes), and craters (depth threshold).
    -   Returns `bounding_box_list` and hazard metadata.
6.  **`rendering.py`:**
    -   Create a `renderer` function that runs in a loop, checking the `render_queue` for new data to visualize.

### Step 2: Implement Concurrency in `main.py`

The `consumer` thread in `main.py` will execute the core pipeline logic:

1.  **Loop:** Continuously get the latest frame from the `data_queue`.
2.  **Sequential Pre-processing (Stages 1 & 2):**
    -   Call `ground_plane.segment_and_filter(pcd, config)` to get:
        -   `ground_pc` (for Stage 4 and rendering)
        -   `positive_points_pc` (for Stage 3)
        -   `negative_points_pc` (for Stage 4)
        -   `plane_equation` (for Stage 5)
3.  **Spawn Parallel Worker Threads:**
    -   Create a `results_queue` for synchronization.
    -   Start **Worker Thread A** (Stage 3 - Positive Hazard Detection):
        -   Call `detect_positive_hazards(positive_points_pc, config)`.
        -   Returns: `positive_cluster_list`, `noise_pc`.
        -   Put result tuple `('positive', positive_cluster_list, noise_pc)` into `results_queue`.
    -   Start **Worker Thread B** (Stage 4 - Negative Hazard Detection):
        -   Call `detect_negative_hazards(ground_pc, negative_points_pc, config)`.
        -   Returns: `depth_map_array`.
        -   Put result tuple `('negative', depth_map_array)` into `results_queue`.
4.  **Synchronize:** Wait until both worker threads complete (collect 2 results from `results_queue`).
5.  **Sequential Post-processing (Stage 5):**
    -   Call `classify_hazards(positive_cluster_list, depth_map_array, plane_equation, config)`.
    -   Returns: `bounding_box_list` and hazard metadata.
6.  **Stage 6 - Output Generation:**
    -   Assemble `RENDER_DICTIONARY` with: `ground_pc`, `noise_pc`, `bounding_box_list`.
    -   Put the `RENDER_DICTIONARY` into the `render_queue`.

### Step 3: Update Configuration Management

-   **Configuration Flow:**
    1.  `Defaults.json` contains the baseline configuration (RANSAC, DBSCAN, thresholds).
    2.  On startup, `main.py` loads `Defaults.json` and writes it to `Parameters.json`.
    3.  Interface code can modify `Parameters.json` at runtime to adjust pipeline behavior.
    4.  Each frame processing cycle, `main.py` reads `Parameters.json` to get current config.
-   **Function Signatures:**
    -   All pipeline functions accept a `config` dictionary as an argument.
    -   `main.py` is responsible for:
        -   Initializing `Parameters.json` from `Defaults.json` on first run.
        -   Reading `Parameters.json` before each frame processing cycle.
        -   Passing the config dictionary to all stage functions.
-   **Interface Integration:**
    -   External interface subsystem reads/writes `Parameters.json` to communicate with pipeline.
    -   No direct coupling between interface code and pipeline modules.
