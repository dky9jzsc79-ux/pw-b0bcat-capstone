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
- **`ground_plane.py`:** Module for Stage 1 (Ground Plane Segmentation).
- **`hazard_detection.py`:** Module for Stages 2, 3, and 4 (Positive and Negative Hazard Detection).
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
    -   Extract the RANSAC logic from the notebook into a function: `segment_ground_plane(pcd, config)`.
    -   It should return `ground_pc`, `non_ground_pc`, `plane_equation`.
4.  **`hazard_detection.py`:**
    -   Extract Stage 2 logic into `pre_cluster_filter(non_ground_pc, plane_equation)`. Returns `positive_points`, `negative_points`.
    -   Extract Stage 3 logic into `detect_positive_hazards(positive_points, config)`. Returns `positive_clusters`.
    -   Extract Stage 4 logic into `detect_negative_hazards(ground_pc, negative_points, config)`. Returns `depth_map`.
5.  **`classification.py`:**
    -   Extract Stage 5 logic into `classify_hazards(positive_clusters, depth_map, plane_equation, config)`. Returns `bounding_boxes`.
6.  **`rendering.py`:**
    -   Create a `renderer` function that runs in a loop, checking the `render_queue` for new data to visualize.

### Step 2: Implement Concurrency in `main.py`

The `consumer` thread in `main.py` will execute the core pipeline logic:

1.  **Loop:** Continuously get the latest frame from the `data_queue`.
2.  **Stage 1:** Call `segment_ground_plane()`.
3.  **Stage 2:** Call `pre_cluster_filter()`.
4.  **Spawn Workers:**
    -   Create a `results_queue`.
    -   Start a worker thread for **Path A (Positive Hazards)**:
        -   Call `detect_positive_hazards()`.
        -   Put the result (`positive_clusters`) into the `results_queue`.
    -   Start a worker thread for **Path B (Negative Hazards)**:
        -   Call `detect_negative_hazards()`.
        -   Put the result (`depth_map`) into the `results_queue`.
5.  **Synchronize:** Wait until two results are in the `results_queue`.
6.  **Stage 5:** Call `classify_hazards()` with the collected results.
7.  **Stage 6:** Put the final renderable data into the `render_queue`.

### Step 3: Update Configuration Management

-   All functions should accept a `config` dictionary as an argument.
-   `main.py` will be responsible for loading `Defaults.json` and passing the relevant parameters to each function.
