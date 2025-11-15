# Interface - Operator Parameter Control

## Overview

The Interface (`interface.py`) is a **Tkinter-based desktop application** for real-time parameter control of the spatial intelligence pipeline. It provides interactive sliders for adjusting critical algorithm parameters and persists settings to `Parameters.json` for use by the pipeline stages.

## Architecture

### Technology Stack
- **Tkinter** - Native Python GUI framework (cross-platform)
- **ttk** - Themed Tkinter widgets for modern UI appearance
- **Python 3.11+** - Runtime environment
- **JSON** - Configuration persistence format

### System Position
The Interface operates **independently** from the main pipeline but shares configuration files:

```
Pipeline Flow: Stage 1 → Stage 2 → Stage 3 → Stage 4 → Stage 5 → Stage 6
                  ↓         ↓         ↓         ↓         ↓         ↓
              [Parameters.json reads from all stages]
                              ↑
                    [Interface writes to Parameters.json]
```

### Configuration Hierarchy
1. **Defaults.json** - Factory defaults (version-controlled, in pipeline directory)
2. **Parameters.json** - Runtime parameters (initialized from Defaults.json, updated by Interface)

**Configuration Flow:**
- On first run, Interface creates `Parameters.json` from `Defaults.json`
- Interface writes operator adjustments to `Parameters.json`
- Pipeline reads `Parameters.json` at start of each frame

## Functionality

### Core Features

#### 1. Parameter Control (3 Sliders)

**RANSAC Distance Threshold** (Ground Plane Segmentation - Stage 1)
- Range: 1.0 - 100.0 centimeters
- Default: 20.0 cm (2.0 meters in config)
- Purpose: Maximum distance for a point to be considered an inlier to the ground plane
- Maps to: `config['ransac']['distance_threshold']` (converted to meters)

**DBSCAN ε (Epsilon)** (Positive Hazard Detection - Stage 3)
- Range: 0.05 - 2.0 meters
- Default: 0.6 meters
- Purpose: Neighborhood radius for clustering non-ground points
- Maps to: `config['dbscan']['eps']`

**DBSCAN Min Points** (Positive Hazard Detection - Stage 3)
- Range: 1 - 20 points
- Default: 5 points
- Purpose: Minimum points required to form a cluster
- Maps to: `config['dbscan']['min_points']`

#### 2. Real-Time Feedback
- Live value displays update as sliders move
- Status indicator shows write state (green = ready, orange = updating)
- Debounced writes prevent disk thrashing during rapid slider adjustments

#### 3. Atomic Persistence
- **Atomic writes** ensure pipeline never reads partial configuration
- Write process:
  1. Write to temporary file (`.tmp_config_*`)
  2. fsync to ensure data is on disk
  3. Atomically replace target file with `os.replace()`
- **Debounced writes** (150ms delay) batch rapid slider changes

### UI Layout

**Single Column Layout:**
- RANSAC Distance Threshold slider with live value display
- DBSCAN ε slider with live value display  
- DBSCAN Min Points slider with live value display
- Status indicator at bottom showing write state

**Responsive Design:**
- Window is resizable with content stretching to fit
- Minimum size: 520×300 pixels
- Large fonts (size 20) for readability on Raspberry Pi displays

## Code Architecture

### Main Components

#### Configuration Management

**`atomic_write_json(path, data)`**
- Safely writes JSON to prevent readers from seeing partial files
- Uses temporary file + fsync + atomic replace pattern
- Handles cleanup on errors

**`write_config_debounced(root)`**
- Schedules a JSON write 150ms in the future
- Cancels previous pending writes if slider moves again
- Prevents disk thrashing during rapid slider drags

**`flush_config_to_disk()`**
- Immediate write of current model to Parameters.json
- Updates `updated_unix_s` timestamp
- Called on debounce timer expiration

#### UI Components

**`SliderUI` Class**
- Manages all UI elements and their behavior
- Initializes sliders with values from in-memory model
- Handles slider change events via `_on_change()` callback

**`_on_change(*_)` Method**
- Updates in-memory model with current slider values
- Updates numeric label displays
- Triggers debounced write to disk
- Provides visual feedback (status color changes)

#### Global State

**`model` Dictionary**
```python
{
    "interface": {
        "ransac_distance_threshold_cm": 20.0,  # float, centimeters
        "dbscan": {
            "epsilon_m": 0.6,                  # float, meters
            "min_points": 5                    # int
        },
        "updated_unix_s": <timestamp>
    }
}
```

## Deployment

### Local Development
```bash
cd /Users/msmith/pw-b0bcat/interface
python interface.py
```

### Raspberry Pi Deployment

**Display Options:**

1. **Touchscreen Display** (Recommended for operator stations)
   - Works with official Raspberry Pi 7" touchscreen
   - Compatible with USB capacitive displays
   - Touch events automatically work with Tkinter widgets
   - Sliders respond to finger swipes and taps

2. **Remote Desktop** (For development/testing)
   ```bash
   # On Pi: Install X11 forwarding support
   sudo apt-get install xauth
   
   # On laptop: SSH with X11 forwarding
   ssh -X pi@<ip-address>
   cd /path/to/interface
   python interface.py
   ```

3. **VNC Server** (For remote operation)
   ```bash
   # Enable VNC on Raspberry Pi
   sudo raspi-config
   # Interface > VNC > Enable
   
   # Access from laptop via VNC Viewer
   # Then run: python interface.py
   ```

**Production Considerations:**
- Run as systemd service for auto-start on boot
- Consider fullscreen mode for dedicated operator stations
- Touchscreen calibration may be needed for accuracy
- Ensure Parameters.json write permissions for the user

### Multi-Platform Support

**macOS:**
- Uses native Aqua Tk (looks like Mac app)
- Retina display support automatic
- Touch Bar support (not utilized)

**Linux:**
- Uses X11 Tk theme
- Works with any window manager
- Supports touchscreen input via evdev

**Windows:**
- Uses native Windows theme
- Touchscreen support on Windows tablets
- High-DPI scaling automatic on Windows 10+

## Integration with Pipeline

### Pipeline Read Pattern
```python
# In any pipeline stage (e.g., ground_plane.py)
import json

# Read Parameters.json
with open('Parameters.json', 'r') as f:
    config = json.load(f)

# Extract RANSAC parameters
distance_threshold = config['interface']['ransac_distance_threshold_cm'] / 100.0  # Convert cm to m
num_iterations = config['ransac']['num_iterations']  # From Defaults.json

# Extract DBSCAN parameters
eps = config['interface']['dbscan']['epsilon_m']
min_points = config['interface']['dbscan']['min_points']
```

### Workflow
1. Operator adjusts sliders in Interface
2. Interface debounces and writes to `Parameters.json`
3. Pipeline reads updated values at start of next frame (250ms at 4Hz)
4. Algorithm behavior changes according to new parameters
5. Operator observes results in visualization (Stage 6 output)

### Hot-Reload Behavior

**Per-Frame Reload Pattern:**
- Pipeline reads `Parameters.json` at the start of each frame processing cycle
- Current frame continues with existing parameters
- Next frame (250ms later at 4Hz) uses new parameters
- No pipeline restart required for parameter tuning

**Benefits:**
- Live tuning during operation
- Immediate feedback (within one frame period)
- No interruption to data flow
- Safe parameter exploration

## Future Enhancements

### Planned Features
1. **3D Visualization Panel** - Add matplotlib 3D viewer to show render_queue output from Stage 6
2. **Hazard Display** - Show detected hazards with bounding boxes in real-time
3. **Parameter Profiles** - Save/load parameter presets for different environments
4. **Telemetry Display** - Show pipeline performance metrics (frame rate, processing time)

### Integration with Stage 6

Stage 6 (Output Generation) will produce a `render_dict` that the Interface will consume:

```python
# In Interface (future):
import queue
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from mpl_toolkits.mplot3d import Axes3D

render_queue = queue.Queue()  # Shared with pipeline

def update_3d_view():
    """Poll render_queue and update 3D visualization"""
    if not render_queue.empty():
        render_dict = render_queue.get()
        
        # Clear and redraw
        ax.clear()
        
        # Plot ground points (green)
        ax.scatter(render_dict['ground_points'][:, 0],
                   render_dict['ground_points'][:, 1],
                   render_dict['ground_points'][:, 2],
                   c=render_dict['ground_colors'], s=1)
        
        # Plot noise points (grey)
        ax.scatter(render_dict['noise_points'][:, 0],
                   render_dict['noise_points'][:, 1],
                   render_dict['noise_points'][:, 2],
                   c=render_dict['noise_colors'], s=1)
        
        # Draw bounding boxes
        for bbox in render_dict['bounding_boxes']:
            draw_wireframe_box(ax, bbox['min_bound'], bbox['max_bound'], bbox['color'])
        
        canvas.draw()
    
    root.after(250, update_3d_view)  # 4Hz refresh
```

## Technical Notes

### Thread Safety
- Current implementation is single-threaded (runs in Tkinter main loop)
- Debounce mechanism prevents race conditions on config writes
- Atomic writes ensure readers never see partial data

### Performance
- Debounce delay (150ms) optimized for responsive feel without disk thrashing
- Atomic write overhead minimal (<1ms on SSD)
- UI updates are immediate (no lag on slider movement)

### Error Handling
- Atomic write failures fall back to cleanup of temp files
- Config read failures should fall back to Defaults.json (to be implemented)
- Missing Parameters.json is created automatically on first slider change

## Dependencies

**Standard Library Only:**
- `tkinter` - GUI framework (included with Python)
- `json` - Configuration serialization
- `os` - File operations
- `tempfile` - Temporary file creation
- `time` - Timestamp generation

**No External Dependencies Required** - The interface is completely self-contained and portable.
