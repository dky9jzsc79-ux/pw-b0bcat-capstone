# **Spatial Intelligence Pipeline - Architecture Overview**

This document provides a comprehensive overview of the implemented PointCloud processing pipeline architecture. It reflects the current state of the codebase as of Phase 4 (Production Readiness).

## **High-Level Architecture**

The system is a multi-stage, concurrent pipeline designed to process 3D PointCloud data for hazard detection. It is optimized for the Raspberry Pi 5, targeting a 4Hz refresh rate.

### **Core Components**

1.  **Entry Point (`main.py`)**: The CLI interface that launches the pipeline in various modes (single-frame, continuous, GUI, etc.).
2.  **Orchestrator (`pipeline/manager.py`)**: The central logic that coordinates the execution of pipeline stages for a single frame.
3.  **Runners (`pipeline/runners.py`)**: Manages the execution loops, threading models (producer-consumer), and integration with the GUI.
4.  **Data Producer (`pipeline/data_producer.py`)**: Generates PointCloud frames, simulating sensor input or reading from files.
5.  **Pipeline Stages**: Modular Python files in `pipeline/` implementing specific algorithms.
6.  **Interface (`interface/`)**: Visualization and control systems, including an integrated Tkinter/Matplotlib GUI.

## **Pipeline Stages**

The processing logic is divided into 6 sequential and parallel stages.

### **Stage 1: Ground Plane Segmentation**
*   **File**: `pipeline/ground_plane.py`
*   **Function**: `segment_and_filter`
*   **Goal**: Separate the ground from obstacles.
*   **Algorithm**: RANSAC (Random Sample Consensus) via Open3D.
*   **Key Logic**:
    *   Fits a plane to the point cloud.
    *   **Reliability Check**: If inlier ratio < 75%, the frame is rejected (`GroundPlaneReliabilityError`).
*   **Outputs**: `ground_PC`, `non_ground_PC`, `plane_equation`.

### **Stage 2: Pre-cluster Filtering**
*   **File**: `pipeline/ground_plane.py` (integrated into `segment_and_filter`)
*   **Goal**: Categorize non-ground points.
*   **Logic**:
    *   Calculates signed distance of points from the ground plane.
    *   **Positive Points**: Above the plane (potential rocks/obstacles).
    *   **Negative Points**: Below the plane (potential craters/drop-offs).
*   **Outputs**: `positive_PC`, `negative_PC`.

### **Stage 3: Positive Hazard Detection (Parallel)**
*   **File**: `pipeline/hazard_detection.py`
*   **Function**: `detect_positive_hazards`
*   **Goal**: Identify distinct objects above ground.
*   **Algorithm**: DBSCAN (Density-Based Spatial Clustering of Applications with Noise).
*   **Logic**:
    *   Clusters `positive_PC` points based on density.
    *   Separates noise from valid clusters.
*   **Outputs**: `cluster_list` (list of PointClouds), `noise_PC`.

### **Stage 4: Negative Hazard Detection (Parallel)**
*   **File**: `pipeline/hazard_detection.py`
*   **Function**: `detect_negative_hazards`
*   **Goal**: Identify depressions and drop-offs.
*   **Algorithm**: Hybrid Depth Map.
*   **Logic**:
    *   Projects `ground_PC` and `negative_PC` onto a 2D grid.
    *   Calculates depth relative to the estimated ground plane.
    *   Uses morphological operations (greyscale dilation) to infer depth in occluded areas.
*   **Outputs**: `depth_map` (1D array), `grid_meta` (metadata for reconstruction).

### **Stage 5: Hazard Classification**
*   **File**: `pipeline/classification.py`
*   **Function**: `classify_hazards`
*   **Goal**: Analyze and bound detected hazards.
*   **Logic**:
    *   Computes Axis-Aligned Bounding Boxes (AABB) for positive clusters.
    *   Analyzes depth map regions for negative hazards (implementation evolving).
    *   Aggregates all hazard data.
*   **Outputs**: `bounding_box_list`, `hazard_summary`.

### **Stage 6: Output Generation**
*   **File**: `pipeline/rendering.py`
*   **Function**: `generate_render_dict`
*   **Goal**: Package data for consumption/visualization.
*   **Logic**:
    *   Compiles all PointClouds, bounding boxes, and metadata into a single dictionary.
    *   This dictionary is the standard contract between the pipeline and any UI/Consumer.
*   **Outputs**: `render_dict`.

## **Concurrency Model**

The system employs a multi-level concurrency strategy to maximize throughput.

### **1. Producer-Consumer Pattern (Frame Level)**
*   **Implemented in**: `pipeline/runners.py`
*   **Producer Thread**:
    *   Runs `FrameProducer.run_threaded`.
    *   Generates/Reads frames and pushes them to a `data_queue`.
    *   Handles frame rate timing.
*   **Consumer (Main) Thread**:
    *   Pulls frames from `data_queue`.
    *   Passes frames to `process_frame`.
    *   Updates the GUI/Visualization.

### **2. Parallel Stage Execution (Intra-Frame Level)**
*   **Implemented in**: `pipeline/manager.py`
*   **Mechanism**: Python `threading` module.
*   **Flow**:
    1.  Stage 1 & 2 run sequentially (dependency for split).
    2.  **Fork**: Two worker threads are spawned:
        *   `Stage3-PositiveHazards`
        *   `Stage4-NegativeHazards`
    3.  **Join**: Main thread waits for both to complete.
    4.  Stage 5 & 6 run sequentially (require aggregated results).

## **Configuration System**

*   **Files**:
    *   `Defaults.json`: Hardcoded baseline parameters.
    *   `Parameters.json`: Runtime configurable parameters.
*   **Loader**: `pipeline/config_loader.py` merges Defaults and Parameters.
*   **Dynamic Updates**: The GUI writes to `Parameters.json` atomically. The pipeline reloads this configuration periodically (default: every 5 seconds) or on-demand, allowing real-time tuning without restarting.

## **Visualization & Interface**

*   **Integrated GUI (`interface/integrated_gui.py`)**:
    *   Uses `tkinter` for window management and controls.
    *   Embeds `matplotlib` for 2D/3D visualization of the `render_dict`.
    *   Provides sliders and inputs to modify `Parameters.json`.
*   **Streaming GUI (`interface/streaming_gui.py`)**:
    *   Specialized version for the continuous producer-consumer mode.
    *   Updates visualization in real-time as frames are processed.

## **Data Flow Summary**

```
[FrameProducer] 
      | (Queue)
      v
[Consumer/Runner] -> [pipeline/manager.py]
                            |
                            v
                    [Stage 1: Ground Plane]
                            |
            +---------------+---------------+
            |                               |
    [Stage 2: Filter]               (Ground PC)
            |                               |
    +-------+-------+                       |
    |               |                       |
(Positive PC)  (Negative PC)                |
    |               |                       |
    v               v                       v
[Stage 3: Pos] [Stage 4: Neg] <-------------+
    |               |
    +-------+-------+
            |
            v
    [Stage 5: Classify]
            |
            v
    [Stage 6: Render]
            |
            v
      {render_dict} -> [GUI / Network / Log]
```
