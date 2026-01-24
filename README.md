# PointCloud Hazard Detection Pipeline

A real-time 3D point cloud processing pipeline for spatial intelligence hazard detection. Identifies and classifies terrain hazards (craters, rocks, slopes) for operator display.

**Target Platform**: Raspberry Pi 5 (8GB) running Python 3.11.2  
**Current Status**: Phase 3.5 Complete - Real-Time Streaming GUI  
**Processing Goal**: 4Hz refresh rate **EXCEEDED** (328 Hz on Mac)

---

## Features

### Pipeline Processing (6 Stages)
1. **Ground Plane Segmentation** - RANSAC-based plane fitting
2. **Pre-cluster Filtering** - Split non-ground points by signed distance
3. **Positive Hazard Detection** - DBSCAN clustering for above-ground obstacles (Parallel)
4. **Negative Hazard Detection** - Hybrid depth map for craters/drop-offs (Parallel)
5. **Hazard Classification** - Geometric analysis and bounding box generation
6. **Rendering** - Output assembly for visualization

### Phase 3: Threading & Optimization
- **Parallel Execution** - Stages 3 & 4 run concurrently (1.33x speedup)
- **Continuous Streaming** - Producer/consumer pattern with configurable frame rate
- **Live Config Reload** - Parameter updates every 5 seconds without restart
- **Performance** - 328 Hz on Mac (82x faster than 4Hz target)
- **Thread Safety** - Proper synchronization with queue-based communication

### Phase 3.5: Real-Time Streaming GUI
- **Live 3D Visualization** - Point cloud updates in real-time (100ms refresh)
- **Interactive Controls** - Pause/resume/stop buttons
- **Status Monitoring** - Frame counter, FPS display, queue size
- **Smooth Updates** - Non-blocking visualization without flickering
- **Thread Architecture** - Background processing with GUI on main thread

### User Interface (Phase 2.5)
- **Integrated GUI** (Recommended) - Single window combining:
  - Interactive 3D visualization with navigation toolbar
  - Real-time parameter adjustment sliders
  - Hazard summary display panel
  - Ground plane points (green), noise (grey), bounding boxes (red/orange)
- **Console Output** - Detailed text summary of pipeline results
- **Legacy Options** - Separate visualization and parameter GUI windows

---

## Installation

### Prerequisites
- Python 3.11.2
- macOS (for development) or Raspberry Pi OS (for deployment)

### Setup Virtual Environment
```bash
# Clone repository
git clone <repository-url>
cd pw-b0bcat

# Create virtual environment
python3 -m venv venv-mac
source venv-mac/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install Open3D separately (headless version for Pi)
pip install open3d
```

### Verify Installation
```bash
python test_phase2_integration.py
```

---

## Usage

### Basic Pipeline (Console Only)
```bash
python main.py
```
Runs the 6-stage pipeline and displays hazard summary in console.

### With 3D Visualization
```bash
python main.py --visualize
```
Opens interactive matplotlib window showing point cloud and hazards.

**Controls:**
- Left click + drag: Rotate view
- Right click + drag: Zoom
- Middle click + drag: Pan
- Close window to exit

### With Integrated GUI (Recommended - Phase 2.5)
```bash
python main.py --integrated
```
Runs pipeline and opens unified interface with embedded 3D visualization, parameter controls, and hazard summary in a single window.

**Features:**
- **Left Panel**: Interactive 3D visualization with navigation toolbar
  - Rotate: click + drag
  - Zoom: scroll wheel or toolbar
  - Pan: middle-click + drag or toolbar
  - Save: toolbar button

### Continuous Streaming Mode (Phase 3)
```bash
# Console-only streaming (performance testing)
python main.py --continuous --frames 100 --rate 4.0

# Custom frame count and rate
python main.py --continuous --frames 50 --rate 10.0

# Stress test at high frame rate
python main.py --continuous --frames 200 --rate 20.0

# Sequential mode (disable parallel execution)
python main.py --continuous --sequential
```

**Features:**
- Producer thread generates frames at specified rate from test data
- Consumer thread processes frames with parallel pipeline
- Live configuration reload every 5 seconds
- Queue-based buffering prevents backpressure
- Real-time frame rate monitoring
- Press Ctrl+C to stop gracefully

### Real-Time Streaming GUI (NEW - Phase 3.5)
```bash
# Real-time 3D visualization (default 4Hz, unlimited frames)
python main.py --continuous-gui

# Custom frame count and rate
python main.py --continuous-gui --frames 50 --rate 5.0

# Demo mode (20 frames at 3Hz)
python main.py --continuous-gui --frames 20 --rate 3.0

# High frame rate streaming
python main.py --continuous-gui --frames 100 --rate 10.0
```

**Features:**
- **Live 3D Visualization** - Point cloud updates every 100ms
- **Interactive Controls**:
  - Pause/Resume: Toggle streaming
  - Stop: Graceful shutdown
  - Frame Counter: Displays frames rendered
  - FPS Display: Shows actual rendering rate
  - Queue Size: Indicates processing backlog
- **Real-time Hazard Detection** - See craters and rocks as they're detected
- **Smooth Updates** - Non-blocking refresh without flickering
- **Thread-Safe** - Background processing with GUI on main thread
- **Right Panel**: 
  - Parameter sliders (RANSAC, DBSCAN)
  - Hazard summary display
  - Real-time config updates

**Parameters:**
- **RANSAC Distance Threshold** (1-100 cm): Ground plane inlier tolerance
- **DBSCAN Epsilon** (0.05-2.0 m): Clustering radius
- **DBSCAN Min Points** (1-20): Minimum cluster size

**Workflow:**
1. Adjust parameters with sliders (auto-saved to Parameters.json)
2. Close window
3. Re-run `python main.py --integrated` to see updated results

### With Parameter Control GUI (Legacy)
```bash
python main.py --gui
```
Standalone Tkinter window with parameter sliders only. Changes saved to `Parameters.json` in real-time.

### Both GUI and Visualization (Legacy)
```bash
python main.py --gui --visualize
```
⚠️ **Note**: On macOS, using both flags together is disabled due to GUI framework conflicts. Use `--integrated` instead for combined interface.

---

## Configuration

### Files
- **`Defaults.json`** - Factory default parameters (version controlled)
- **`Parameters.json`** - Runtime configuration (auto-generated, user-editable)

### Key Parameters
```json
{
  "ransac": {
    "distance_threshold": 0.01,  // meters
    "num_iterations": 1000,
    "ransac_n": 3,
    "inlier_ratio": 0.65
  },
  "dbscan": {
    "eps": 0.05,                 // meters
    "min_points": 10
  },
  "voxel_size": 0.04,            // meters (4cm)
  "depth_window_m": 1.0,         // meters
  "crater_threshold_m": 0.04,    // meters
  "slope_threshold_deg": 35.0    // degrees
}
```

### Configuration Management
On first run, `Parameters.json` is initialized from `Defaults.json`. Subsequent runs preserve user changes. To reset:
```bash
rm Parameters.json
python main.py
```

---

## Project Structure

```
pw-b0bcat/
├── main.py                      # Pipeline orchestrator (Phase 2)
├── Defaults.json                # Factory defaults
├── Parameters.json              # Runtime config (auto-generated)
├── golden_test_data.pcd         # Test point cloud (500 points)
├── test_phase2_integration.py   # Automated test suite
│
├── pipeline/                    # Core processing modules
│   ├── config_loader.py         # Configuration management
│   ├── ground_plane.py          # Stages 1 & 2
│   ├── hazard_detection.py      # Stages 3 & 4
│   ├── classification.py        # Stage 5
│   ├── rendering.py             # Stage 6
│   └── Documentation/
│       ├── PLAN.md              # Architecture overview
│       ├── IMPLEMENTATION_LOG.md # Progress tracking
│       └── ...
│
└── interface/                   # User interface modules
    ├── interface.py             # Parameter control GUI (Tkinter)
    └── visualization.py         # 3D visualization (matplotlib)
```

---

## Development Phases

### ✅ Phase 1: Sequential Pipeline
- Refactored notebook into production modules
- 6-stage sequential execution
- Configuration system with load/reload
- Error handling and reliability checks

### ✅ Phase 2: Interface Integration
- Command-line argument parsing (`--gui`, `--visualize`)
- 3D matplotlib visualization with interactive controls
- Tkinter parameter control GUI with atomic writes
- Automated test suite

### ✅ Phase 3: Threading & Optimization
- Producer/consumer threading for live frame streaming
- Parallel execution of Stages 3 & 4
- Live configuration reload
- Performance tuning for 4Hz target

### ✅ Phase 4: Raspberry Pi Deployment
- Headless Open3D configuration
- Hardware integration
- Production deployment
- Performance validation on Pi 5

### ✅ Phase 5: Refactoring & Cleanup (Current)
- Clean Architecture implementation
- Separation of concerns (`manager.py`, `runners.py`)
- Simplified `main.py` entry point
- Production-ready code structure

---

## Testing

### Automated Tests
```bash
python test_phase2_integration.py
```
Runs 3 tests:
1. Basic pipeline execution
2. Visualization module (saves PNG)
3. GUI module import and config loading

### Manual Testing
```bash
# Test individual components
python main.py                      # Pipeline only
python main.py --visualize          # + 3D window
python main.py --gui                # + Parameter GUI
python main.py --gui --visualize    # Full system

# Test configuration reset
rm Parameters.json && python main.py
```

---

## Performance

**Current (Phase 2 on MacBook):**
- Pipeline execution: 0.5-1.0s (500 points)
- Visualization creation: 0.2s
- Total with visualization: 1-2s

**Target (Phase 3 on Raspberry Pi 5):**
- Processing rate: 4Hz (250ms per frame)
- Requires optimization and threading

---

## Dependencies

### Core Libraries
- **numpy** (1.24.2) - Array operations for height/depth maps
- **scipy** - Grey dilation for baseline map generation
- **open3d** - Point cloud manipulation, RANSAC, DBSCAN
- **matplotlib** (3.10.7) - 3D visualization
- **tkinter** - Parameter control GUI (included with Python)

### Full List
See `requirements.txt` for complete dependency list including Raspberry Pi system libraries.

---

## Known Limitations

1. **Single Frame Processing**: Currently processes one static frame
   - Phase 3 will add live streaming capability

1. **Manual Re-run Required**: Parameter changes require manual pipeline restart
   - Future: Live reload with `config_loader.reload_config()`

2. **GUI and Visualization Cannot Run Together**: On macOS, GUI framework conflicts prevent using both flags
   - Use `--visualize` OR `--gui`, not both
   - Recommended: Run separately in sequence
   - Using both flags will show warning and run visualization only

3. **GUI Blocks Main Thread**: On macOS, Tkinter requires main thread
   - Pipeline runs first, then GUI launches
   - Phase 3 may add alternative approaches for live streaming

4. **Headless Visualization**: Requires display server (X11/Quartz)
   - Raspberry Pi deployment will need alternative rendering

4. **RANSAC Randomness**: Ground plane segmentation varies slightly between runs
   - Acceptable for real-time processing
   - Reliability threshold ensures consistent quality

---

## Documentation

- **`pipeline/Documentation/PLAN.md`** - System architecture and design
- **`pipeline/Documentation/IMPLEMENTATION_LOG.md`** - Development progress log
- **`pipeline/Documentation/FILE_REFACTORING_PLAN.md`** - Phase 1 refactoring details
- **`.github/copilot-instructions.md`** - Project context for AI assistants

---

## Contributing

This is a private development project for spatial intelligence hazard detection. For questions or issues, contact the project maintainer.

---

## License

Proprietary - All rights reserved.

---

## Acknowledgments

- Open3D library for point cloud processing
- SciPy for morphological operations
- Matplotlib for 3D visualization