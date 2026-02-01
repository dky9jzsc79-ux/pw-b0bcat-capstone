# **ADR-013: Test Landscape Visualization Mode**

Date: 2025-01-15
Updated: 2026-01-31
Deciders: Mason
Domain: Software

## **Context**

The project includes a comprehensive test data generator (`test_data_gen.py`) that creates synthetic point cloud landscapes for verification testing. However, developers and testers had no graphical way to visualize these generated test scenes in real-time. They could only run the automated test suite and view results via console output.

This limitation made it difficult to:
- Visually verify that generated test landscapes looked correct
- Experiment with generator parameters and see results immediately
- Understand how the pipeline processes different hazard types
- Debug detection issues by comparing input landscapes with pipeline output

## **Status Update (2026-01-31)**

Test data generation updated to use **realistic deployment parameters** per ADR-012:
- Sensor tilt: -41° (downward) for 30m far-edge coverage
- Detection range: 0.65m to 30m
- FoV: ±55° azimuth, ±40° elevation
- Points are now generated within the actual sensor cone geometry

**Lunar-Scale Hazard Sizing:**
Test landscapes now simulate lunar terrain at realistic scales:

| Feature | Previous | Current (Lunar) |
|---------|----------|-----------------|
| Rock/Boulder | 0.35m × 0.35m × 0.2m | 1.5m × 1.5m × 0.8m |
| Crater Diameter | 1.2m | 5.0m |
| Crater Depth | 0.35m | 1.0m |

**Point Distribution (500pt budget):**
- Ground: 450 points (90%)
- Hazards: 50 points (10%)
- Removed 30-points-per-face minimum to allow sparse hazard representation

**View Mode Architecture:**
Added switchable camera views to the visualizer:
- **Perspective (3D):** Original 45° azimuth, 20° elevation view
- **Top Down (XY):** Overhead view looking straight down at the XY plane

Slider ranges updated: rock height 0.2–2.0m, crater depth 0.5–3.0m.

## **Status Update (2026-01-15)**

Several critical issues were discovered and resolved in the test visualizer implementation:

### **Issues Found:**
1. **Rock bounding boxes not appearing** - Rock points were being absorbed into the ground plane by RANSAC
2. **Hazard points invisible** - Cluster points and negative points were not included in visualization
3. **Crater detection failures** - Crater points were too close to ground level, being classified as ground

### **Fixes Implemented:**
1. **Rock Generation:** Modified to place rocks 5cm above ground plane (beyond RANSAC 2cm threshold), increased point density to 30+ points per face
2. **DBSCAN Parameters:** Adjusted defaults to `eps=0.10m`, `min_points=5` for better clustering of test data
3. **Crater Generation:** Updated to place points at least 5cm below ground using quadratic distribution favoring crater floor
4. **Visualization Pipeline:** Modified `rendering.py` to include cluster points and negative points in the render dictionary
5. **Debug Output:** Added detailed logging showing point counts and detected bounding boxes

## **Decision**

We decided to implement a Test Landscape Visualizer GUI that extends the existing GUI architecture (ADR-009) to support interactive visualization of test-generated point clouds. The visualizer:

1. Uses the established Tkinter + embedded Matplotlib architecture from ADR-009
2. Integrates with the `PointCloudGenerator` class from the test suite
3. Processes generated landscapes through the full pipeline before visualization
4. Supports multiple scene types: `flat`, `rock`, `crater`, `mixed`, `slope`, `noise`

### **Technical Details**

*   **New Module:** `testing/test_visualizer.py` contains the `TestVisualizerGUI` class
*   **CLI Integration:** New command-line arguments in `main.py`:
    - `--test-viz`: Launch the test visualizer GUI
    - `--scene {flat,rock,crater,mixed,slope,noise}`: Select initial scene type
    - `--auto-cycle`: Automatically cycle through all scene types
*   **Generator Parameters:** Interactive sliders to adjust:
    - Number of ground/hazard points
    - Slope angle (for slope scenes)
    - Rock height and crater depth
    - Random seed for reproducibility
*   **Pipeline Parameters:** Interactive sliders to adjust detection thresholds:
    - RANSAC distance threshold (0.5-10cm)
    - DBSCAN epsilon radius (1-20cm)
    - DBSCAN minimum points (2-30)
    - Crater depth threshold (1-20cm)
*   **Pipeline Integration:** Each generated scene is processed through `process_frame()` before visualization, showing actual hazard detection results
*   **Debug Output:** Console logging shows point counts, detected bounding boxes, and current parameter values

### **Usage Examples**

```bash
# Launch with default mixed scene
python main.py --test-viz

# Start with specific scene type
python main.py --test-viz --scene crater

# Auto-cycle through all scenes
python main.py --test-viz --auto-cycle
```

## **Alternatives Considered**

*   **Option A: Open3D Native Visualization**
    *   **Description:** Use Open3D's built-in visualization window to display raw point clouds
    *   **Rejection Reason:** Would not show pipeline processing results (hazard bounding boxes, ground segmentation). Also conflicts with the macOS main-thread requirements documented in ADR-009.

*   **Option B: Jupyter Notebook Integration**
    *   **Description:** Create interactive notebooks for test visualization
    *   **Rejection Reason:** Adds external dependency, breaks the single-executable principle. The Tkinter-based approach maintains consistency with existing GUI architecture.

## **Consequences**

*   **Positive:**
    *   **Visual Verification:** Developers can visually confirm test scene generation is working correctly
    *   **Interactive Experimentation:** Real-time parameter adjustment accelerates debugging and development
    *   **Architecture Consistency:** Reuses the proven Tkinter + Matplotlib architecture from ADR-009
    *   **Pipeline Validation:** Shows actual hazard detection results including bounding boxes and hazard points
    *   **Parameter Tuning:** Interactive sliders enable rapid iteration on detection thresholds
    *   **Debug Visibility:** Console output provides detailed point counts and detection metrics

*   **Negative:**
    *   **Additional Code:** Adds ~800 lines to the test module
    *Implementation Notes**

### **Key Parameter Values for Test Data:**
- **RANSAC threshold:** 2cm (default) - sufficient for test data separation
- **DBSCAN epsilon:** 10cm (test-optimized) vs 5cm (operational default)
- **DBSCAN min_points:** 5 (test-optimized) vs 10 (operational default)
- **Rock offset:** 5cm above ground to avoid RANSAC absorption
- **Crater offset:** 5cm below ground minimum to avoid RANSAC absorption
- **Point density:** 30+ points per rock face for reliable clustering

### **Verified Test Results (2026-01-31 - Lunar Scale):**
- **Rock scene:** 450 ground + 50 hazard points, 1 boulder bbox (1.5×1.5×0.8m)
- **Crater scene:** 450 ground + 50 hazard points, 1 crater bbox (5.0m diameter, 1.0m depth)
- **Mixed scene:** 450 ground + 50 hazard points, 2 bboxes (boulder + crater)
- **Point budget:** 500 total (90% ground, 10% hazard) per ADR-012 spec

## **References**

*   [ADR-009: GUI Architecture](ADR-009_GUI_Architecture.md)
*   [ADR-004: DBSCAN Clustering](ADR-004_Clustering_DBSCAN.md)
*   `testing/test_data_gen.py` - Point cloud generator
*   `testing/test_visualizer.py` - Visualizer module
*   `pipeline/rendering.py` - Modified to include cluster and negative points
*   [ADR-009: GUI Architecture](ADR-009_GUI_Architecture.md)
*   `testing/test_data_gen.py` - Point cloud generator
*   `testing/test_visualizer.py` - New visualizer module
*   `main.py` - CLI entry point with `--test-viz` argument
