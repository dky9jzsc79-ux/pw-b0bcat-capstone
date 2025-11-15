# Pipeline Test Plan

This document outlines the testing strategy for the Spatial Intelligence Pipeline, categorized by objective.

## **Concurrency**

*   **Objective:** Ensure parallel stages execute correctly and synchronize before the classification stage.
*   **Pass Criteria:**
    *   The positive hazard path (Stages 2 & 3) and negative hazard path (Stage 4) run concurrently.
    *   Stage 5 (Hazard Classification) only begins after both paths have completed and their results are available.

## **Stage 1: Ground Plane Segmentation**

*   **Objective:** Separate the main PointCloud frame into `ground` and `non-ground` PointClouds.
*   **Pass Criteria:**
    *   For a valid frame, the inlier ratio must be `>= 0.75`.
    *   For an invalid frame (e.g., highly irregular terrain), the inlier ratio is `< 0.75`, an error is logged, and the pipeline for that frame is terminated.
    *   The `ground PointCloud` accurately represents the ground plane, and the `non-ground PointCloud` contains all other points.

## **Stage 2: Pre-cluster Filtering**

*   **Objective:** Isolate potential positive and negative hazards from the `non-ground` PointCloud.
*   **Pass Criteria:**
    *   The `positive_points_PC` contains only points located above the ground plane.
    *   The `negative_points_PC` contains only points located below the ground plane.

## **Stage 3: Positive Hazard Detection**

*   **Objective:** Group points above the ground plane into a list of potential hazards (e.g., rocks).
*   **Pass Criteria:**
    *   The DBSCAN algorithm correctly groups dense point clouds into a `positive_cluster_list`.
    *   Points not belonging to any cluster are correctly identified as `noise_PC`.

## **Stage4: Negative Hazard Detection**

*   **Objective:** Create a 1D depth map to identify craters and drop-offs.
*   **Pass Criteria:**
    *   The `depth_map_array` accurately represents depressions in the `ground PointCloud`.
    *   Areas with missing data (e.g., radar shadows) are inferred as potential hazards.

## **Stage 5: Hazard Classification**

*   **Objective:** Analyze the outputs from previous stages to identify and classify hazards.
*   **Pass Criteria:**
    *   Bounding boxes are created for all positive and negative hazards that meet the defined size, depth, and width criteria.
    *   The overall ground slope is correctly classified (e.g., "Steep Incline").

## **Stage 6: Rendering**

*   **Objective:** Display the processed data to the operator.
*   **Pass Criteria:**
    *   The visualizer correctly displays the ground, noise points, and color-coded bounding boxes for identified hazards.
    *   The display maintains a consistent frame rate, re-rendering the previous frame if no new data is available.
