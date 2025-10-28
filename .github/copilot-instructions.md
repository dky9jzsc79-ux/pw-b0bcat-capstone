# Copilot Instructions for pw-b0bcat

## Project Overview
This is a **PointCloud processing pipeline** for spatial intelligence hazard detection. The system processes 3D point cloud frames to identify and classify terrain hazards (craters, rocks, slopes) for operator display.

**Target Platform**: Raspberry Pi 5 (8GB) running Python 3.11.2 with 4Hz refresh rate requirement.

## Pipeline Architecture
The system follows a **5-stage sequential pipeline** design documented in `pipeline/PLAN.md`. **Start with PointCloud data directly** (producer/consumer threading deferred):

1. **Ground Plane Segmentation** (`pipeline/ground_plane.py`) - RANSAC-based plane fitting with 75% inlier reliability threshold
2. **Negative Hazard Detection** (`pipeline/hazard_detection.py`) - Voxel-based depth map generation for craters/drop-offs
3. **Positive Hazard Detection** (`pipeline/hazard_detection.py`) - DBSCAN clustering for above-ground obstacles
4. **Hazard Classification** (`pipeline/classification.py`) - Geometric analysis and bounding box generation
5. **Rendering** (`pipeline/rendering.py`) - **Note: Will require headless Open3D on Raspberry Pi with alternative visualization**

**Data Flow Pattern**: Each stage produces specific outputs consumed by downstream stages:
- Stage 1 → ground PC, non-ground PC, plane_equation
- Stage 2 → depth_map_array (1D NumPy array)
- Stage 3 → cluster_list (list of Open3D PointClouds), noise_PC
- Stage 4 → bounding_box_list
- Stage 5 → Rendered display

## Critical Implementation Details

### Open3D Integration
- **Use built-in datasets for prototyping**: `open3d.data.DemoICPPointClouds()`, `PLYPointCloud()`, etc.
- **PointCloud objects** are the primary data structure throughout pipeline
- Use `segment_plane()` with inlier_distance_threshold and number_of_iterations from `Defaults.json`
- Use `voxel_down_sample()` with 4cm voxels for ground plane processing
- Use `cluster_dbscan()` with eps and min_points parameters
- Bounding boxes via `get_axis_aligned_bounding_box()`
- **Headless Open3D**: Custom installation required for Raspberry Pi deployment (visualization TBD)

### Configuration System
- `Defaults.json` stores RANSAC, DBSCAN, and threshold parameters
- Runtime params.json merged with interface inputs (not yet implemented)
- **Key thresholds**: 75% inlier ratio, 4cm voxel size, 1m depth window, 20cm hazard width, 35° slope

### Depth Map Generation (Stage 2 specific)
1. Voxel downsample → quantize (x,y) → average z values per cell
2. Use SciPy `greyscale_dilation()` with 1m window for baseline map
3. depth_map = baseline_map - height_map (reveals dips below local neighborhood)

### Performance Target
- **4Hz processing rate** (250ms per frame max)
- Optimize for Raspberry Pi 5 constraints (8GB RAM, ARM64 architecture)
- Consider early-stage downsampling to meet timing requirements

## Development Workflow

### Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Open3D installed separately (headless version for Pi deployment)
```

**Python Version**: 3.11.2 (verify with `python --version`)

### Current State
The codebase is in **prototyping phase** with active development in Jupyter:
- **Primary workspace**: `pipeline/prototype.ipynb` - develop and validate each stage here
- Module files (`ground_plane.py`, `hazard_detection.py`, etc.) are empty stubs for future extraction
- `main.py` not yet implemented (direct data input, no threading yet)

### Development Approach
1. **Prototype in Jupyter**: Use `pipeline/prototype.ipynb` with Open3D built-in datasets
2. **Test each stage independently**: Validate outputs match expected format before proceeding
3. **Extract to modules**: Move validated logic to respective `pipeline/*.py` files when stable
4. **Profile performance**: Ensure each stage meets timing budget for 4Hz overall rate

### Dependencies (requirements.txt)
Core libraries for spatial processing:
- **numpy==1.24.2**: Array operations for height/depth maps
- **scipy** (via dependencies): greyscale_dilation for baseline map
- **Open3D**: PointCloud manipulation, RANSAC, DBSCAN (separate installation)

Note: `requirements.txt` contains extensive Raspberry Pi system dependencies (GPIO, camera libs, etc.) - these are environment-specific.

## Key Conventions

### Reliability Checks
Always validate intermediate results before proceeding:
- Ground plane: `if inlier_ratio < 0.75: exit pipeline for frame`
- Cluster analysis: Check bounding box dimensions and shape descriptors
- Phase 2 will formalize this into decision tree (not yet implemented)

### Naming Patterns
- `*_PC` or `*_pc` suffix for PointCloud variables (e.g., `ground_PC`, `noise_PC`)
- `*_array` suffix for NumPy arrays (e.g., `depth_map_array`, `labels_array`)
- `*_list` suffix for Python lists (e.g., `cluster_list`, `bounding_box_list`)

### Testing with Built-in Datasets
Start prototyping with Open3D sample data:
```python
import open3d as o3d
# Example: Load a sample point cloud
pcd = o3d.io.read_point_cloud(o3d.data.PLYPointCloud().path)
# Or use demo datasets
dataset = o3d.data.DemoICPPointClouds()
```

## TODO/Future Work
- Producer/consumer threading (deferred from initial prototype)
- Formal decision tree for hazard classification (Phase 2)
- Headless Open3D visualization strategy for Raspberry Pi
- Hardware integration for live PointCloud streaming
- Interface for runtime parameter adjustment
