# **ADR-005: Negative Crater Detection**

**Status: Superseded by [ADR-021](ADR-021_Baseline_Plane_Differential_Analysis.md) (2026-05-18)**

The RANSAC + occupancy-grid + grey-dilation approach described here is no longer used. The IWR6843 firmware does not return ground points, only anomalies, which made RANSAC ground segmentation architecturally invalid for this sensor. The active pipeline splits points above/below a calibrated scalar baseline plane and runs dual DBSCAN on the two subsets — see ADR-021.

Date: 2025-11-05  
Deciders: Mason  
Domain: Algorithm  

## **Context**

Standard RANSAC segmentation identifies the ground and objects protruding *above* it (positive obstacles). However, hazards also exist *below* the surface (negative obstacles like craters and drops). The system must detect these voids which appear as "missing" or "deep" data within the ground plane.

## **Decision**

We will use an **Occupancy Grid Mapping** approach combined with **Grayscale Dilation**.

## **Technical Details**

* **Process:**  
  1. **Projection:** The 3D ground points identified by RANSAC are projected onto a 2D grid (Height Map), where each cell stores the average Z-value of points within it.  
  2. **Baseline Generation:** A **Grayscale Dilation** morphological operation (using scipy.ndimage.grey\_dilation) is applied to the Height Map. This essentially slides a window over the grid to find the local maximum height, creating a "filled-in" baseline surface that bridges over holes.  
  3. **Difference Calculation:** The original Height Map is subtracted from the Baseline Map to create a **Depth Map**.  
  4. **Detection:** Areas in the Depth Map exceeding a specific threshold indicate negative obstacles.

## **Alternatives Considered**

* **3D Void Analysis:** Rejected. Searching for empty space in a 3D volume is computationally prohibitive for the Raspberry Pi.  
* **Simple Z-Threshold:** Rejected. Simply checking for points below $Z=0$ fails on uneven or sloped terrain. The morphological approach adapts to the local terrain surface.

## **Consequences**

* **Positive:** Robustly identifies holes and craters even when the rover is traversing sloped terrain.  
* **Negative:** Requires converting sparse point cloud data into a dense grid. If the point cloud is too sparse, "artificial" holes may appear between valid points, requiring interpolation or density checks. See **ADR-014** for slope compensation and sparse data handling refinements that address these edge cases.