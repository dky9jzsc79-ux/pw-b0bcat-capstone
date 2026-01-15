# **ADR-013: Test Landscape Visualization Mode**

Date: 2025-01-15
Deciders: Mason
Domain: Software

## **Context**

The project includes a comprehensive test data generator (`test_data_gen.py`) that creates synthetic point cloud landscapes for verification testing. However, developers and testers had no graphical way to visualize these generated test scenes in real-time. They could only run the automated test suite and view results via console output.

This limitation made it difficult to:
- Visually verify that generated test landscapes looked correct
- Experiment with generator parameters and see results immediately
- Understand how the pipeline processes different hazard types
- Debug detection issues by comparing input landscapes with pipeline output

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
*   **Pipeline Integration:** Each generated scene is processed through `process_frame()` before visualization, showing actual hazard detection results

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
    *   **Pipeline Validation:** Shows actual hazard detection results, not just raw point clouds

*   **Negative:**
    *   **Additional Code:** Adds ~600 lines to the test module
    *   **Test Module Coupling:** Test visualization code lives in the testing directory but imports from interface/pipeline modules

## **References**

*   [ADR-009: GUI Architecture](ADR-009_GUI_Architecture.md)
*   `testing/test_data_gen.py` - Point cloud generator
*   `testing/test_visualizer.py` - New visualizer module
*   `main.py` - CLI entry point with `--test-viz` argument
