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
  * eps (Epsilon): **15cm \- 30cm**. The maximum distance between points to be considered neighbors. Must be larger than the sensor resolution (4cm) but smaller than the gap between distinct hazards.  
  * min\_points: **\~10**. The minimum number of points to form a dense region (core point). Used to filter out sensor noise.  
* **Handling:** Points assigned the label \-1 are strictly treated as noise and discarded.

## **Alternatives Considered**

* **K-Means:** Rejected. K-Means requires specifying the number of clusters (*k*) in advance, which is impossible in an unknown environment. It also assumes clusters are spherical, which rocks and craters are not.  
* **Euclidean Clustering:** A viable alternative, but DBSCAN was selected for its superior native handling of noise (outliers), which is expected in the radar data.

## **Consequences**

* **Positive:** Automatically determines the number of clusters found.  
* **Positive:** Can identify clusters of arbitrary shapes (e.g., long, irregular rocks), unlike K-Means.  
* **Negative:** Computationally more expensive ($O(N \\log N)$) than simpler methods, impacting the latency budget.