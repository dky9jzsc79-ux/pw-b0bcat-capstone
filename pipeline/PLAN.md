# **Spatial Intelligence Pipeline \- Technical Plan**

This document outlines the step-by-step technical plan for the PointCloud processing pipeline, based on the product specification.

## **High-Level Pipeline**

The system is a multi-stage pipeline that consumes PointCloud frames and produces a graphic display of classified hazards.

1. **Input:** A producer thread receives a PointCloud frame and pushes it to a stack.  
2. **Consumer:** A consumer thread pops the newest frame from the stack.  
3. **Stage 1: Ground Plane Segmentation**  
4. **Stage 2: Negative Hazard Detection**  
5. **Stage 3: Positive Hazard Detection**  
6. **Stage 4: Hazard Classification**  
7. **Stage 5: Rendering**  
8. **Output:** A Graphic Display is generated.

All stages also read from a params.json file, which is initialized from Defaults.json and Interface inputs.

## **Stage 1: Ground Plane Segmentation**

**Goal:** Separate the main PointCloud frame into ground PointCloud and non-ground PointCloud.

* **Input:**  
  * PointCloud frame (from main consumer)  
  * RANSAC Parameters (from params.json):  
    * inlier\_distance\_threshold  
    * number\_of\_iterations  
* **Process:**  
  1. Call the Open3D RANSAC function (e.g., segment\_plane) with the PointCloud frame, inlier\_distance\_threshold, and number\_of\_iterations.  
  2. The function will return the plane\_equation (a list of 4 floats) and an inlier\_mask (a list of point indices that belong to the plane).  
  3. **Reliability Check:** Calculate the inlier ratio (inliers / total\_points).  
  4. **IF** inlier\_ratio \< 0.75: The ground plane is not reliable. Print an error and **exit the pipeline** for this frame.  
  5. **ELSE (IF inlier\_ratio \>= 0.75):** Proceed.  
  6. **Masking:** Use the inlier\_mask to split the original PointCloud frame.  
     * Points *in* the mask become the ground PointCloud.  
     * Points *not in* the mask (outliers) become the non-ground PointCloud.  
* **Outputs:**  
  * ground PointCloud \-\> (to Stage 2: Negative Hazard Detection)  
  * non-ground PointCloud \-\> (to Stage 3: Positive Hazard Detection)  
  * plane\_equation \-\> (to Stage 4: Hazard Classification)

## **Stage 2: Negative Hazard Detection**

**Goal:** Create a 1D depth\_map from the ground to find craters and drop-offs.

* **Input:**  
  * ground PointCloud (from Stage 1\)  
* **Process (Height Map Generation):**  
  1. Use Open3D's voxel\_down\_sample to downsample the ground PointCloud into 4cm voxels.  
  2. For each voxel, quantize the (x, y) coordinates and average the z-values to get a single z\_avg (cell height).  
  3. Store these z\_avg values in a 1D NumPy array called height\_map\_array.  
* **Process (Baseline Map Generation):**  
  1. Pad the height\_map\_array to extend its edges (for windowing).  
  2. Call the SciPy greyscale\_dilation function on the padded height\_map\_array, using a 1m window size.  
  3. Store the result as baseline\_map\_array. This array now represents the highest point in each voxel's local neighborhood.  
* **Process (Final):**  
  1. Calculate the depth\_map\_array \= baseline\_map\_array \- height\_map\_array. This array now shows where the ground (height\_map) dips below its local baseline.  
* **Output:**  
  * depth\_map\_array \-\> (to Stage 4: Hazard Classification)

## **Stage 3: Positive Hazard Detection**

**Goal:** Group the non-ground points into a list of potential hazards (clusters).

* **Input:**  
  * non-ground PointCloud (from Stage 1\)  
  * DBSCAN Parameters (from params.json):  
    * eps (neighborhood radius)  
    * min\_points (to form a cluster)  
* **Process (DBSCAN):**  
  1. Call the Open3D DBSCAN function (e.g., cluster\_dbscan) on the non-ground PointCloud using the eps and min\_points parameters.  
  2. The function will output a 1D labels\_array, where each point from the input non-ground PointCloud is assigned a cluster ID (-1 for noise, 0 for cluster 0, 1 for cluster 1, etc.).  
* **Process (Post-DBSCAN Cluster Grouping):**  
  1. Create an empty cluster\_list (Python list).  
  2. Create an empty noise\_PC (Open3D PointCloud).  
  3. Iterate through the labels\_array from i \= \-1 to the max label.  
  4. Select all points (by their index) that have the current label i.  
  5. If i \== \-1, append these points to the noise\_PC.  
  6. If i \>= 0, create a *new* Open3D PointCloud from these points and append it to the cluster\_list.  
* **Outputs:**  
  * cluster\_list (a Python list of Open3D PointCloud objects) \-\> (to Stage 4: Hazard Classification)  
  * noise\_PC \-\> (to Stage 5: Rendering)

## **Stage 4: Hazard Classification**

**Goal:** Analyze the clusters and identify them as hazards.

* **Input:**  
  * cluster\_list (from Stage 3\)  
  * depth\_map\_array (from Stage 2\)  
  * plane\_equation (from Stage 1\)  
* **Process:**  
  1. Create an empty bounding\_box\_list.  
  2. **Analyze Slope:** Use the plane\_equation to calculate the overall slope of the ground. Classify it as "Steep Incline" or "Steep Decline" if it exceeds thresholds (e.g., 35 degrees).  
  3. **Analyze Craters (Negative Hazards):** Use the depth\_map\_array to find areas that dip below a threshold (e.g., 4cm) and are wide enough (e.g., 1m). Create bounding boxes for these.  
  4. **Analyze Rocks (Positive Hazards):** Iterate through the cluster\_list.  
     * For each cluster (potential rock), get its geometric bounding box (e.g., get\_axis\_aligned\_bounding\_box()).  
     * Analyze the Bounding box dimensions (e.g., if width \> 20cm).  
     * Analyze Shape descriptors (e.g., compactness) to distinguish from noise.  
     * If it meets hazard criteria, add its bounding box to the bounding\_box\_list.  
  5. (Phase 2 will replace this logic with a formal decision tree).  
* **Outputs:**  
  * bounding\_box\_list \-\> (to Stage 5: Rendering)  
  * (Ground slope classification) \-\> (to Stage 5: Rendering, implicitly)

## **Stage 5: Rendering**

**Goal:** Display the processed data to the operator.

* **Input (from other stages, as a Python dictionary):**  
  * ground PointCloud (from Stage 1\)  
  * non-ground PC (all outliers from Stage 1, or just noise\_PC from Stage 3\)  
  * bounding\_box\_list (from Stage 4\)  
* **Process (Threaded):**  
  1. The main pipeline (producer) pushes the RENDER\_DICTIONARY into a Render\_queue.  
  2. The rendering thread (consumer) checks if the Render\_queue is empty.  
  3. **IF** queue empty \== True: Re-render the previous frame (to maintain display rate).  
  4. **IF** queue empty \== False:  
     * Pop the newest Dict. from the queue.  
     * UPDATE Ground Points in the Open3D visualizer.  
     * UPDATE Non-ground Points (color-coded as noise).  
     * UPDATE Bounding Boxes (color-coded by hazard type).  
  5. The GPU renders the updated scene to the 2D display.  
* **Output:**  
  * Graphic Display (color-coded 3D rendering for the operator).