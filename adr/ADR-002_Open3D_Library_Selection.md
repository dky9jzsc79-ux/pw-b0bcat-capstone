# **ADR-002: Open3D Library Selection**

Date: 2025-10-24  
Deciders: Mason
Domain: Software / Processing

## **Context**

The Spatial Intelligence pipeline needs to perform complex geometric operations (segmentation, clustering, rendering) on 3D point cloud data in real-time on a Raspberry Pi 5\. We need a software stack that balances ease of development (Python) with high-performance execution (C++ backend).

## **Decision**

We will use **Open3D** as the primary library for geometric processing and visualization, coupled with **NumPy** for numerical data management.

## **Technical Details**

* **Data Structure Strategy:** A "Parallel" approach.  
  * **Geometry:** Stored in open3d.geometry.PointCloud objects to leverage optimized C++ methods for RANSAC and DBSCAN.  
  * **Attributes:** Indices returned by Open3D filtering operations are applied to this NumPy array to keep them in sync.  
* **Visualization:** MatPlotLib will be used as Open3D rendering is not supported on the Raspberry Pi 5\.

## **Alternatives Considered**

* **Scikit-Learn:** Rejected as the primary library. While it has efficient clustering algorithms (DBSCAN), it lacks native 3D data structures, file I/O for point clouds, and built-in 3D visualization tools.  
* **Pure NumPy:** Rejected. Implementing complex algorithms like RANSAC or DBSCAN from scratch in Python/NumPy would result in poor performance unsuitable for real-time constraints.  
* **Point Cloud Library (PCL) C++:** Rejected. While industry standard, the development complexity and steep learning curve would jeopardize the project timeline compared to a Python-based solution.

## **Consequences**

* **Positive:** Access to highly optimized C++ implementations of critical algorithms (RANSAC, DBSCAN) via a simple Python API.  
* **Positive:** Integrated visualization tools significantly accelerate debugging and demonstration.  
* **Negative:** Requires disciplined management of the parallel data structures.