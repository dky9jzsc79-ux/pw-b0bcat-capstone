# **Spatial Intelligence Pipeline - Technical Plan**

This document outlines the step-by-step technical plan for the PointCloud processing pipeline, based on the product specification.

## **High-Level Pipeline**

The system is a multi-stage pipeline that consumes PointCloud frames and produces a graphic display of classified hazards. To minimize latency, the pipeline is designed to execute independent stages in parallel.

1. **Input:** A producer thread receives a PointCloud frame and pushes it to a stack.  
2. **Consumer:** A consumer thread pops the newest frame from the stack.  
3. **Stage 1: Ground Plane Segmentation:** This initial stage separates the point cloud into `ground` and `non-ground` sets.

4. **Parallel Hazard Detection (Stages 2, 3, and 4):** After ground plane segmentation, the positive and negative hazard detection paths are executed concurrently.
    *   **Positive Hazard Path:**
        *   **Stage 2: Pre-cluster Filtering:** Filters the `non-ground` points to get potential positive hazards.
        *   **Stage 3: Positive Hazard Detection:** Clusters the positive points to identify rock-like objects.
    *   **Negative Hazard Path:**
        *   **Stage 4: Negative Hazard Detection:** Uses the `ground` points to create a depth map and identify crater-like depressions.

5. **Stage 5: Hazard Classification:** Once both parallel paths are complete, this stage collects their outputs and classifies the found hazards.
6. **Stage 6: Rendering:** The final stage visualizes the results.
7. **Output:** A Graphic Display is generated.

All stages also read from a params.json file, which is initialized from Defaults.json and Interface inputs.

## **Concurrency Model**

The pipeline is designed for parallel execution on multi-core processors, such as those found in the Raspberry Pi 5. This is achieved using Python's native `threading` and `queue` libraries.

*   **Thread Management:** After Stage 1, the main consumer thread will spawn two worker threads: one for the Positive Hazard Path (Stages 2 & 3) and one for the Negative Hazard Path (Stage 4).
*   **Synchronization:** The main thread will use a queue-based system to collect the results from both worker threads. It will wait until it has received the outputs from both paths before proceeding to Stage 5 (Hazard Classification). This ensures that all necessary data is available for the final classification step.

## **Stage 1: Ground Plane Segmentation**

**Goal:** Separate the main PointCloud frame into ground PointCloud and non-ground PointCloud.

* **Input:**  
  * PointCloud frame (from main consumer)  
  * RANSAC Parameters (from params.json):  
    * inlier_distance_threshold (Min: 4cm, Max: 10cm)
    * number_of_iterations (Min: 9, Max: 35)  
* **Process:**  
  1. Call the Open3D RANSAC function (e.g., segment\_plane) with the PointCloud frame, inlier\_distance\_threshold, and number\_of\_iterations.  
  2. The function will return the plane\_equation (a list of 4 floats) and an inlier\_mask (a list of point indices that belong to the plane).  
  3. **Reliability Check:** Calculate the inlier ratio (inliers / total\_points).  
  4. **IF** inlier\_ratio < 0.75: The ground plane is not reliable. Print an error and **exit the pipeline** for this frame.  
  5. **ELSE (IF inlier\_ratio >= 0.75):** Proceed.  
  6. **Masking:** Use the inlier\_mask to split the original PointCloud frame.  
     * Points *in* the mask become the ground PointCloud.  
     * Points *not in* the mask (outliers) become the non-ground PointCloud.  
* **Outputs:**  
  * ground PointCloud \-> (to Stage 4: Negative Hazard Detection and Stage 6: Rendering)
  * non-ground PointCloud \-> (to Stage 2: Pre-cluster Filtering)  
  * plane\_equation \-> (to Stage 2: Pre-cluster Filtering and Stage 5: Hazard Classification)

## **Stage 2: Pre-cluster Filtering**

**Goal:** Isolate potential positive and negative hazards from the non-ground PointCloud.

* **Input:**  
  * non-ground PointCloud (from Stage 1)
  * plane\_equation (from Stage 1)
* **Process:**  
  1. Ensure the normal vector of the `plane_equation` is pointing "up" (e.g., has a positive Z component). If not, invert the plane equation.
  2. For each point in the `non-ground PointCloud`, calculate its signed distance from the plane.
  3. Points with a positive distance are added to a new `positive_points_PC`.
  4. Points with a negative distance are added to a new `negative_points_PC`.
* **Outputs:**  
  * `positive_points_PC` \-> (to Stage 3: Positive Hazard Detection)
  * `negative_points_PC` \-> (to Stage 4: Negative Hazard Detection)

## **Stage 3: Positive Hazard Detection**

**Goal:** Group the positive points into a list of potential hazards (e.g., rocks).

* **Input:**  
  * `positive_points_PC` (from Stage 2)  
  * DBSCAN Parameters (from params.json):  
    * eps (neighborhood radius) (Min: 4cm, Max: TBD)
    * min_points (to form a cluster) (Min: 3 pts, Max: TBD)
* **Process (DBSCAN):**  
  1. Call the Open3D DBSCAN function (e.g., cluster\_dbscan) on the `positive_points_PC` using the eps and min\_points parameters.  
  2. The function will output a 1D labels\_array, where each point is assigned a cluster ID (-1 for noise).
* **Process (Post-DBSCAN Cluster Grouping):**  
  1. Create an empty `positive_cluster_list` (Python list).  
  2. Create an empty `noise_PC` (Open3D PointCloud).  
  3. Iterate through the labels\_array.  
  4. Points with label == -1 are added to the `noise_PC`.  
  5. For all other labels, group points by their label ID into new PointCloud objects and add them to the `positive_cluster_list`.
* **Outputs:**  
  * `positive_cluster_list` \-> (to Stage 5: Hazard Classification)  
  * `noise_PC` \-> (to Stage 6: Rendering)

## **Stage 4: Negative Hazard Detection**

**Goal:** Create a 1D depth\_map to find craters and drop-offs using a hybrid approach that combines direct measurements with inferred depth for unseen areas.

* **Input:**  
  * `ground PointCloud` (from Stage 1)  
  * `negative_points_PC` (from Stage 2)
  * `depth_threshold` (from params.json)

* **Process (Hybrid Approach: Inferred Depth with Partial Measurement):**  
  1. **Generate Height Map from Ground:** Create a `height_map_array` using only the `ground PointCloud`. This creates a map of the safe ground surface, which will contain `NaN` values (holes) where craters or drop-offs exist.
  2. **Project Partial Measurements:** Project the `negative_points_PC` (representing real measurements from a crater's back wall, for example) onto the `height_map_array`. This overwrites the `NaN` values in those specific cells with real, measured height data, providing a partial, high-confidence view of the hazard.
  3. **Generate Baseline Map:** Call the SciPy `greyscale_dilation` function on the updated `height_map_array` using a 1m window. This produces a `baseline_map_array` representing the estimated "safe" ground level, with all holes (both measured and unmeasured) filled in.
  4. **Calculate Initial Depth Map:** Calculate an initial `depth_map_array = baseline_map_array - height_map_array`. This will yield correct depths for the partially measured areas but will still have `NaN` values for the unseen parts of the hole (e.g., the radar shadow).
  5. **Infer Depth for Unseen Areas:** For any remaining `NaN` values in the `depth_map_array`, infer a depth. This is done by calculating the height that would be just above the hazard threshold (e.g., `inferred_height = baseline_map_array - (depth_threshold + epsilon)`) and using that to fill the `NaN`s in the final depth map. This ensures that the entire unseen area is flagged as a potential hazard.

* **Output:**  
  * `depth_map_array` \-> (to Stage 5: Hazard Classification)

## **Stage 5: Hazard Classification**

**Goal:** Analyze the positive clusters and depth map to identify hazards.

* **Input:**  
  * `positive_cluster_list` (from Stage 3)  
  * `depth_map_array` (from Stage 4)
  * `plane_equation` (from Stage 1)  
* **Process:**  
  1. Create an empty `bounding_box_list`.  
  2. **Analyze Slope:** Use the `plane_equation` to calculate the overall slope of the ground. Classify it as "Steep Incline" or "Steep Decline" if it exceeds thresholds (e.g., 35 degrees).  
  3. **Analyze Rocks (Positive Hazards):** Iterate through the `positive_cluster_list`.  
     * For each cluster, get its geometric bounding box.  
     * If it meets hazard criteria (e.g., size thresholds), add its bounding box to the `bounding_box_list`.
  4. **Analyze Craters (Negative Hazards):** Use the `depth_map_array` to find areas that dip below a threshold (e.g., 4cm) and are wide enough (e.g., 1m). Create bounding boxes for these and add them to the `bounding_box_list`.
  5. (Phase 2 will replace this logic with a formal decision tree).  
* **Outputs:**  
  * `bounding_box_list` \-> (to Stage 6: Rendering)  
  * (Ground slope classification) \-> (to Stage 6: Rendering, implicitly)

## **Stage 6: Rendering**

**Goal:** Display the processed data to the operator.

* **Input (from other stages, as a Python dictionary):**  
  * `ground PointCloud` (from Stage 1)  
  * `noise_PC` (from Stage 3)  
  * `bounding_box_list` (from Stage 5)  
* **Process (Threaded):**  
  1. The main pipeline (producer) pushes the RENDER\_DICTIONARY into a Render\_queue.  
  2. The rendering thread (consumer) checks if the Render\_queue is empty.  
  3. **IF** queue empty == True: Re-render the previous frame (to maintain display rate).  
  4. **IF** queue empty == False:  
     * Pop the newest Dict. from the queue.  
     * UPDATE Ground Points in the Open3D visualizer.  
     * UPDATE Non-ground Points (color-coded as noise).  
     * UPDATE Bounding Boxes (color-coded by hazard type).  
  5. The GPU renders the updated scene to the 2D display.  
* **Output:**  
  * Graphic Display (color-coded 3D rendering for the operator).