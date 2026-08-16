# **ADR-004: Clustering DBSCAN**

Date: 2025-11-03  
Deciders: Mason  
Domain: Algorithm  

## **Context**

After the ground plane is removed, the remaining point cloud consists of potential hazards and noise. We need to group these "non-ground" points into distinct clusters corresponding to physical objects (rocks, crater rims) to classify them. The number of objects is unknown and variable.

## **Decision**

We will use **DBSCAN (Density-Based Spatial Clustering of Applications with Noise)**.

## **Technical Details**

* **Implementation:** Open3D's cluster\_dbscan function.  
* **Parameters:**  
  * eps (Epsilon): **5cm \- 10cm (operational)** or **10cm (test data)**. The maximum distance between points to be considered neighbors. Must be larger than the sensor resolution (4cm) but smaller than the gap between distinct hazards. Default operational value is 5cm, but test data with sparse synthetic points requires 10cm for reliable clustering.
  * min\_points: **5 \- 10**. The minimum number of points to form a dense region (core point). Used to filter out sensor noise. Default operational value is 10, but test data uses 5 to accommodate lower point densities.
* **Handling:** Points assigned the label \-1 are treated as noise and passed to visualization as grey points.

## **Parameter Tuning Notes (2026-01-15)**

The default parameters have been adjusted based on operational experience and test data requirements:
- **Operational setting:** `eps=5cm, min_points=10` - suitable for dense real-world radar data
- **Test data setting:** `eps=10cm, min_points=5` - required for sparse synthetic test scenes with 30-100 points per hazard
- Interactive parameter tuning via test visualizer GUI enables rapid iteration on these values

## **Status Update (2026-05-18)**

- DBSCAN is now invoked **twice per frame** (once on the above-baseline subset, once on the below-baseline subset) by `manager.process_frame()`. See ADR-021.
- Cluster size filtering in `classify_hazards_v2()` is **XY-footprint only**; the previous Z-height requirement for rock classification has been removed.
- DBSCAN-only fallback mode (`process_frame_dbscan_only`) runs a single DBSCAN over the whole cloud when no baseline is calibrated.

## **Alternatives Considered**

* **K-Means:** Rejected. K-Means requires specifying the number of clusters (*k*) in advance, which is impossible in an unknown environment. It also assumes clusters are spherical, which rocks and craters are not.  
* **Euclidean Clustering:** A viable alternative, but DBSCAN was selected for its superior native handling of noise (outliers), which is expected in the radar data.

## **Consequences**

* **Positive:** Automatically determines the number of clusters found.  
* **Positive:** Can identify clusters of arbitrary shapes (e.g., long, irregular rocks), unlike K-Means.  
* **Negative:** Computationally more expensive ($O(N \\log N)$) than simpler methods, impacting the latency budget.