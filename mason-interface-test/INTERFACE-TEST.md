# Executive Summary

This document describes the **Interface**, a web-based control panel for the spatial intelligence pipeline. It is built with **Dash**, a Python framework for creating analytical web applications. While **Plotly** is included as a core dependency of Dash, this interface currently uses Dash's native HTML and Core Components for its UI, focusing on parameter control rather than data visualization.

# Interface - Operator Parameter Control

## Overview

The Interface (`interface.py`) is a web-based operator interface for real-time parameter control of the spatial intelligence pipeline. It provides interactive sliders for adjusting critical algorithm parameters and persists settings to `params.json` for use by the pipeline stages.

## Architecture

### Technology Stack
- **Dash 3.2.0** - Web application framework (built on Flask)
- **Plotly** - Interactive visualization library (dependency of Dash)
- **Python 3.12** - Runtime environment

### System Position
The Interface operates **independently** from the main pipeline but shares configuration files:
```
Pipeline Flow: Stage 1 → Stage 2 → Stage 3 → Stage 4 → Stage 5
                  ↓         ↓         ↓         ↓         ↓
              [params.json reads from all stages]
                              ↑
                    [Interface writes to params.json]
```

### Configuration Hierarchy
1. **Defaults.json** - Factory defaults (version-controlled)
2. **params.json** - Runtime parameters (git-ignored, created by Interface)
3. Interface loads `params.json` if exists, otherwise falls back to `Defaults.json`

## Functionality

### Core Features

#### 1. Parameter Control (3 Sliders)

**DBSCAN eps** (Positive Hazard Detection)
- Range: 0.01 - 2.0 meters
- Step: 0.01
- Purpose: Controls neighborhood radius for clustering non-ground points
- Default: 0.05 (from Defaults.json)

**DBSCAN min_points** (Positive Hazard Detection)
- Range: 2 - 50 points
- Step: 1
- Purpose: Minimum points required to form a cluster
- Default: 10 (from Defaults.json)

**RANSAC distance_threshold** (Ground Plane Segmentation)
- Range: 0.001 - 0.1 meters
- Step: 0.001
- Purpose: Maximum distance for point to be considered inlier to ground plane
- Default: 0.01 (from Defaults.json)

#### 2. Real-Time Feedback
- Live value displays update as sliders move
- Configuration preview shows complete JSON structure
- Visual confirmation of parameter changes before saving

#### 3. Persistence Operations

**Save Parameters Button**
- Writes current slider values to `params.json`
- Preserves all other configuration values from source config
- Displays confirmation message with click count

**Reset to Defaults Button**
- Reloads slider values from `Defaults.json`
- Does NOT modify `params.json` (non-destructive)
- Allows operator to revert experimental changes

### UI Layout

**Left Panel (45% width):**
- Parameter sliders with labels
- Current value displays
- Save and Reset buttons
- Status messages

**Right Panel (45% width):**
- Live JSON configuration preview
- Monospace font for readability
- Shows complete config structure

## Code Architecture

### Main Components

#### Configuration Management
```python
load_config()    # Loads params.json → Defaults.json (fallback)
save_params()    # Writes updated config to params.json
```

#### Dash Callbacks (Reactive Functions)

**1. update_value_displays()**
- Inputs: All 3 slider values
- Outputs: 3 value display divs
- Purpose: Shows current slider values in real-time

**2. update_config_display()**
- Inputs: All 3 slider values
- Output: JSON preview pane
- Purpose: Shows complete configuration with updated values
- Note: Does NOT save to disk (preview only)

**3. save_parameters()**
- Input: Save button clicks
- State: All 3 slider values (read but don't trigger)
- Output: Save status message
- Purpose: Persists parameters to `params.json`

**4. reset_to_defaults()**
- Input: Reset button clicks
- Outputs: All 3 slider values
- Purpose: Reloads slider positions from `Defaults.json`

### Callback Pattern: Input vs State
- **Input**: Triggers callback when value changes
- **State**: Read value but don't trigger (used for "submit" patterns)

Example: Save button uses `State` for sliders so they don't auto-save on every change.

## Deployment

### Local Development
```bash
source venv-mac/bin/activate
python interface.py
# Access at http://127.0.0.1:8050/
```

### Production Considerations

**Raspberry Pi Deployment:**
- Run as background service (systemd)
- Access via browser on same network (http://<pi-ip>:8050)
- No GPU/display required (web-based)
- Consider authentication for production use

**Touchscreen Support:**
The Interface is fully compatible with capacitive touchscreens on Raspberry Pi:
- ✓ Works with official Raspberry Pi 7" touchscreen
- ✓ Compatible with USB capacitive displays
- ✓ Touch events automatically converted to mouse events by browser
- ✓ Sliders respond to finger swipes, taps, and drags
- ✓ Buttons respond to touch input
- ✓ No special code or configuration required

```bash
# Launch in kiosk mode on Pi touchscreen
chromium-browser --kiosk http://localhost:8050
```

**Touch Optimization Tips:**
- Slider handles are sized for finger input by default
- For larger fingers, increase handle size in CSS if needed
- Consider disabling browser zoom gestures for dedicated operator stations

**Network Access:**
```python
# Change host for network access
app.run(debug=False, host='0.0.0.0', port=8050)
```

**Multi-User Note:**
- Current implementation: Single `params.json` (last-write-wins)
- Future: Could add user sessions or parameter profiles

## Integration with Pipeline

### Pipeline Read Pattern
```python
# In any pipeline stage (e.g., ground_plane.py)
with open('params.json', 'r') as f:
    config = json.load(f)

eps = config['dbscan']['eps']
min_points = config['dbscan']['min_points']
# Use in algorithms...
```

### Workflow
1. Operator adjusts sliders in Interface
2. Operator clicks "Save Parameters"
3. Interface writes `params.json`
4. Next pipeline run reads updated values
5. Algorithm behavior changes according to new parameters

### Hot-Reload Behavior

**Current Implementation: Per-Frame Reload**

The pipeline reads `params.json` at the start of each frame (every 250ms at 4Hz). This means:

- **Current frame**: Continues with existing parameters
- **Next frame**: Uses new parameters from updated `params.json`
- **Latency**: 250ms (one frame cycle)
- **No system restart**: Pipeline continues running, just re-reads JSON file

```python
# Typical main pipeline loop
while True:  # 4Hz operation
    # Read config fresh every frame
    with open('params.json', 'r') as f:
        config = json.load(f)
    
    frame = get_pointcloud_frame()
    ground_PC, non_ground_PC, plane_eq = ground_plane_segmentation(frame, config)
    depth_map = negative_hazard_detection(ground_PC, config)
    clusters, noise = positive_hazard_detection(non_ground_PC, config)
    # ... remaining stages
    
    time.sleep(0.25)  # 4Hz target
```

**What "Restart" Does NOT Mean:**
- ✗ Does not reload `Defaults.json`
- ✗ Does not reset system initialization or hardware calibration
- ✗ Does not clear memory/caches or reinitialize algorithms
- ✓ Only re-reads the `params.json` file for next frame

**Operator Experience:**
1. Adjust sliders → Click "Save Parameters"
2. Interface writes `params.json` (instant)
3. Pipeline picks up changes on next frame (250ms later)
4. Visual feedback appears in render within 1-2 frames (250-500ms)

**Future Enhancement: Instant Hot-Reload**

For zero-latency parameter updates, implement file system watching:

```python
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class ConfigWatcher(FileSystemEventHandler):
    def on_modified(self, event):
        if event.src_path.endswith('params.json'):
            global config
            with open('params.json', 'r') as f:
                config = json.load(f)
            print("✓ Config reloaded instantly")

# Load once at startup
config = load_config()

# Background thread watches for changes
observer = Observer()
observer.schedule(ConfigWatcher(), path='.', recursive=False)
observer.start()

# Pipeline uses global 'config' (always current, even mid-frame)
```

This would apply parameter changes **instantly** when operator clicks Save, even mid-frame processing.

## Key Design Decisions

### Why Dash/Plotly?
- **Browser-based**: Works on Raspberry Pi without GUI libraries
- **Reactive callbacks**: Natural fit for parameter adjustment UX
- **Plotly integration**: Future expansion to add 3D visualization (Stage 5 rendering)
- **Already installed**: Part of existing requirements.txt

### Why params.json?
- **Separation of concerns**: Defaults are factory settings, params are operator overrides
- **Git-friendly**: `params.json` in .gitignore prevents config drift in version control
- **Human-readable**: JSON format allows manual editing if needed

### Why not database?
- **Simplicity**: Flat file sufficient for single-operator use case
- **Performance**: No overhead for 4Hz pipeline reads
- **Portability**: Works on Raspberry Pi without external dependencies

## Future Enhancements

### Potential Additions
1. **Live Pipeline Integration**: Real-time visualization of current frame processing
2. **Parameter Profiles**: Save/load named configuration sets
3. **Validation**: Range checking with warnings for extreme values
4. **History**: Log parameter changes with timestamps
5. **Authentication**: Password protection for production deployment
6. **Stage 5 Integration**: Add 3D PointCloud rendering alongside parameter controls

### Stage 5 Rendering Integration
The Interface could be extended to display:
- Ground PointCloud (green)
- Non-ground/noise points (gray)
- Bounding boxes around detected hazards (red)
- Real-time updates from pipeline render queue

This would combine parameter control + live visualization in a single operator interface.

## Dependencies

From `requirements.txt`:
```
dash==3.2.0          # Web framework
plotly==6.3.1        # Visualization (used by Dash)
Flask==3.1.2         # Web server (dependency of Dash)
numpy==2.3.4         # Array operations (for future extensions)
```

## File References

- **Source**: `interface.py`
- **Documentation**: `INTERFACE.md`
- **Config Input**: `Defaults.json` (version-controlled)
- **Config Output**: `params.json` (git-ignored)
- **Related**: `pipeline/PLAN.md` (pipeline architecture documentation)
