# **ADR-014: Slope Compensation and Sparse Data Handling**

Date: 2025-01-30  
Updated: 2026-01-31  
Deciders: Mason  
Domain: Algorithm  

## **Context**

ADR-005 established the Occupancy Grid Mapping approach with Grayscale Dilation for negative crater detection. During verification testing (per ADR-012), two failure modes were identified:

1. **Sloped terrain false positives**: On a 30° slope, the grey dilation baseline was computed from local maxima, causing the entire low side of the slope to appear as a "crater" when compared against the inflated baseline.

2. **Sparse data false positives**: For noise or degraded sensor data with <5% ground coverage, random point distributions could trigger false crater detections.

These issues were acknowledged as potential concerns in ADR-005's Consequences section but required concrete implementation solutions.

**Note (2026-01-31):** Algorithm re-verified with realistic deployment test data (sensor tilt -41°, 30m range). The slope compensation approach remains valid as it operates on point cloud geometry independent of sensor mounting configuration.

## **Decision**

We will implement three complementary mechanisms:

### 1. Slope-Compensated Baseline Generation

Instead of applying grey dilation directly to raw height values, compute deviation from the RANSAC-fitted ground plane first:

```
deviation_map = height_map - plane_projected_heights
deviation_dilated = grey_dilation(deviation_map)
baseline = plane_projected_heights + deviation_dilated
```

This isolates local anomalies (craters) from global terrain slope.

### 2. Ground Coverage Threshold

Skip crater detection entirely when ground coverage ratio falls below **5%** of the occupancy grid. At such low coverage, the data is insufficient to distinguish real craters from measurement artifacts.

### 3. Minimum Cell Count Filter

Require crater regions to have at least **12 measured cells** (in addition to the existing 20cm minimum diameter requirement). This prevents isolated noise points from triggering detection even when they happen to exceed the depth threshold.

### 4. Morphological Closing with Measurement Boundaries

Apply a **7×7 closing kernel** (~28cm at 4cm voxel resolution) to bridge gaps between sparse crater measurements, but only propagate within regions that have nearby actual measurements. This connects fragmented crater detections without hallucinating craters in unmeasured areas.

## **Technical Details**

* **Slope compensation formula**: `depth = (plane_z + dilated_deviation) - measured_height`
* **Coverage threshold**: 5% (empirically determined from noise scene testing)
* **Minimum cells**: 12 (approximately 50% fill of minimum 20cm hazard at 4cm voxels)
* **Closing kernel**: 7×7 voxels = 28cm bridging distance
* **NaN policy**: Unmeasured cells → depth=0 (unknown ≠ hazard)

## **Alternatives Considered**

* **Adaptive dilation window based on slope**: Rejected. Adds complexity without addressing the fundamental issue that dilation finds local maxima regardless of window size.

* **Per-cell plane distance instead of grid**: Rejected. Would require abandoning the efficient 2D grid representation and increase computational cost.

* **Lower coverage threshold (1-2%)**: Rejected. Still allowed too many false positives from noise data.

## **Consequences**

* **Positive**: Eliminates false crater detections on sloped terrain and sparse/noisy data while maintaining detection of real craters.

* **Positive**: All verification test scenes (flat, slope, noise, crater, rock, mixed) now produce correct results.

* **Negative**: Very sparse crater data (<5% coverage) will not trigger detection. This is acceptable as such data is unreliable regardless.

* **Negative**: Small isolated depressions (<12 cells, ~20cm²) may be filtered even if real. This aligns with the 20cm minimum hazard size specification.
