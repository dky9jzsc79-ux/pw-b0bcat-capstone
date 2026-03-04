# Role & Objective
You are an expert AI software engineer. Your objective is to implement a major refactor in the `spatial-intelligence` pipeline of this codebase. 

We are replacing the invalid RANSAC ground segmentation with a **Differential Analysis** module and adding **AABB Temporal Tracking**.

# Critical Context
1. **The Sensor Constraint:** The IWR6843 firmware does *not* return ground points; it only returns anomalies. Therefore, any logic relying on a ground plane (like `ground_plane.py` or depth-map crater detection) is architecturally invalid and must be removed.
2. **Prerequisite Completed:** V/SNR encoding into RGB channels is **ALREADY COMPLETED**. Do not attempt to implement it. You can access velocity via `colors[:, 0]` and SNR via `colors[:, 2]` on the point clouds.
3. **Configuration Reset Behavior:** `Parameters.json` has been deleted and will be reinitialized from `Defaults.json` on next startup.
4. **Alt B Requirement:** The SNR cold-region path (`cluster_cold_regions`) is **required** and must remain active as a first-class crater detection channel.

Please execute the following implementation steps in two phases. **Complete and verify Phase 1 before beginning Phase 2.**

---

# Phase 1: AABB Temporal Tracking

Phase 1 is intentionally self-contained. It layers tracking on top of the existing pipeline without touching ground-plane, RANSAC, or depth-map logic. All existing tests must still pass after Phase 1.

---

## Step 1: Add Tracking Configuration
**File:** `Defaults.json`
1. **Add** the `tracking` section only. Do **not** remove `ransac` or add `differential` yet — those belong to Phase 2.
```json
{
    "tracking": {
        "enabled": true,
        "iou_threshold": 0.3,
        "ema_alpha": 0.6,
        "max_coast_frames": 2,
        "comment": "IoU matching threshold for track association; alpha=1.0 disables smoothing"
    }
}
```

---

## Step 2: Implement `hazard_tracker.py`
**File:** `spatial-intelligence/pipeline/hazard_tracker.py` (Create New)
1. **Create `TrackedHazard` class** to hold state: `track_id`, `bbox`, `smooth_bbox`, `hazard_type`, `age`, `hits`, `misses`. Implement an `update()` method using Exponential Moving Average (EMA) on bbox bounds and a `coast()` method that increments `misses`.
2. **Create `HazardTracker` class**. Implement an `update(current_bboxes)` method that:
   - Matches incoming bbox dicts to existing tracks using 3D IoU (greedy assignment).
   - Creates new `TrackedHazard` instances for unmatched detections.
   - Calls `coast()` on unmatched existing tracks and prunes those exceeding `max_coast_frames`.
   - Returns the updated bbox list with `track_id` populated on each entry.

---

## Step 3: Wire Tracker into the Pipeline

**File:** `spatial-intelligence/pipeline/classification.py`
1. Ensure every bbox dict emitted by `classify_hazards()` includes a `track_id` key defaulting to `None`. This is a non-breaking additive change — no signature change required yet.

**File:** `spatial-intelligence/pipeline/rendering.py`
1. Pass `track_id` through unchanged on every bbox entry in the render dict. No filtering or modification.

**File:** `spatial-intelligence/pipeline/runners.py`
1. **Import** `HazardTracker` from `hazard_tracker.py`.
2. **Instantiate** `tracker = HazardTracker(config)` once per runner invocation (e.g. at the top of `run_continuous_mode_with_gui` and `run_continuous_mode`, before the producer/consumer loop). The tracker **must** persist across frames — do not instantiate it inside `process_frame()` or inside the consumer loop body.
3. After each call to `process_frame()` (and `process_frame_dbscan_only()`), extract `render_dict['bounding_boxes']`, pass through `tracker.update()`, and write the result back to `render_dict['bounding_boxes']` before pushing to the render queue.

---

## Step 4: Display `track_id` in UI

**File:** `interface/visualization.py`
1. Update `draw_bounding_box(...)` to append the track ID to the label when `track_id` is not `None` (e.g. label becomes `ROCK #12` instead of `ROCK`).

**File:** `interface/streaming_gui.py`
1. Update `_draw_bbox(...)` to display `track_id` labels the same way when present.

**File:** `interface/integrated_gui.py`
1. `integrated_gui` embeds its plot via `create_visualization_figure()` from `visualization.py`, so the change above propagates automatically. Verify this is the case and add an explicit label update here only if `track_id` is not already shown.

---

## Step 5: Phase 1 Test Coverage
**File:** `spatial-intelligence/testing/test_hazard_tracker.py` (Create New)

Generate tests covering:
- **IoU matching:** two overlapping bboxes across frames get the same `track_id`.
- **EMA smoothing:** `smooth_bbox` converges toward detection over multiple frames.
- **Coasting:** a track that misses one frame survives; after `max_coast_frames` it is pruned.
- **New track creation:** an unmatched detection gets a fresh `track_id`.
- **Type preservation:** `track_id` appears on all bbox types (`rock`, `crater`).

**Verification gate:** Run `pytest spatial-intelligence/testing/test_hazard_tracker.py -v` and all existing tests with `pytest spatial-intelligence/ -v`. All must pass before proceeding to Phase 2.

---

# Phase 2: Differential Analysis

Phase 2 replaces RANSAC + depth-map crater detection with the differential analysis module. It is a breaking change to the pipeline core.

---

## Step 6: Complete Configuration Updates
**File:** `Defaults.json`
1. **Remove** the `ransac` configuration section.
2. **Add** the `differential` section:
```json
{
    "differential": {
        "enabled": true,
        "baseline_path": "calibration/baseline_latest.npz",
        "z_threshold": 0.10,
        "snr_cold_threshold": -200,
        "calibration_frames": 10,
        "comment": "z_threshold in meters; snr_cold_threshold in 0.1dB units"
    }
}
```

**File:** `spatial-intelligence/pipeline/config_loader.py`
3. Remove hard assumptions and print statements that require `config['ransac']`.
4. Update loader docstrings/comments to reflect differential + tracking configuration instead of RANSAC.

---

## Step 7: Implement `differential_analysis.py`
**File:** `spatial-intelligence/pipeline/differential_analysis.py` (Create New)

1. **Create `CalibrationBaseline` class** to manage the static environment baseline. Include methods: `__init__(voxel_size, grid_bounds=None)`, `calibrate(pcd_frame, config)`, `calibrate_from_frames(pcd_frames, config)`, `save(path)`, and `load(path)`. Note: `load()` must be a `@classmethod` that constructs and returns a new `CalibrationBaseline` instance from a saved `.npz` file.
2. **Create `differential_segment_and_filter(pcd_frame, baseline, config, verbose=True)`**. This replaces Stages 1 & 2.
   - Voxelize the live frame and compute `ΔZ` and `ΔSNR` against the baseline.
   - Handle point clouds with no `.colors` set (synthetic/test data) gracefully — treat SNR as zero.
   - Return tuple: `(positive_PC, negative_candidate_PC, cold_cells, reliability_warning)`.
3. **Create `cluster_negative_hazards(negative_candidate_PC, config, verbose=True)`** (Alt A).
   - Run DBSCAN on the negative candidate PC.
   - Convert clusters to axis-aligned bounding boxes (AABBs).
   - Return a list of dicts with `type: 'crater'`, `track_id: None`, and `color: [1.0, 0.5, 0.0]`.
4. **Create `cluster_cold_regions(cold_cells, baseline, config, verbose=True)`** (Alt B). Catches craters that produce *no returns at all* (deep voids, absorbing surfaces).
   - `cold_cells` is a 2D boolean grid mask where the baseline had strong SNR returns but the live frame has none/weak (`ΔSNR < snr_cold_threshold`).
   - Run connected-component labeling (`scipy.ndimage.label()`) on the cold mask.
   - For each connected region, compute an AABB from the grid cell coordinates using the baseline's voxel size and origin to convert back to world coordinates.
   - Return a list of dicts with `type: 'crater'`, `track_id: None`, and `color: [1.0, 0.5, 0.0]` (same format as Alt A).

---

## Step 8: Wire Differential into the Pipeline

**File:** `spatial-intelligence/pipeline/manager.py`
1. **Remove** all imports and usage of `ground_plane.py`.
2. **Import** `CalibrationBaseline`, `differential_segment_and_filter`, `cluster_negative_hazards`, `cluster_cold_regions` from `differential_analysis.py`.
3. **Update `process_frame()` logic:**
   - If uncalibrated (no baseline loaded), fallback immediately to `process_frame_dbscan_only()`.
   - Call `differential_segment_and_filter()`. Note the **new** return signature:
     ```python
     # OLD (ground_plane.py — DEPRECATED):
     (ground_PC, positive_points_PC, negative_points_PC, plane_equation, reliability_warning)

     # NEW (differential_analysis.py):
     (positive_PC, negative_candidate_PC, cold_cells, reliability_warning)
     ```
     Update **all** call sites that destructured the old 5-tuple. `ground_PC` and `plane_equation` no longer exist.
   - The existing parallel Stage 3/4 threading pattern (ADR-008) should be preserved. Stage 3 runs DBSCAN on `positive_PC`. Stage 4 is replaced by running `cluster_negative_hazards()` (Alt A) and `cluster_cold_regions()` (Alt B) in parallel, then merging both crater bbox lists.
   - Pass the merged crater bbox list to `classify_hazards()`.
   - Do **not** instantiate or call the tracker here — that happens in `runners.py` (already wired in Phase 1).

**File:** `spatial-intelligence/pipeline/classification.py`
1. Refactor `classify_hazards()` to remove dependencies on `depth_map_array`, `plane_equation`, and `grid_metadata`.
2. Accept merged crater bboxes as a direct input parameter (Alt A + Alt B already computed).
3. Remove slope-hazard calculation (depends on `plane_equation`). Remove from `hazard_summary` output or replace with a stub `slope_hazard: False`.
4. All outgoing bbox dicts must include `track_id: None` (already done in Phase 1 Step 3).

---

## Step 9: Deprecations and CLI Calibration

**File:** `spatial-intelligence/pipeline/hazard_detection.py`
1. Mark `detect_negative_hazards()` as deprecated with a docstring notice. Remove it from the active pipeline flow.

**File:** `spatial-intelligence/pipeline/ground_plane.py`
1. Add a deprecation notice at the top of the file. Do not delete it from git history, but ensure no other files import it.

**File:** `main.py`
1. Remove the `from pipeline.ground_plane import GroundPlaneReliabilityError` import and its `except GroundPlaneReliabilityError` handler.
2. Add a `--calibrate` CLI flag with a separate `--calibration-frames N` argument (defaulting to `config['differential']['calibration_frames']`). Do **not** reuse the existing `--frames` flag.
3. When `--calibrate` is passed:
   - Initialize the sensor/data-link connection as normal.
   - Capture N frames from the sensor.
   - Create a `CalibrationBaseline` instance, call `calibrate_from_frames()` with the captured frames.
   - Save the baseline to `calibration/<timestamp>.npz` (create `calibration/` if it doesn't exist).
   - Print the saved path and instruct the user to update `differential.baseline_path` in `Defaults.json`, then exit.

---

## Step 10: Phase 2 Test Coverage
Generate the following new test files under `spatial-intelligence/testing/`:

**`test_differential_analysis.py`**
- Mock a `CalibrationBaseline` and verify `differential_segment_and_filter()` correctly separates positive/negative/cold points given synthetic `ΔZ` and `ΔSNR` inputs.
- Verify graceful handling when point cloud has no `.colors` (no SNR available).

**`test_negative_z_clustering.py`** (Alt A)
- Verify DBSCAN clusters negative-Z candidates into crater AABBs with correct `type`, `color`, and `track_id: None`.

**`test_cold_regions.py`** (Alt B)
- Verify `cluster_cold_regions()` connected-component behavior on a synthetic boolean cold-cell grid.
- Verify world-coordinate AABB reconstruction from grid cell coordinates using baseline voxel size and origin.

**`test_differential_integration.py`**
- End-to-end test: feed a synthetic frame through the full differential pipeline and assert the render dict contains crater bboxes from both Alt A and Alt B when applicable.

**Verification gate:** Run the full test suite `pytest spatial-intelligence/ -v`. All Phase 1 tracker tests and all Phase 2 differential tests must pass.