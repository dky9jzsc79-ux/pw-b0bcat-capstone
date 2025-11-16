# Refactoring Plan: Notebook to Production Pipeline

## 1. Objective

This plan outlines the process of refactoring the `pipeline-final-notebook.ipynb` notebook into a multi-threaded, production-style Python application. The goal is to create a modular, concurrent pipeline that processes a stream of PointCloud data as specified in `pipeline/PLAN.md`.

**Current State**: The notebook implements a **sequential pipeline** (Stages 1→2→3→4→5→6) that is fully functional and validated. This refactoring will extract the sequential logic into modules first, then add concurrency in a second phase.

**Implementation Log**: See `IMPLEMENTATION_LOG.md` for completed work and status updates.

**Phased Approach**:
- **Phase 1** ✅ COMPLETE: Extract sequential pipeline into modules with same execution order as notebook
- **Phase 2** (In Progress): Interface integration and visualization
- **Phase 3** (Future): Add threading/concurrency for Stages 3 & 4 parallel execution
- **Phase 4** (Future): Deployment to Raspberry Pi 5

## 1.1 Development Strategy: Mac → Pi Deployment

### ✅ Recommended Workflow

**Rationale**: Finalize complete system on MacBook before deploying to Raspberry Pi for maximum productivity and risk reduction.

```
Phase 1 (Mac): ✅ COMPLETE - Sequential Pipeline
  ✓ Sequential pipeline refactored and validated
  ✓ All 6 stages working with test data
  ✓ Modules: config_loader, ground_plane, hazard_detection, classification, rendering
  ✓ Main orchestrator: main.py
  ✓ See IMPLEMENTATION_LOG.md for details

Phase 2 (Mac): 🎯 CURRENT - Interface Integration
  → Extract interface from notebook Cell 12 (Tkinter parameter controls)
  → Extract 3D visualization from Cell 13 (matplotlib in tkinter)
  → Integrate interface ↔ Parameters.json ↔ pipeline flow
  → Test complete system with live parameter updates
  → Validate end-to-end functionality on Mac

Phase 3 (Mac - Optional): Threading & Optimization
  → Add threading for Stages 3 & 4 parallelization
  → Implement producer/consumer pattern with frame queue
  → Test simulated 4Hz frame stream
  → Profile and optimize for target timing
  → Validate concurrency safety

Phase 4 (Mac - Final Validation): Pre-Deployment
  → Complete integration testing with all components
  → Document deployment requirements for Pi
  → Create Pi-specific setup script
  → Tag release version in git
  → Prepare deployment checklist

Phase 5 (Pi - Deployment): Hardware Integration
  → git pull on Raspberry Pi
  → Install headless Open3D (if GUI not needed)
  → Run validation with golden_test_data.pcd
  → Integrate with hardware point cloud source
  → Performance tuning for 4Hz on Pi hardware
  → Production deployment and monitoring
```

### Why Mac-First Approach?

**Development Speed**
- Full IDE with debugging, linting, autocomplete
- Faster iteration cycles (no SSH lag)
- Easy git operations and version control
- Multiple terminal windows for parallel testing

**Resource Availability**
- More RAM and faster CPU during development
- No hardware constraints during prototyping
- Can run intensive visualization without lag
- Easy rollback with git if issues arise

**Testing Flexibility**
- Test with Open3D's full visualization capabilities
- Validate all pipeline stages interactively in notebooks
- Profile performance without hardware noise
- Debug threading/concurrency in comfortable environment

**Risk Reduction**
- Don't discover bugs during Pi deployment
- Validate complete system before hardware commitment
- Test edge cases with various point cloud datasets
- Ensure 4Hz target is achievable before deploying

**Pi-Specific Concerns (Handle Last)**
- Headless Open3D installation (deployment concern)
- ARM64 package compatibility (deployment concern)
- GPIO/camera hardware integration (deployment concern)
- Real-time performance tuning (optimization after validation)
- Power/thermal constraints (production concern)

## 2. Target File Structure

### Phase 1: Sequential Module Extraction ✅ COMPLETE

```
/Users/msmith/pw-b0bcat/
├── pipeline/
│   ├── __init__.py
│   ├── ground_plane.py          # Stages 1 & 2
│   ├── hazard_detection.py      # Stages 3 & 4 (sequential initially)
│   ├── classification.py        # Stage 5
│   ├── rendering.py             # Stage 6
│   └── main.py                  # Sequential orchestrator (Phase 1)
├── Parameters.json              # Runtime config (updated by interface)
├── Defaults.json                # Factory defaults template
└── interface/
    └── interface.py             # Tkinter parameter control GUI
```

### Phase 2: Interface Integration (Current)

```
/Users/msmith/pw-b0bcat/
├── interface/
│   ├── __init__.py
│   ├── parameter_control.py     # Tkinter GUI with sliders (from Cell 12)
│   └── visualization.py         # 3D matplotlib window (from Cell 13)
├── main.py                      # Updated to include GUI launch option
└── Parameters.json              # Runtime config (updated by interface)
```

### Phase 3: Concurrent Architecture (Future)

```
/Users/msmith/pw-b0bcat/
├── pipeline/
│   ├── ...
│   ├── data_producer.py         # PointCloud frame simulator
│   └── main.py                  # Concurrent orchestrator with threading
```

**Module Descriptions**:

- **`ground_plane.py`:** Stages 1 & 2 combined (Ground Plane Segmentation + Pre-cluster Filtering)
  - Input: `pcd_frame`, `config`
  - Output: `ground_PC`, `positive_points_PC`, `negative_points_PC`, `plane_equation`
  
- **`hazard_detection.py`:** Stages 3 & 4 (Phase 1: sequential, Phase 2: parallel)
  - **Stage 3** - `detect_positive_hazards()`: DBSCAN clustering → `positive_cluster_list`, `noise_PC`
  - **Stage 4** - `detect_negative_hazards()`: Hybrid depth map → `depth_map_array`, grid metadata
  
- **`classification.py`:** Stage 5 (Hazard Classification)
  - Input: `positive_cluster_list`, `depth_map_array`, `plane_equation`, grid metadata, `config`
  - Output: `bounding_box_list`, `hazard_summary`
  
- **`rendering.py`:** Stage 6 (Output Generation)
  - Input: `ground_PC`, `noise_PC`, `bounding_box_list`, `hazard_summary`, `plane_equation`
  - Output: `render_dict` (matplotlib/tkinter compatible)
  
- **`main.py`:** Pipeline orchestrator
  - Phase 1: Sequential execution (load frame → Stage 1 → 2 → 3 → 4 → 5 → 6)
  - Phase 2: Threaded execution with parallel Stages 3 & 4

## 3. Refactoring Steps

### Phase 1: Sequential Extraction ✅ COMPLETE

**Status**: All steps completed. See `IMPLEMENTATION_LOG.md` for details.

Summary of completed work:
- ✅ Step 1: `ground_plane.py` - Stages 1 & 2 extracted
- ✅ Step 2: `hazard_detection.py` - Stages 3 & 4 extracted
- ✅ Step 3: `classification.py` - Stage 5 extracted
- ✅ Step 4: `rendering.py` - Stage 6 extracted
- ✅ Step 5: `main.py` - Sequential orchestrator created
- ✅ Validation: Pipeline tested and producing correct results

### Phase 2: Interface Integration (Current Steps)

#### Step 1: Extract Parameter Control GUI (Notebook Cell 12)

Source: `pipeline-final-notebook.ipynb` Cell 12

**Create**: `interface/parameter_control.py`

**Function**: `launch_parameter_gui(config_path='Parameters.json')`

Logic:
- Create Tkinter window with sliders for all parameters
- Load current values from Parameters.json
- Update Parameters.json on slider change (atomic writes)
- Real-time debouncing (150ms delay)
- Unit conversion: RANSAC slider (cm) → file (meters)
- Status display showing last update timestamp

**Features**:
- Sliders for: RANSAC distance, DBSCAN eps/min_points, depth thresholds
- "Reset to Defaults" button
- "Reload Pipeline" button (for testing)
- Current values display

---

#### Step 2: Extract 3D Visualization Window (Notebook Cell 13)

Source: `pipeline-final-notebook.ipynb` Cell 13

**Create**: `interface/visualization.py`

**Function**: `create_visualization_window(render_dict) -> Figure`

Logic:
- Create matplotlib 3D figure
- Plot ground points (green), noise points (grey)
- Draw bounding boxes for hazards (red=rocks, orange=craters)
- Display hazard summary as text overlay
- Interactive rotation/zoom controls
- Embed in Tkinter window for unified interface

**Returns**: matplotlib Figure object (can be embedded or shown standalone)

---

#### Step 3: Integrate Interface with Pipeline

**Modify**: `main.py`

Add GUI mode:
```python
def main_with_gui():
    """Launch pipeline with parameter control interface"""
    import threading
    from interface.parameter_control import launch_parameter_gui
    from interface.visualization import create_visualization_window
    
    # Launch parameter control in separate thread
    gui_thread = threading.Thread(target=launch_parameter_gui)
    gui_thread.daemon = True
    gui_thread.start()
    
    # Run pipeline and show visualization
    config = load_config()
    pcd_frame = load_test_data()
    render_dict = process_frame(pcd_frame, config)
    create_visualization_window(render_dict)
```

Add command-line arguments:
```bash
python main.py              # Headless mode (current behavior)
python main.py --gui        # Launch with parameter control + visualization
python main.py --visualize  # Run once and show 3D plot
```

---

#### Step 4: Test Integrated System

**Validation Tasks**:
1. Launch GUI mode: `python main.py --gui`
2. Verify parameter sliders update Parameters.json
3. Reload pipeline and verify parameters take effect
4. Verify 3D visualization displays correctly
5. Test "Reset to Defaults" functionality
6. Verify interface persists changes across restarts

---

## 3.1 Original Phase 1 Steps (Archived for Reference)

### Step 1: Extract `ground_plane.py` (Stages 1 & 2)

Source: Notebook Cells 5-6

**Function**: `segment_and_filter(pcd_frame, config) -> tuple`

Logic:
1. **Stage 1**: RANSAC ground plane segmentation
   - Extract parameters: `config['ransac']['distance_threshold']`, `ransac_n`, `num_iterations`
   - Run `pcd_frame.segment_plane()` → `plane_equation`, `inlier_indices`
   - Calculate `inlier_ratio`, check against `config['thresholds']['inlier_ratio']`
   - Split into `ground_PC` and `non_ground_PC`
   
2. **Stage 2**: Pre-cluster filtering by signed distance
   - Normalize plane equation (ensure Z component positive)
   - Calculate signed distances: `a*x + b*y + c*z + d`
   - Split `non_ground_PC` into `positive_points_PC` (above) and `negative_points_PC` (below)

**Returns**: `(ground_PC, positive_points_PC, negative_points_PC, plane_equation)`

**Reliability Check**: If `inlier_ratio < threshold`, raise exception or return None to signal frame skip

---

### Step 2: Extract `hazard_detection.py` (Stages 3 & 4)

Source: Notebook Cells 7-8

**Function 1**: `detect_positive_hazards(positive_points_PC, config) -> tuple`

Logic:
- Extract DBSCAN parameters: `config['dbscan']['eps']`, `min_points`
- Run `positive_points_PC.cluster_dbscan()` → `labels_array`
- Group into `positive_cluster_list` (list of PointClouds) and `noise_PC`

**Returns**: `(positive_cluster_list, noise_PC)`

---

**Function 2**: `detect_negative_hazards(ground_PC, negative_points_PC, plane_equation, config) -> tuple`

Logic:
1. Extract parameters: `voxel_size`, `depth_window`, `depth_threshold` from `config['thresholds']`
2. Quantize ground points into 2D height map grid
3. Add partial measurements from negative_points_PC
4. Generate baseline map via `grey_dilation()`
5. Compute depth map: `baseline - height_map`
6. Infer unseen areas using `distance_transform_edt()`

**Returns**: `(depth_map_array, grid_x_size, grid_y_size, min_bound, height_map_2d, voxel_size)`

*(Need grid metadata for Stage 5 crater localization)*

---

### Step 3: Extract `classification.py` (Stage 5)

Source: Notebook Cell 9

**Function**: `classify_hazards(positive_cluster_list, depth_map_array, plane_equation, grid_metadata, config) -> tuple`

Logic:
1. **Slope Analysis**: Calculate angle between plane normal and Z-axis → `slope_hazard`, `slope_angle_deg`
2. **Crater Detection**: Check if any depth > `depth_threshold` → `crater_detected`, `max_crater_depth`, locate grid position
3. **Rock Detection**: Analyze bounding boxes from clusters, filter by size criteria → `rock_clusters` list

**Returns**: `(bounding_box_list, hazard_summary)`

Where:
- `bounding_box_list`: List of dicts with `type`, `min_bound`, `max_bound`, `center`, `extent`, `color`
- `hazard_summary`: Dict with `slope_hazard`, `slope_angle_deg`, `crater_detected`, `num_rock_hazards`, `total_hazards`

---

### Step 4: Extract `rendering.py` (Stage 6)

Source: Notebook Cell 10

**Function**: `generate_render_dict(ground_PC, noise_PC, bounding_box_list, hazard_summary, plane_equation) -> dict`

Logic:
- Convert PointClouds to NumPy arrays with colors
- Assemble `render_dict` with all visualization data (matplotlib/tkinter compatible)

**Returns**: `render_dict` with keys:
- `ground_points`, `ground_colors` (Nx3 NumPy arrays)
- `noise_points`, `noise_colors` (Nx3 NumPy arrays)
- `bounding_boxes` (list of dicts)
- `hazard_summary` (dict)
- `plane_equation` (dict)

---

### Step 5: Create `main.py` (Sequential Orchestrator)

**Phase 1 Implementation**: Single-threaded, frame-by-frame processing

```python
import open3d as o3d
import json
from pipeline import ground_plane, hazard_detection, classification, rendering

def load_config():
    """Load Parameters.json, initialize from Defaults.json if missing"""
    # Implementation from notebook Cell 4
    
def process_frame(pcd_frame, config):
    """Execute full pipeline for one frame"""
    # Stage 1 & 2
    ground_PC, positive_PC, negative_PC, plane_eq = ground_plane.segment_and_filter(pcd_frame, config)
    
    # Stage 3
    cluster_list, noise_PC = hazard_detection.detect_positive_hazards(positive_PC, config)
    
    # Stage 4
    depth_map, grid_meta = hazard_detection.detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
    
    # Stage 5
    bbox_list, hazard_summary = classification.classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config)
    
    # Stage 6
    render_dict = rendering.generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq)
    
    return render_dict

def main():
    config = load_config()
    pcd_frame = o3d.io.read_point_cloud('golden_test_data.pcd')
    render_dict = process_frame(pcd_frame, config)
    print(f"✓ Pipeline complete: {render_dict['hazard_summary']['total_hazards']} hazards detected")

if __name__ == "__main__":
    main()
```

## 4. Phase 3: Add Concurrency (Future Enhancement)

**Objective**: Parallelize Stages 3 & 4 to improve throughput (target 4Hz frame rate on Raspberry Pi 5)

### Concurrent Architecture

The `process_frame()` function in `main.py` will be modified:

1.  **Sequential Pre-processing (Stages 1 & 2):**
    -   Call `ground_plane.segment_and_filter(pcd, config)` → `ground_PC`, `positive_PC`, `negative_PC`, `plane_equation`

2.  **Spawn Parallel Worker Threads:**
    ```python
    import threading
    import queue
    
    results_queue = queue.Queue()
    
    def worker_stage3():
        cluster_list, noise_PC = hazard_detection.detect_positive_hazards(positive_PC, config)
        results_queue.put(('stage3', cluster_list, noise_PC))
    
    def worker_stage4():
        depth_map, grid_meta = hazard_detection.detect_negative_hazards(ground_PC, negative_PC, plane_eq, config)
        results_queue.put(('stage4', depth_map, grid_meta))
    
    # Launch parallel threads
    t3 = threading.Thread(target=worker_stage3)
    t4 = threading.Thread(target=worker_stage4)
    t3.start()
    t4.start()
    ```

3.  **Synchronize:** Wait for both threads to complete
    ```python
    results = {}
    for _ in range(2):
        stage_id, *data = results_queue.get()
        results[stage_id] = data
    
    t3.join()
    t4.join()
    
    cluster_list, noise_PC = results['stage3']
    depth_map, grid_meta = results['stage4']
    ```

4.  **Sequential Post-processing (Stages 5 & 6):**
    -   Stage 5: `classify_hazards()` → `bbox_list`, `hazard_summary`
    -   Stage 6: `generate_render_dict()` → `render_dict`

### Data Producer (Continuous Streaming)

**`data_producer.py`**: Simulates hardware interface

```python
import queue
import time
import open3d as o3d

def producer_loop(data_queue, frame_rate_hz=4):
    """Continuously load test frames and push to queue"""
    while True:
        pcd_frame = o3d.io.read_point_cloud('golden_test_data.pcd')
        data_queue.put(pcd_frame)
        time.sleep(1.0 / frame_rate_hz)
```

### Threading Model (Phase 2)

```
Producer Thread → [data_queue] → Consumer Thread → [render_queue] → Renderer Thread
                                        ↓
                          ┌─────────────┴─────────────┐
                          │     process_frame()       │
                          │   Stages 1-2 (sequential) │
                          └─────────────┬─────────────┘
                                        ↓
                          ┌─────────────┴─────────────┐
                          │   Parallel Worker Threads  │
                          │   Stage 3  │  Stage 4      │
                          └─────────────┬─────────────┘
                                        ↓
                          ┌─────────────┴─────────────┐
                          │   Stages 5-6 (sequential)  │
                          └────────────────────────────┘
```

## 5. Configuration Management

### Configuration Flow

```
Defaults.json (git tracked)  →  Parameters.json (git ignored)  →  Pipeline Stages
     ↑                                   ↕
     |                            Interface (Tkinter GUI)
     |                            ↓
     └────────────────── Initial copy on first run only
```

**Files**:
1. **`Defaults.json`**: Factory defaults template (version controlled)
   - Contains: `ransac`, `dbscan`, `thresholds`, `updated_unix_s`
   - Never modified at runtime
   
2. **`Parameters.json`**: Runtime configuration (git-ignored)
   - **First run**: Initialized from `Defaults.json` 
   - **Subsequent runs**: Loaded as-is (preserves interface changes)
   - Updated by `interface.py` with atomic writes + debouncing (150ms)
   - Read by `main.py` at startup
   - Structure: Same as Defaults.json + additional `interface` section

### Initialization Behavior

**Notebook Mode** (testing/development):
- Cell 4 **always resets** `Parameters.json` from `Defaults.json` on every kernel restart
- Ensures clean, predictable starting state for testing
- Interface changes only persist during single notebook session

**Production Mode** (`main.py`):
- **First run**: `load_config()` creates `Parameters.json` from `Defaults.json`
- **Subsequent runs**: `load_config()` loads existing `Parameters.json`
- Interface changes **persist across pipeline restarts**
- Use `load_config(force_reset=True)` to manually reset to defaults

### Interface Integration

**`interface/interface.py`** (Tkinter GUI):
- On startup:
  - Checks if `Parameters.json` exists
  - If missing → copies from `Defaults.json`
  - If exists → loads current values and initializes sliders
- On slider change:
  - Updates both `config['interface']` (UI values) and `config['ransac']`/`config['dbscan']` (pipeline values)
  - Writes atomically: `tempfile` → `fsync` → `os.replace()`
  - Updates `updated_unix_s` timestamp
  - Unit conversion: RANSAC slider (cm) → pipeline (meters)

**`pipeline/config_loader.py`** (new module):
```python
from pipeline.config_loader import load_config, reload_config

# At pipeline startup
config = load_config()  # Initialize if missing, else load existing

# During execution (Phase 2)
config = reload_config()  # Reload to pick up interface changes
```

**`pipeline/main.py`**:
- Calls `load_config()` once at startup
- Passes `config` dict to all stage functions
- (Phase 2): Call `reload_config()` each frame for live parameter updates

### Function Signature Convention

All pipeline functions accept `config` as parameter:
```python
def segment_and_filter(pcd_frame, config: dict) -> tuple:
    distance_threshold = config['ransac']['distance_threshold']
    # ...
```

**No Direct Coupling**: Interface and pipeline communicate only through Parameters.json file

---

## 6. Current Notebook Validation Status

### Validated Sequential Pipeline

**Source**: `pipeline/pipeline-final-notebook.ipynb` (13 cells)

**Status**: ✓ **Fully functional and tested** - All stages execute successfully in sequence

**Structure**:
- Cell 1: Markdown title/overview
- Cell 2: Imports (numpy, open3d, json, scipy, matplotlib)
- Cell 3: Load test data (`golden_test_data.pcd`)
- Cell 4: Initialize/load Parameters.json from Defaults.json
- Cell 5: **Stage 1** - Ground Plane Segmentation (RANSAC)
- Cell 6: **Stage 2** - Pre-cluster Filtering (signed distance split)
- Cell 7: **Stage 3** - Positive Hazard Detection (DBSCAN clustering)
- Cell 8: **Stage 4** - Negative Hazard Detection (hybrid depth map)
- Cell 9: **Stage 5** - Hazard Classification (slope/rocks/craters)
- Cell 10: **Stage 6** - Output Generation (render_dict assembly)
- Cell 11: Markdown - Interface integration explanation
- Cell 12: Interface Implementation (Tkinter GUI with parameter sliders)
- Cell 13: 3D Visualization Window (matplotlib embedded in tkinter)

**Key Features**:
- ✓ All Open3D operations validated
- ✓ Configuration loaded from Parameters.json
- ✓ Interface integration demonstrated (writes to Parameters.json)
- ✓ 3D visualization working (render_dict → matplotlib → tkinter)
- ✓ All numpy array conversions validated (Open3D → NumPy)
- ✓ Bounding box generation and formatting validated

**Data Flow Validated**:
```
pcd_frame (Open3D PointCloud)
  ↓ Stage 1-2
ground_PC, positive_PC, negative_PC, plane_equation
  ↓ Stage 3
positive_cluster_list (list[PointCloud]), noise_PC
  ↓ Stage 4
depth_map_array (1D numpy), grid metadata
  ↓ Stage 5
bounding_box_list (list[dict]), hazard_summary (dict)
  ↓ Stage 6
render_dict (numpy arrays + python primitives)
  ↓ Visualization
matplotlib 3D plot in tkinter window
```

**Next Step**: Extract this validated logic into production modules following Phase 1 steps above

**Refactoring Priority**:
1. Start with `ground_plane.py` (Cells 5-6) - simplest extraction
2. Then `hazard_detection.py` (Cells 7-8) - independent functions
3. Then `classification.py` (Cell 9) - depends on 1+2
4. Then `rendering.py` (Cell 10) - depends on 1+2+3
5. Finally `main.py` - orchestrates all modules

**Testing Strategy**: After each module extraction, compare output against notebook cell results to ensure identical behavior
