# Pipeline Architecture Documentation

**Version**: Phase 3.5 Complete  
**Last Updated**: 2025-11-16  
**Target Platform**: Raspberry Pi 5 (8GB) running Python 3.11.2

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Execution Modes](#execution-modes)
3. [Data Flow Architecture](#data-flow-architecture)
4. [Module Organization](#module-organization)
5. [Threading Model](#threading-model)
6. [Configuration System](#configuration-system)
7. [Interface Components](#interface-components)
8. [Synchronization Mechanisms](#synchronization-mechanisms)
9. [File Structure Reference](#file-structure-reference)

---

## System Overview

The PointCloud Hazard Detection Pipeline is a real-time 3D spatial intelligence system that processes point cloud data to identify and classify terrain hazards (craters, rocks, slopes) for operator visualization.

### Core Capabilities

- **Sequential Processing**: Single-frame pipeline execution (Phase 1)
- **Parallel Processing**: Concurrent execution of Stages 3 & 4 (Phase 3)
- **Continuous Streaming**: Producer/consumer pattern for live data (Phase 3)
- **Real-time GUI**: Live 3D visualization with interactive controls (Phase 3.5)
- **Parameter Control**: Runtime configuration adjustment via GUI
- **Live Config Reload**: Dynamic parameter updates during streaming

### Performance Metrics

| Platform | Processing Rate | Mode |
|----------|----------------|------|
| Mac (M-series) | 328 Hz | Parallel |
| Mac (M-series) | 250 Hz | Sequential |
| Raspberry Pi 5 (projected) | ~22 Hz | Parallel |
| **Target** | **4 Hz** | Any |

---

## Execution Modes

The system supports four primary execution modes:

### 1. Single-Frame Console Mode (Phase 1)
```bash
python main.py
```

**Flow**: Load config → Process one frame → Print summary → Exit

**Use Case**: Basic pipeline validation, testing

### 2. Single-Frame with Visualization (Phase 2)
```bash
python main.py --visualize            # Matplotlib 3D plot
python main.py --gui                  # Parameter control GUI
python main.py --integrated           # Unified GUI (recommended)
```

**Flow**: Process frame → Display results → GUI/visualization → Exit

**Use Case**: Interactive parameter tuning, result inspection

### 3. Continuous Streaming (Phase 3)
```bash
python main.py --continuous --frames 100 --rate 4.0
```

**Flow**: Producer generates frames → Consumer processes → Console logging

**Use Case**: Performance testing, stress testing, headless operation

### 4. Streaming with GUI (Phase 3.5)
```bash
python main.py --continuous-gui --frames 50 --rate 5.0
```

**Flow**: Producer → Consumer → Render queue → Real-time GUI updates

**Use Case**: Operator visualization, live hazard monitoring

---

## Data Flow Architecture

### High-Level Pipeline Stages

```
┌─────────────────────────────────────────────────────────────┐
│                    INPUT: PointCloud Frame                   │
│                     (500 points, 1m² area)                   │
└──────────────────────────┬──────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ Stage 1: Ground Plane Segmentation (RANSAC)                 │
│   Output: ground_PC, non-ground_PC, plane_equation          │
│   Validation: inlier_ratio ≥ 0.65 (reliability check)       │
└──────────────────────────┬──────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ Stage 2: Pre-cluster Filtering (Signed Distance)            │
│   Output: positive_PC (above plane), negative_PC (below)    │
│   Basis: Partition outliers by distance to plane            │
└──────────────────────────┬──────────────────────────────────┘
                           ↓
                    ┌──────┴───────┐
                    │  PARALLEL    │
                    │  (Phase 3)   │
                    └──────┬───────┘
            ┌───────────────┴───────────────┐
            ↓                               ↓
┌───────────────────────────┐   ┌──────────────────────────┐
│ Stage 3: Positive Hazards │   │ Stage 4: Negative Hazards│
│   DBSCAN clustering       │   │   Hybrid depth map       │
│   Output: cluster_list,   │   │   Output: depth_map,     │
│           noise_PC        │   │           grid_meta      │
└───────────┬───────────────┘   └──────────┬───────────────┘
            └───────────────┬───────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Stage 5: Hazard Classification                              │
│   Analyze: slopes, craters, rocks                           │
│   Output: bbox_list, hazard_summary                         │
└──────────────────────────┬──────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ Stage 6: Render Dictionary Generation                       │
│   Convert: Open3D → NumPy arrays                            │
│   Package: All data for visualization                       │
│   Output: render_dict (ground, noise, bboxes, metadata)     │
└──────────────────────────┬──────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│              OUTPUT: Visualization / GUI Display             │
└─────────────────────────────────────────────────────────────┘
```

### Data Structures at Each Stage

**After Stage 1:**
```python
ground_PC: o3d.geometry.PointCloud           # Ground plane inliers
non_ground_PC: o3d.geometry.PointCloud       # Outliers
plane_equation: np.ndarray (4,)              # [a, b, c, d] coefficients
```

**After Stage 2:**
```python
positive_PC: o3d.geometry.PointCloud         # Points above plane (rocks)
negative_PC: o3d.geometry.PointCloud         # Points below plane (craters)
```

**After Stage 3:**
```python
cluster_list: List[o3d.geometry.PointCloud]  # Detected rock clusters
noise_PC: o3d.geometry.PointCloud            # DBSCAN noise points
```

**After Stage 4:**
```python
depth_map: np.ndarray (grid_x, grid_y)       # 2D depth values
grid_meta: dict {
    'grid_x': int, 'grid_y': int,            # Grid dimensions
    'voxel_size': float,                      # 0.04m (4cm)
    'x_min': float, 'y_min': float            # Grid origin
}
```

**After Stage 5:**
```python
bbox_list: List[dict] = [
    {
        'type': 'rock' | 'crater',
        'min_bound': [x, y, z],
        'max_bound': [x, y, z],
        'center': [x, y, z],
        'dimensions': [w, d, h]
    }
]

hazard_summary: dict {
    'slope_hazard': bool,
    'slope_angle_deg': float,
    'crater_hazard': bool,
    'num_craters': int,
    'max_crater_depth_m': float,
    'rock_hazard': bool,
    'num_rocks': int
}
```

**After Stage 6 (render_dict):**
```python
render_dict: dict {
    'ground_points': np.ndarray (N, 3),       # XYZ coordinates
    'ground_colors': np.ndarray (N, 3),       # RGB [0, 1]
    'noise_points': np.ndarray (M, 3),
    'noise_colors': np.ndarray (M, 3),
    'bounding_boxes': List[dict],             # From bbox_list
    'hazard_summary': dict,                   # From Stage 5
    'plane_equation': np.ndarray (4,),
    'plane_normal': np.ndarray (3,)
}
```

---

## Module Organization

### Pipeline Core (`pipeline/`)

#### `ground_plane.py`
**Purpose**: Stages 1 & 2 implementation

**Key Function:**
```python
def segment_and_filter(pcd_frame, config) -> Tuple[PointCloud, PointCloud, PointCloud, ndarray]:
    """
    Returns: (ground_PC, positive_PC, negative_PC, plane_equation)
    
    Stage 1: RANSAC segmentation with reliability check
    Stage 2: Pre-cluster filtering by signed distance
    """
```

**Configuration Used:**
- `config['ransac']['distance_threshold']`
- `config['ransac']['num_iterations']`
- `config['ransac']['ransac_n']`
- `config['ransac']['inlier_ratio']` (reliability threshold)

**Exception Raised:**
- `GroundPlaneReliabilityError` if inlier ratio < threshold

---

#### `hazard_detection.py`
**Purpose**: Stages 3 & 4 implementation

**Key Functions:**
```python
def detect_positive_hazards(positive_PC, config) -> Tuple[List[PointCloud], PointCloud]:
    """
    Stage 3: DBSCAN clustering for above-ground obstacles
    Returns: (cluster_list, noise_PC)
    """

def detect_negative_hazards(ground_PC, negative_PC, plane_eq, config) -> Tuple[ndarray, dict]:
    """
    Stage 4: Hybrid depth map for craters/drop-offs
    Returns: (depth_map, grid_meta)
    
    Process:
    1. Voxel quantization of ground points
    2. Project negative measurements
    3. Grey dilation for baseline
    4. Compute depth = baseline - height
    5. Infer unseen areas using plane equation
    """
```

**Configuration Used:**
- `config['dbscan']['eps']` (clustering radius)
- `config['dbscan']['min_points']` (min cluster size)
- `config['voxel_size']` (grid resolution, 0.04m)
- `config['depth_window_m']` (dilation window, 1.0m)

---

#### `classification.py`
**Purpose**: Stage 5 implementation

**Key Function:**
```python
def classify_hazards(cluster_list, depth_map, plane_eq, grid_meta, config) -> Tuple[List[dict], dict]:
    """
    Stage 5: Geometric analysis and bounding box generation
    Returns: (bbox_list, hazard_summary)
    
    Analysis:
    1. Slope analysis (plane normal vs vertical)
    2. Crater detection (depth threshold)
    3. Rock detection (cluster bounding boxes)
    """
```

**Configuration Used:**
- `config['slope_threshold_deg']` (35°)
- `config['crater_threshold_m']` (0.04m)

---

#### `rendering.py`
**Purpose**: Stage 6 implementation

**Key Function:**
```python
def generate_render_dict(ground_PC, noise_PC, bbox_list, hazard_summary, plane_eq) -> dict:
    """
    Stage 6: Output assembly for visualization
    Returns: render_dict
    
    Conversion:
    - Open3D PointCloud → NumPy arrays
    - Color assignment (green=ground, grey=noise)
    - Metadata packaging
    """
```

---

#### `config_loader.py`
**Purpose**: Configuration management

**Key Functions:**
```python
def load_config(force_reset=False) -> dict:
    """
    Initialize Parameters.json from Defaults.json on first run.
    Load configuration for pipeline execution.
    """

def reload_config() -> dict:
    """
    Reload Parameters.json without restart.
    Used in continuous streaming mode (Phase 3).
    """
```

**Files:**
- `Defaults.json` - Factory defaults (version controlled)
- `Parameters.json` - Runtime config (auto-generated, user-editable)

---

#### `data_producer.py` (Phase 3)
**Purpose**: Frame streaming for continuous mode

**Key Class:**
```python
class FrameProducer:
    """
    Simulated frame producer for continuous processing.
    
    Modes:
    1. Iterator (single-threaded): generate_frames()
    2. Threaded (producer/consumer): run_threaded()
    """
    
    def __init__(self, pcd_path, frame_rate=4.0, add_noise=False):
        """
        Args:
            frame_rate: Target Hz (default 4.0 for Pi)
            add_noise: Add Gaussian noise (5mm stddev)
        """
    
    def run_threaded(self, data_queue, max_frames=None, stop_event=None):
        """
        Producer thread: Generate frames → push to data_queue
        """
```

---

### Interface Components (`interface/`)

#### `interface.py` (Phase 2)
**Purpose**: Parameter control GUI (legacy standalone)

**Key Function:**
```python
def launch_gui(config_dict):
    """
    Tkinter window with parameter sliders:
    - RANSAC distance threshold (1-100 cm)
    - DBSCAN epsilon (0.05-2.0 m)
    - DBSCAN min points (1-20)
    
    Features:
    - Debounced writes (150ms)
    - Atomic JSON saves
    - Real-time updates to Parameters.json
    """
```

---

#### `visualization.py` (Phase 2)
**Purpose**: 3D point cloud visualization (legacy standalone)

**Key Function:**
```python
def launch_visualization(render_dict):
    """
    Matplotlib 3D scatter plot:
    - Ground points (green)
    - Noise points (grey)
    - Bounding boxes (red/orange wireframes)
    - Navigation toolbar (zoom, pan, rotate, save)
    """
```

---

#### `integrated_gui.py` (Phase 2.5)
**Purpose**: Unified GUI combining visualization + controls

**Key Class:**
```python
class IntegratedGUI:
    """
    Single Tkinter window with:
    - Left panel: Embedded matplotlib 3D visualization
    - Right panel: Parameter sliders + hazard summary
    
    Architecture:
    - FigureCanvasTkAgg embeds matplotlib in Tkinter
    - NavigationToolbar2Tk for interactive controls
    - Resolves macOS framework conflicts
    """
```

---

#### `streaming_gui.py` (Phase 3.5)
**Purpose**: Real-time GUI for continuous streaming

**Key Class:**
```python
class StreamingIntegratedGUI:
    """
    Real-time 3D visualization with live updates.
    
    Features:
    - Non-blocking queue polling (100ms interval)
    - Pause/Resume button
    - Stop button (graceful shutdown)
    - Frame counter, FPS display
    - Queue size indicator
    
    Threading:
    - GUI runs on main thread (macOS requirement)
    - Polls render_queue for new frames
    - Updates visualization via matplotlib redraw
    """
    
    def _update_loop(self):
        """
        Polls render_queue every 100ms.
        Updates display if new frame available.
        Calculates FPS from update intervals.
        """
```

---

### Main Entry Point (`main.py`)

#### Core Function: `process_frame()`
```python
def process_frame(pcd_frame, config, parallel=True) -> dict:
    """
    Execute 6-stage pipeline on a single frame.
    
    Args:
        pcd_frame: Open3D PointCloud
        config: Configuration dict
        parallel: If True, run Stages 3 & 4 concurrently (Phase 3)
    
    Returns:
        render_dict: Complete visualization data
    
    Execution:
    - Sequential: Stage 1 → 2 → 3 → 4 → 5 → 6
    - Parallel: Stage 1 → 2 → [3 ∥ 4] → 5 → 6
    """
```

#### Continuous Mode Function
```python
def run_continuous_mode(pcd_path, frame_rate=4.0, max_frames=100, 
                       parallel=True, config_reload_interval=5.0):
    """
    Console-only continuous streaming (Phase 3).
    
    Architecture:
    - Producer thread: Generate frames at frame_rate Hz
    - Consumer loop: Process frames from data_queue
    - Config reload: Every 5 seconds
    - Render queue: Populated but not consumed (console mode)
    """
```

#### Streaming GUI Function
```python
def run_continuous_mode_with_gui(pcd_path, frame_rate=4.0, max_frames=100,
                                 parallel=True, config_reload_interval=5.0):
    """
    Real-time GUI streaming (Phase 3.5).
    
    Architecture:
    - Producer thread: Generate frames
    - Consumer thread: Process frames in background
    - Main thread: GUI with real-time updates
    - Render queue: Fed to GUI for visualization
    """
```

---

## Threading Model

### Phase 1: Single-Threaded (Sequential)
```
Main Thread
    ↓
Load Config
    ↓
Process Frame (Stages 1-6 sequential)
    ↓
Display/Exit
```

### Phase 2: Single-Threaded with GUI
```
Main Thread
    ↓
Load Config
    ↓
Process Frame
    ↓
Launch GUI (blocks until window closed)
    ↓
Exit
```

### Phase 3: Multi-Threaded Streaming (Console)
```
Producer Thread              Main Thread (Consumer)
     ↓                              ↓
[FrameProducer]             Load initial config
     ↓                              ↓
while running:                 While frames < max:
  generate()                     - Reload config (every 5s)
  data_queue.put() ──────→       - data_queue.get()
  sleep(interval)                - process_frame(parallel=True)
                                 - render_queue.put()
                                 - Log progress
                                    ↓
                              Cleanup & exit
```

**Parallel Execution within process_frame():**
```
Main Thread (Consumer)
     ↓
Stage 1 & 2 (sequential)
     ↓
     ├─── Thread A: Stage 3 ────┐
     └─── Thread B: Stage 4 ────┤
                                 ├──→ results_queue
     ┌───────────────────────────┘
     ↓
Stage 5 & 6 (sequential)
     ↓
Return render_dict
```

### Phase 3.5: Multi-Threaded Streaming (GUI)
```
Producer Thread         Consumer Thread           Main Thread (GUI)
     ↓                        ↓                         ↓
[FrameProducer]        Load config              [StreamingGUI]
     ↓                        ↓                         ↓
while running:          While not stopped:       _update_loop():
  generate()              - Reload config          While running:
  data_queue.put() ──→      - data_queue.get()       - render_queue.get()
  sleep()                   - process_frame()  ←─      - Update 3D plot
                            - render_queue.put() ─     - Update FPS
                                                       - sleep(0.1)
                                                       - Check pause/stop
```

**Key Threading Constraints:**
- **macOS GUI requirement**: Tkinter must run on main thread
- **Consumer in background**: Allows GUI to remain responsive
- **Non-blocking queues**: Prevents deadlocks during shutdown

---

## Configuration System

### Configuration Hierarchy

```
Defaults.json (Factory)
      ↓
  First Run
      ↓
Parameters.json (Runtime) ←──── GUI Updates
      ↓                              ↑
  load_config()                      │
      ↓                              │
  Pipeline Execution        Slider drag events
      ↓                              │
  reload_config() ───────────────────┘
   (every 5s in
    continuous mode)
```

### Configuration Structure

```json
{
  "ransac": {
    "distance_threshold": 0.01,    // meters (1 cm)
    "num_iterations": 1000,
    "ransac_n": 3,
    "inlier_ratio": 0.65           // reliability threshold
  },
  "dbscan": {
    "eps": 0.05,                   // meters (5 cm)
    "min_points": 10
  },
  "voxel_size": 0.04,              // meters (4 cm grid)
  "depth_window_m": 1.0,           // dilation window
  "crater_threshold_m": 0.04,      // hazard detection
  "slope_threshold_deg": 35.0,     // slope hazard
  "interface": {
    "ransac_distance_cm": 1.0,     // UI slider state
    "dbscan_eps_m": 0.05,
    "dbscan_min_points": 10
  },
  "updated_unix_s": 1763323602     // timestamp
}
```

### Configuration Management Rules

1. **Initialization**: `load_config()` creates `Parameters.json` from `Defaults.json` if missing
2. **Persistence**: User changes via GUI are saved atomically
3. **Live reload**: In continuous mode, config reloads every 5 seconds
4. **Atomic writes**: Temp file → fsync → rename (prevents corruption)
5. **Debouncing**: Slider changes wait 150ms before writing

---

## Synchronization Mechanisms

### 1. Thread-Safe Queues

**Implementation:**
```python
from queue import Queue

data_queue = Queue(maxsize=10)      # Producer → Consumer
render_queue = Queue(maxsize=50)    # Consumer → GUI
results_queue = Queue()              # Stage 3/4 → Main
```

**Properties:**
- Built-in thread safety (no explicit locks needed)
- Blocking `put()` and `get()` with timeout support
- Fixed size prevents memory overflow
- FIFO ordering guaranteed

**Usage Patterns:**
```python
# Producer (non-blocking with timeout)
try:
    data_queue.put(frame, timeout=0.1)
except queue.Full:
    pass  # Skip frame if consumer slow

# Consumer (blocking with timeout)
try:
    frame = data_queue.get(timeout=1.0)
except queue.Empty:
    continue  # Check stop event
```

---

### 2. Threading.Event for Coordination

**Implementation:**
```python
import threading

stop_event = threading.Event()
```

**Usage:**
```python
# Signal stop from main thread
stop_event.set()

# Check in worker threads
while not stop_event.is_set():
    # Continue processing
```

**Benefits:**
- Atomic operations (thread-safe)
- Non-blocking checks
- Efficient signaling (no busy-waiting)
- Standard Python pattern

---

### 3. Thread Lifecycle Management

**Startup:**
```python
producer_thread = threading.Thread(
    target=producer.run_threaded,
    args=(data_queue, max_frames, stop_event),
    name="FrameProducer",
    daemon=True  # Prevents process hang on exit
)
producer_thread.start()
```

**Shutdown:**
```python
stop_event.set()                      # Signal stop
producer.stop()                       # Producer-specific cleanup
producer_thread.join(timeout=2.0)     # Wait for completion
```

**Properties:**
- `daemon=True`: Thread won't prevent program exit
- `join(timeout=...)`: Bounded wait time
- `stop_event`: Graceful shutdown signal

---

### 4. Result Collection (Parallel Stages)

**Implementation:**
```python
results_queue = queue.Queue()

def worker_stage3():
    result = detect_positive_hazards(...)
    results_queue.put(('stage3', result, None))

def worker_stage4():
    result = detect_negative_hazards(...)
    results_queue.put(('stage4', result, None))

# Launch threads
t3.start()
t4.start()

# Collect results (order-independent)
results = {}
for _ in range(2):
    stage_id, data, error = results_queue.get()
    results[stage_id] = data
```

**Properties:**
- Order-independent collection
- Error propagation support
- Blocking wait ensures both complete

---

### Known Synchronization Issues

**⚠️ Issue 1: Producer.running flag not thread-safe**
```python
# Current (data_producer.py)
self.running = False  # Plain boolean, race condition possible

# Recommended fix
self._stop_event = threading.Event()
# Use: self._stop_event.set() and .is_set()
```

**⚠️ Issue 2: Config reload lacks locking**
```python
# Current (main.py)
config = reload_config()  # Not atomic

# Recommended fix
config_lock = threading.Lock()
with config_lock:
    config = reload_config()
```

**⚠️ Issue 3: Statistics counters not atomic**
```python
# Current (data_producer.py)
self.frames_produced += 1  # Not thread-safe

# Recommended fix
with self._frames_lock:
    self.frames_produced += 1
```

---

## File Structure Reference

```
pw-b0bcat/
├── main.py                          # Entry point, execution modes
├── Defaults.json                    # Factory configuration
├── Parameters.json                  # Runtime configuration (auto-generated)
├── requirements.txt                 # Python dependencies
│
├── pipeline/
│   ├── __init__.py
│   ├── ground_plane.py              # Stages 1 & 2
│   ├── hazard_detection.py          # Stages 3 & 4
│   ├── classification.py            # Stage 5
│   ├── rendering.py                 # Stage 6
│   ├── config_loader.py             # Configuration management
│   ├── data_producer.py             # Frame streaming (Phase 3)
│   ├── golden_test_data.pcd         # Test dataset (500 points)
│   │
│   └── Documentation/
│       ├── PLAN.md                  # Original design document
│       ├── IMPLEMENTATION_LOG.md    # Development history
│       ├── ARCHITECTURE.md          # This document
│       ├── TEST_PLAN.md             # Testing strategy
│       └── *.md                     # Other technical docs
│
├── interface/
│   ├── __init__.py
│   ├── interface.py                 # Parameter GUI (Phase 2)
│   ├── visualization.py             # 3D visualization (Phase 2)
│   ├── integrated_gui.py            # Unified GUI (Phase 2.5)
│   ├── streaming_gui.py             # Real-time GUI (Phase 3.5)
│   └── config.json                  # Interface configuration
│
├── test_phase3_threading.py         # Phase 3 test suite
├── test_gui_fix.py                  # GUI threading validation
├── test_phase2_integration.py       # Phase 2 integration tests
├── validate_pipeline.py             # Pipeline correctness tests
│
└── venv-mac/                        # Virtual environment (Mac)
    ├── bin/
    ├── lib/
    └── ...
```

### Key Dependencies

**Core Libraries:**
- `open3d` - Point cloud processing, RANSAC, DBSCAN
- `numpy` - Array operations, numerical computing
- `scipy` - Grey dilation (baseline map generation)

**Interface:**
- `matplotlib` - 3D visualization, plotting
- `tkinter` - GUI framework (Python standard library)

**Configuration:**
- `json` - Configuration file parsing
- `pathlib` - Path manipulation

**Threading:**
- `threading` - Thread management (Python standard library)
- `queue` - Thread-safe queues (Python standard library)

---

## Performance Characteristics

### Stage Timing Breakdown (Mac M-series)

| Stage | Time (ms) | Bottleneck? | Parallelized? |
|-------|-----------|-------------|---------------|
| 1: Ground Plane | 1.0 | Yes | No |
| 2: Pre-filter | 0.1 | No | No |
| 3: Positive Hazards | 0.5 | Minor | Yes (Phase 3) |
| 4: Negative Hazards | 0.5 | Minor | Yes (Phase 3) |
| 5: Classification | 0.5 | No | No |
| 6: Rendering | <0.1 | No | No |
| **Total (Sequential)** | **2.6** | | |
| **Total (Parallel)** | **2.1** | | 1.24x speedup |

### Raspberry Pi Projections

**Assumptions:**
- Pi is 10-15x slower than Mac M-series
- Same algorithmic complexity

**Expected Performance:**
- Sequential: 2.6ms × 15 = 39ms/frame = 25.6 Hz
- Parallel: 2.1ms × 15 = 31.5ms/frame = 31.7 Hz
- **Both exceed 4 Hz target by 6-8x margin**

### Memory Usage

**Per Frame:**
- Input PointCloud: ~12 KB (500 points × 24 bytes)
- Ground plane: ~9 KB (375 points avg)
- Depth map: ~2.7 KB (26×25 grid × 4 bytes)
- Render dict: ~20 KB (arrays + metadata)
- **Total per frame**: ~40 KB

**Continuous Mode (10 frames buffered):**
- Queue memory: ~400 KB
- Negligible for 8GB Raspberry Pi

---

## Future Enhancements (Phase 4+)

### Planned Improvements

1. **Hardware Integration**
   - Connect to live point cloud sensor (RealSense, LiDAR)
   - Replace `FrameProducer` with actual sensor driver

2. **Headless Open3D**
   - Custom build for Raspberry Pi without X11
   - Alternative visualization strategies

3. **Advanced Synchronization**
   - Replace `self.running` boolean with `threading.Event`
   - Add `threading.Lock` for config reload
   - Atomic statistics counters

4. **Performance Optimization**
   - Profile on actual Raspberry Pi hardware
   - Optimize RANSAC iterations based on Pi timing
   - Consider early-stage downsampling if needed

5. **Production Features**
   - Logging system (structured logs)
   - Error recovery strategies
   - Watchdog for thread monitoring
   - Metrics collection (Prometheus/Grafana)

---

## Development Workflow

### For New Contributors

1. **Understand data flow**: Start with this document, review diagrams
2. **Read IMPLEMENTATION_LOG.md**: See evolution and decisions
3. **Study test files**: See expected behavior patterns
4. **Run tests**: Validate environment setup
5. **Modify incrementally**: Test each change before proceeding

### For Code Modifications

**Adding a new pipeline stage:**
1. Create function in appropriate module
2. Update `process_frame()` in `main.py`
3. Update data flow diagrams in this document
4. Add tests in `test_*.py` files
5. Update `IMPLEMENTATION_LOG.md`

**Adding a new execution mode:**
1. Add function in `main.py` (e.g., `run_new_mode()`)
2. Add command-line argument in `main()`
3. Update this document's "Execution Modes" section
4. Create test script if needed

**Modifying configuration:**
1. Update `Defaults.json` with new parameter
2. Update module code to use new parameter
3. Add GUI slider if user-adjustable
4. Document in this file's "Configuration System" section

### Testing Guidelines

**Unit tests**: Individual stage functions
**Integration tests**: Full pipeline execution
**Performance tests**: Timing and throughput validation
**Thread safety tests**: Stress testing with high frame rates

---

## References

- **IMPLEMENTATION_LOG.md**: Development history and decisions
- **PLAN.md**: Original design document
- **TEST_PLAN.md**: Testing strategy and validation
- **Python Threading Docs**: https://docs.python.org/3/library/threading.html
- **Open3D Documentation**: http://www.open3d.org/docs/

---

**Document Maintenance**: Update this file when:
- Adding new execution modes
- Modifying data structures
- Changing threading architecture
- Adding/removing modules
- Updating configuration schema
