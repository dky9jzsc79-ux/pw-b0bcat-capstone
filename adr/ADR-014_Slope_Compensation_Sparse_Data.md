# **ADR-014: Slope Compensation and Sparse Data Handling**

Date: 2025-01-30  
Updated: 2026-01-31  
Deciders: Mason  
Domain: Algorithm  

## **Context**

ADR-005 established the Occupancy Grid Mapping approach with Grayscale Dilation for negative crater detection. During verification testing (per ADR-012), two failure modes were identified:

1. **Sloped terrain false positives**: On a 30° slope, the grey dilation baseline was computed from local maxima, causing the entire low side of the slope to appear as a "crater" when compared against the inflated baseline.

2. **Sparse data false positives**: For noise or degraded sensor data with very low ground coverage, random point distributions could trigger false crater detections.

These issues were acknowledged as potential concerns in ADR-005's Consequences section but required concrete implementation solutions.

## **Status Update (2026-01-31): Sparse Lunar-Scale Data**

Test data generation updated to realistic deployment parameters (ADR-015):
- 500 points over 30m FoV (sparse lunar landscape simulation)
- Voxel size increased from 4cm to **50cm** to achieve usable grid coverage (~9%)
- Depth window increased to **2.0m** for 5m diameter craters
- Coverage threshold maintained at **5%** per original ADR-014 safeguards

At 50cm voxels, the 30m FoV becomes a ~60×90 grid with ~9% coverage from 500 points, enabling reliable crater detection while preserving slope/noise safeguards.

| Parameter | Original (Dense) | Sparse Lunar-Scale |
|-----------|------------------|-------------------|
| Voxel size | 4cm | **50cm** |
| Depth window | 1.0m | **2.0m** |
| Coverage threshold | 5% | **5%** (unchanged) |
| DBSCAN eps | 10cm | **50cm** |
| DBSCAN min_points | 5 | **3** |
| Closing kernel | 7×7 (28cm) | 7×7 (**3.5m**) |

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
* **Coverage threshold**: 5% (maintained from original - critical for slope/noise rejection)
* **Voxel size**: 50cm for sparse lunar data (was 4cm for dense data)
* **Depth window**: 2.0m dilation window (was 1.0m)
* **Minimum cells**: 10 (for minimum 20cm hazard)
* **Closing kernel**: 7×7 voxels = 3.5m bridging distance at 50cm voxels
* **NaN policy**: Unmeasured cells → depth=0 (unknown ≠ hazard)

**Key insight:** The 5% coverage threshold must be preserved to prevent false positives. Voxel size should be tuned to achieve >5% coverage for the given point density, not by lowering the threshold.

## **Alternatives Considered**

* **Adaptive dilation window based on slope**: Rejected. Adds complexity without addressing the fundamental issue that dilation finds local maxima regardless of window size.

* **Per-cell plane distance instead of grid**: Rejected. Would require abandoning the efficient 2D grid representation and increase computational cost.

* **Lower coverage threshold (1-2%)**: Rejected. Still allowed too many false positives from noise data.

## **Consequences**

* **Positive**: Eliminates false crater detections on sloped terrain and sparse/noisy data while maintaining detection of real craters.

* **Positive**: All verification test scenes (flat, slope, noise, crater, rock, mixed) now produce correct results.

* **Negative**: Very sparse crater data (<5% coverage) will not trigger detection. This is acceptable as such data is unreliable regardless.

* **Negative**: Small isolated depressions (<12 cells, ~20cm²) may be filtered even if real. This aligns with the 20cm minimum hazard size specification.
