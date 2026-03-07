# Copilot Instructions for pw-b0bcat

## What This Project Is

A real-time **3D hazard detection pipeline** for an autonomous surface vehicle. An IWR6843LEVM mmWave radar sensor produces point clouds; the pipeline detects rocks (positive obstacles) and craters (negative obstacles) and renders bounding boxes for an operator display.

The system runs on a Raspberry Pi 5 (deployment) and macOS (development). The radar connects via UART/USB. The pipeline must stay within an **80 ms per-frame budget**.

## Repository Layout

```
main.py                          # CLI entry point — parses args, dispatches to runners
Defaults.json                    # Configuration template (defaults)
Parameters.json                  # Runtime config (hot-reloaded, GUI-editable)
data-link/                       # UART parser, CSV replay, radar interface
  parser_mmw_demo.py             #   TLV packet parser (IWR6843 binary protocol)
  read_tlv_terminal.py           #   UartFrameProducer class + serial config
  csv_frame_producer.py          #   CsvFrameProducer — replay recorded CSV logs
spatial-intelligence/            # Core processing pipeline
  pipeline/
    manager.py                   #   process_frame() — main pipeline orchestrator
    runners.py                   #   run_continuous_mode_with_gui() — threading + GUI loop
    differential_analysis.py     #   Baseline plane calibration & point splitting
    classification.py            #   classify_hazards_v2() — DBSCAN cluster → bbox
    coordinate_transform.py      #   Axis remapping (radar firmware → world frame)
    rendering.py                 #   generate_render_dict() — output for GUI
    config_loader.py             #   load_config() / reload_config() from JSON
    data_producer.py             #   FrameProducer (simulated .pcd streaming)
    frame_stacker.py             #   FrameStacker — optional temporal batching
    hazard_detection.py          #   DEPRECATED — legacy RANSAC/depth-map approach
    ground_plane.py              #   DEPRECATED — legacy RANSAC ground segmentation
    hazard_tracker.py            #   IoU-based bounding box tracker w/ EMA smoothing
  testing/                       #   pytest suite (run from spatial-intelligence/)
    test_data_gen.py             #     Synthetic PointCloud generator
    test_baseline_plane.py       #     Differential analysis tests
    test_classification_v2.py    #     Hazard classification tests
    test_spatial_subsystem.py    #     Full pipeline integration tests
    ...
interface/
  streaming_gui.py               # StreamingIntegratedGUI — Tkinter + embedded Matplotlib
  integrated_gui.py              # IntegratedGUI — single-frame mode GUI
  visualization.py               # Matplotlib 3D scatter rendering helpers
DSP_cfg/                         # Radar sensor configuration files (.cfg)
adr/                             # Architecture Decision Records (some are outdated)
```

## Pipeline Architecture (Current)

`process_frame()` in `manager.py` runs these stages:

1. **Coordinate transform** — `remap_axes()` permutes radar firmware axes to world frame (X=lateral, Y=forward, Z=up)
2. **Baseline plane split** — `segment_by_plane(pcd, baseline_z)` divides points into positive (above baseline → rocks) and negative (below baseline → craters)
3. **Parallel DBSCAN** — Two threads cluster the positive and negative subsets independently using Open3D `cluster_dbscan`
4. **Classification** — `classify_hazards_v2()` filters clusters by XY footprint size, generates AABB bounding boxes
5. **Rendering** — `generate_render_dict()` packages results for GUI display

The **baseline plane** (a scalar Z value) is established during a calibration phase at startup: the system collects N frames, identifies ground clusters, and averages their Z to produce `baseline_z`.

**Important:** The legacy RANSAC + occupancy-grid + grey-dilation approach described in ADR-005/006/008 is **no longer used**. `ground_plane.py` and `hazard_detection.py` are deprecated. The active approach is the baseline-plane split in `differential_analysis.py`.

## Threading Model

- **Producer thread** — pushes frames to a `LifoQueue` (newest-first, per ADR-003)
- **Consumer thread** — pops frames, runs `process_frame()`, pushes `render_dict` to `render_queue`
- **Main thread** — runs Tkinter GUI event loop, polls `render_queue` for display updates
- Config is hot-reloaded from `Parameters.json` every 5 seconds

## Data Sources (interchangeable)

| Mode | Flag | Producer class |
|------|------|---------------|
| Simulated .pcd | (default) | `FrameProducer` |
| Live UART radar | `--live` | `UartFrameProducer` |
| CSV replay | `--replay <file>` | `CsvFrameProducer` |

All producers implement `run_threaded(data_queue, max_frames, stop_event, pause_event)`.

## Configuration

- **`Defaults.json`** — Template with default values. Do not modify at runtime.
- **`Parameters.json`** — Active config. Modified by GUI sliders and reloaded periodically. Key sections:
  - `sensor` — height, tilt, orientation, range
  - `differential` — calibration frame count and Y range
  - `dbscan` — `eps` (neighbor radius) and `min_points`
  - `thresholds` — `voxel_size`, `min_hazard_size`, `depth_threshold`, `closing_kernel`
  - `stack` — temporal stacking toggle and window size
  - `tracking` — bounding box tracker (IoU threshold, EMA alpha, coast frames)
  - `visualization` — axis limits, colors, point sizes

## Running Tests

```bash
cd spatial-intelligence
python -m pytest
```

Tests use synthetic point clouds from `test_data_gen.py` with deterministic seeds. Test config is self-contained (not loaded from `Parameters.json`).

## Key Dependencies

- **Open3D** — DBSCAN clustering, PointCloud data structures
- **NumPy / SciPy** — Numeric operations
- **Matplotlib** — 3D scatter plot rendering (embedded in Tkinter via `backend_tkagg`)
- **pyserial** — UART communication with radar sensor

## Common CLI Examples

```bash
# Replay a captured CSV log with live GUI
python main.py --continuous-gui --infinite --replay data-link/radar_log_20260204_121407.csv

# Live radar with GUI
python main.py --continuous-gui --infinite --live --config DSP_cfg/high_res_less_noise.cfg

# Single-frame test with visualization
python main.py --visualize

# Test landscape visualizer
python main.py --test-viz --scene mixed

# DBSCAN-only mode (skip baseline calibration)
python main.py --continuous-gui --infinite --replay <file> --dbscan-only
```

## ADR Status

The `adr/` directory contains Architecture Decision Records. **Several are outdated** as of the current sprint — see `adr/ADR_Audit_2026-03-06.md` for a detailed cross-reference of which ADRs still match the codebase and which have diverged. ADRs that still accurately reflect the code:

- ADR-000 (Adopting ADRs), ADR-001 (UART), ADR-002 (Open3D), ADR-003 (LIFO Queue)
- ADR-009 (GUI Architecture), ADR-010 (Clean Architecture), ADR-013 (Test Visualizer)
- ADR-014 (Slope Compensation), ADR-016 (Data-Link Merge), ADR-018 (Frame Stacking)

ADRs that are **outdated or superseded**: ADR-005, ADR-006, ADR-007, ADR-008, ADR-011, ADR-012, ADR-017.

## Things to Watch Out For

- **`ground_plane.py` and `hazard_detection.py` are deprecated.** Do not import from them. Use `differential_analysis.py` instead.
- **Coordinate transform is incomplete.** ADR-020 specifies a tilt/inversion matrix for inverted LTV mounting, but the code only does axis permutation. `Defaults.json` stores `tilt_deg` and `orientation` but they are not applied.
- **ADR-017 vs ADR-019 conflict.** ADR-017 says remove TLV7 parsing; ADR-019 restores it for RGB metadata encoding. The codebase follows ADR-019 (TLV7 is parsed).
- **GUI must run on the main thread** (macOS requirement). All Tkinter/Matplotlib runs on main; processing runs in background threads.