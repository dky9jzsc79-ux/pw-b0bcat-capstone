# **ADR-012: Verification Test Suite Architecture**

**Status: Pytest framework still in force; test categories table partially stale (2026-05-18)**

The pytest-based suite is still the active verification mechanism, but the test categories table below references RANSAC-era classes (`TestGroundSegmentation`, depth-map tests) that have been replaced. Current test modules include `test_baseline_plane.py`, `test_classification_v2.py`, `test_hazard_tracker.py`, `test_frame_stacker.py`, `test_coordinate_transform.py`, `test_light_array.py`, and `test_stress_performance.py`. See ADR-021 for the active pipeline being tested.

Date: 2026-01-13  
Updated: 2026-01-31  
Deciders: Mason  
Domain: Testing & Verification

## **Context**

The Final Product Specification Section 8.4 defines specific verification criteria for the Spatial Intelligence Subsystem. These criteria include quantitative performance budgets, hazard detection thresholds, and output structure requirements. Previously, testing relied on Jupyter notebooks (ADR-007), which were useful for exploratory analysis but not suitable for automated regression testing or CI/CD integration.

A formal verification test suite was needed to:
1. Validate pipeline behavior against the spec's "Expected" criteria
2. Provide reproducible, synthetic test data with known ground truth
3. Enable performance regression detection via timing assertions
4. Run headlessly without GUI dependencies

### **Sensor Configuration (Realistic Deployment)**

Test data generation uses **realistic deployment parameters** derived from IWR6843LEVM specifications and optimal mounting geometry for 30m range coverage:

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Sensor Height | 0.5m | Compact mounting point |
| Sensor Tilt | **-41°** (downward) | Maximizes ground coverage for 30m far edge |
| Ground Plane | Z = -0.5m | Relative to sensor origin |
| Max Range | 30m | Far edge of detection cone |
| Min Range | 0.65m | Near edge of detection cone |
| Azimuth FoV | ±55° | Per IWR6843LEVM spec (accounting for gain drop-off) |
| Elevation FoV | ±40° | Per IWR6843LEVM spec |

The -41° tilt angle was calculated to achieve exactly 30m far-edge coverage while minimizing the near-edge blind spot:

All test PointClouds are generated within this sensor cone with 500 points unless stated otherwise.

## **Decision**

We will implement a pytest-based verification test suite with two components:

1. **`test_data_gen.py`** — A `PointCloudGenerator` class that procedurally generates synthetic PointCloud artifacts matching the spec's "Procedure" descriptions (flat ground, rocks, craters, noise, slopes, occlusions).

2. **`test_spatial_subsystem.py`** — A pytest test suite implementing the three test tables from Section 8.4 (Ground Segmentation, Hazard Detection, Classification & Output).

### **Technical Details**

#### Test Data Generator Design

| Method | Purpose | Parameters |
|--------|---------|------------|
| `flat_ground()` | Generate planar surface at Z=-0.5m | num_points, extent, noise_stddev |
| `sloped_ground()` | Generate tilted plane (Y-axis rotation) | slope_deg (0-90°) |
| `rock()` | Generate cuboid positive hazard | width, depth, height (meters) |
| `crater()` | Generate Gaussian/spherical depression | diameter, depth (meters) |
| `noise_cloud()` | Generate uniform 3D random noise | extent, z_range |
| `pebbles()` | Generate sub-threshold clusters (<20cm) | max_size=0.04m |
| `crack()` | Generate sub-voxel features (2cm width) | For resolution limit tests |
| `occluded_crater()` | Generate crater behind rock | For occlusion test (4.2.5) |
| `combine()` | Merge multiple PointClouds | Variadic arguments |

All spatial values are in **meters** (1.0 = 1m) per scale refactoring.

#### Test Configuration Strategy

Tests use a **standalone configuration dictionary** rather than loading from `Parameters.json`. This ensures:
- Tests are self-contained and reproducible
- No filesystem path dependencies
- Configuration matches spec values exactly
- Tests can run in isolated CI environments

```python
def get_test_config():
    return {
        "ransac": {"distance_threshold": 0.02, "ransac_n": 3, "num_iterations": 100},
        "dbscan": {"eps": 0.10, "min_points": 5},  # Updated 2026-01-15
        "thresholds": {
            "voxel_size": 0.04,        # 4cm grid resolution
            "min_hazard_size": 0.20,   # 20cm minimum detectable
            "slope_degrees": 35,        # Incline threshold
            "depth_threshold": 0.04     # Crater depth threshold
        }
    }
```

#### DBSCAN Parameter Tuning

The test config uses `eps=0.10` and `min_points=5` (vs. operational defaults of `eps=0.05`, `min_points=10`). This was necessary because:
- Synthetic rocks have ~180-200 points spread across 6 faces of a 35cm cuboid
- Point density is lower than real sensor data
- Larger `eps` (10cm) allows clustering of points within the cuboid volume
- Lower `min_points` (5) prevents valid clusters from being classified as noise
- Rock generation was updated (2026-01-15) to place rocks 5cm above ground to avoid RANSAC absorption

This is acceptable because tests verify **pipeline behavior**, not sensor data characteristics. The operational pipeline uses tighter parameters (`eps=5cm, min_points=10`) suitable for denser real-world data.

#### Test Categories

| Test Class | Section | Tests | Focus |
|------------|---------|-------|-------|
| `TestGroundSegmentation` | 8.4.1 | 5 | RANSAC inlier ratio, plane orientation, point conservation |
| `TestHazardDetection` | 8.4.2 | 5 | DBSCAN clustering, depth map accuracy, false positive rejection |
| `TestClassificationOutput` | 8.4.3 | 5 | Bounding box types, render_dict structure, sub-threshold filtering |
| `TestIntegration` | — | 3 | Parallel/sequential consistency, edge cases |
| `TestBenchmarks` | — | 2 | Performance profiling (marked `@pytest.mark.benchmark`) |

#### Performance Assertions

Tests include timing assertions using `time.perf_counter()`:

| Test | Budget | Assertion |
|------|--------|-----------|
| 4.1.5 (Ground Segmentation) | 17ms | `elapsed_ms < 17.0` |
| 4.2.5 (Hazard Detection) | 50ms | `elapsed_ms < 50.0` |
| 4.3.5 (Full Pipeline) | 80ms | `elapsed_ms < 80.0` |

These align with ADR-011's 80ms total budget.

## **Alternatives Considered**

### Option A: Continue Using Jupyter Notebooks
- **Description:** Maintain `pipeline-test-performance.ipynb` for verification
- **Rejection Reason:** Notebooks require manual execution, cannot be integrated into CI/CD, and lack programmatic assertions. The pytest framework provides `--tb=short`, `-x` (fail-fast), and `-k` (keyword filtering) for efficient debugging.

### Option B: Mock Pipeline Functions
- **Description:** Use `unittest.mock` to stub pipeline stages and test only interfaces
- **Rejection Reason:** Would test contract compliance but not actual algorithmic correctness. Integration tests with real pipeline code catch regressions in RANSAC/DBSCAN behavior.

### Option C: Use Real Sensor Data Fixtures
- **Description:** Store `.pcd` files captured from actual hardware for test inputs
- **Rejection Reason:** Real data lacks ground truth labels. Cannot assert "this rock is 35cm" because we don't know the true dimensions. Synthetic data provides **known** geometry for precise assertions.

### Option D: Property-Based Testing (Hypothesis)
- **Description:** Use `hypothesis` library to generate random test inputs
- **Rejection Reason:** The spec defines *specific* test scenarios (e.g., "6 rocks + 1 occluded crater"). Property-based testing is valuable for fuzzing but doesn't map to the verification tables.

## **Consequences**

### Positive
- **Spec Traceability:** Each test function is named `test_4_X_Y_*` matching Section 8.4.X.Y
- **CI/CD Ready:** Tests run headlessly in ~1.2 seconds total
- **Regression Detection:** Performance budgets are enforced programmatically
- **Living Documentation:** Test code documents expected pipeline behavior
- **Reproducibility:** Seeded random generator (`seed=42`) ensures deterministic test data

### Negative
- **Synthetic vs. Real Gap:** Synthetic point clouds don't capture sensor noise, occlusion patterns, or thermal drift present in real data
- **DBSCAN Sensitivity:** Test-specific `eps`/`min_points` values (10cm/5) differ from operational values (5cm/10) - may mask clustering issues with real data densities
- **Maintenance Burden:** Pipeline changes require updating both production config and test config
- **Parameter Divergence:** Test visualizer uses `eps=10cm` while operational default is `eps=5cm` - requires awareness when interpreting test results

## **References**

- TDC-864: DBSCAN Clustering (parameter tuning notes)
- ADR-007: Test Strategy and Notebook Refactoring
- ADR-011: 80ms Performance Budget
- ADR-013: Test Landscape Visualization (interactive parameter tuning)ook Refactoring
- ADR-011: 80ms Performance Budget
- `spatial-intelligence/testing/test_data_gen.py`
- `spatial-intelligence/testing/test_spatial_subsystem.py`
- `spatial-intelligence/pytest.ini`
