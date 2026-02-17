# **ADR-017: Temporal Stacking of PointCloud Frames**

Date: 2026-02-17  
Deciders: Mason  
Domain: Perception / Architecture

## **Context**
The spatial-intelligence pipeline currently processes one PointCloud frame at a time (ADR-003 LIFO ingestion, ADR-008 pipeline concurrency). Hazards are detected on sparse single frames, which limits apparent density and can under-represent small features. A request was made to optionally merge a short window of recent frames to increase point density and improve surface reconstruction. This introduces latency and density trade-offs and risks reintroducing lag that ADR-003/ADR-011 sought to minimize. We assume a static sensor/scene (no odometry-based registration available), so stacking must rely on temporal overlap without motion compensation.

## **Decision**
Introduce an optional temporal stacking stage that merges the most recent N frames (default N=3) after lightweight denoising, producing a denser PointCloud for downstream processing. The feature is disabled by default and can be toggled via configuration (`stack.enabled`). Stacking operates inside the consumer after popping the newest frame from the LIFO queue, preserving the "latest wins" policy while allowing a small sliding window to be accumulated. A point-budget guard and optional post-stack voxel downsampling cap processing cost to avoid violating latency targets.

## **Technical Details**
- **Placement:** Stacker lives in the consumer path of `runners.py` (both GUI and headless). It wraps the popped frame before `process_frame`. Passthrough mode can opt-in to stacking via config.
- **Implementation:** `FrameStacker` (sliding deque) with per-frame prefilter (voxel + statistical outlier removal), then concatenation of points/colors/normals. Optional post-stack voxel/downsample and `max_points` guard prevent runaway density.
- **Config knobs (Defaults.json):**
  - `stack.enabled` (default false)
  - `stack.window_size` (default 3)
  - `stack.prefilter_voxel_size` (default 0.05m)
  - `stack.statistical_nb_neighbors` / `stack.statistical_std_ratio`
  - `stack.downsample_after_stack`, `stack.output_voxel_size`
  - `stack.max_points` (default 200k) as a hard cap
  - `stack.apply_in_passthrough` (default false) to allow stacking when pipeline processing is bypassed
- **Assumptions:** Static scene / sensor; no frame-to-frame registration. If the platform moves, ghosting and blurred hazards are expected.
- **Latency interaction:** Stacking may increase per-frame processing time and partially erode ADR-011's 80ms target; the guard rails (voxel/downsample, `max_points`) are intended to bound this. For strict low-latency operation, leave stacking disabled.
- **Density-sensitive stages:** Higher density can change DBSCAN behavior (`eps`, `min_points`) and depth-map voxel heuristics; tuning may be required when enabling stacking.

## **Alternatives Considered**
- **Do nothing (single-frame only):** Retains minimal latency but leaves sparse sampling issues unresolved.
- **Full registration with odometry/ICP:** Rejected for now; requires pose input and adds substantial compute/complexity. Can be revisited if motion data becomes available.
- **FIFO buffer with longer history:** Conflicts with ADR-003's latency-first policy; rejected to avoid reintroducing lag.

## **Consequences**
- **Positive:** Optional denser input improves apparent resolution for static scenes; configurable, hot-reloadable without restart.
- **Positive:** Guardrails (`max_points`, voxel) help maintain processing bounds when stacking is enabled.
- **Negative:** Added latency and potential ghosting if the scene/sensor moves; may require DBSCAN/threshold retuning.
- **Negative:** Slightly higher memory footprint for buffered frames.

## **Testing / Validation**
- New unit tests: `test_frame_stacker.py` for growth in point count, outlier suppression, and `max_points` enforcement.
- Manual: enable `stack.enabled=true`, run continuous mode, observe hazard stability and processing time; compare with stacking off to confirm no regression.
- If latency budget is tight, reduce `window_size`, increase `prefilter_voxel_size`, or rely on `max_points` guard.
