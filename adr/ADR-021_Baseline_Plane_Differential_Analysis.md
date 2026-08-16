# **ADR-021: Baseline-Plane Differential Analysis Pipeline**

**Status:** Accepted
**Date:** 2026-05-18
**Deciders:** Team
**Supersedes:** ADR-005, ADR-006; partially supersedes ADR-008 (stage structure only)
**Domain:** Algorithm / Pipeline Architecture

## Context

ADR-005, ADR-006, and ADR-008 jointly described a six-stage pipeline whose
positive-hazard arm relied on RANSAC ground segmentation and whose
negative-hazard arm relied on a 2D height map with `scipy.ndimage.grey_dilation`
to "fill in" craters and produce a depth map.

Two facts invalidated that architecture:

1. **The IWR6843 firmware does not return ground points.** It returns only
   anomalies above the noise floor. RANSAC requires a populated ground plane
   to fit; with no inliers it cannot converge, making ground-plane
   segmentation architecturally invalid for this sensor.
2. **The depth-map approach was point-density bound.** Sparse anomaly-only
   clouds produced grid artifacts, NaN-handling hacks, and per-stage budgets
   (38 ms in ADR-011) that dominated the 80 ms frame budget.

A simpler approach was needed that (a) does not assume the sensor sees the
ground in every frame, and (b) cleanly distinguishes rocks (above ground)
from craters (below ground) on sparse anomaly data.

## Decision

Replace the RANSAC + depth-map pipeline with a **calibrated scalar baseline
plane** plus **dual DBSCAN**:

1. During a one-time calibration phase the operator points the sensor at flat
   ground. The system collects `differential.calibration_frames` frames,
   clusters each with DBSCAN, filters clusters whose centroid lies in
   `Y ∈ [0, differential.calibration_y_max]`, and averages their Z to produce
   a single scalar `baseline_z`.
2. At runtime, `segment_by_plane(points, baseline_z)` splits the cloud into
   a positive subset (above baseline → potential rocks) and a negative
   subset (below baseline → potential craters).
3. The two subsets are passed to **independent DBSCAN calls** that run in
   parallel threads.
4. `classify_hazards_v2()` converts each cluster to an AABB, filtered by
   XY footprint size only (Z extent is not used; see ADR-004 status update).
5. If no `baseline_z` is available, `process_frame_dbscan_only()` runs a
   single DBSCAN over the whole cloud and marks the render dict with
   `calibration_required=True`. This fallback can show clusters but cannot
   distinguish rocks from craters.

The implementation lives in:

| File | Responsibility |
|------|----------------|
| `spatial-intelligence/pipeline/differential_analysis.py` | `capture_ground_z`, `build_baseline_z`, `segment_by_plane` |
| `spatial-intelligence/pipeline/manager.py` | `process_frame` orchestration; parallel DBSCAN |
| `spatial-intelligence/pipeline/classification.py` | `classify_hazards_v2` cluster → AABB |
| `spatial-intelligence/pipeline/runners.py` | GUI calibration trigger; consumer thread |

Calibration state lives in a dict shared between the GUI and the consumer
thread and is re-established at the start of each session.

## Alternatives Considered

- **Keep RANSAC.** Rejected — sensor does not emit ground points, so RANSAC
  cannot find inliers.
- **Per-frame baseline estimation.** Rejected — every frame would need a
  reliable ground sample, which the anomaly-only sensor cannot guarantee.
- **3D voxel occupancy + void detection.** Rejected on the same Pi-budget
  grounds as in ADR-005.

## Consequences

### Positive

- One scalar (`baseline_z`) replaces a 2D height map, depth map, and a NaN
  inference pass.
- Crater and rock arms are symmetric, share one clustering algorithm
  (DBSCAN), and parallelise trivially.
- Pipeline stage count drops from six to three; per-frame work fits inside
  the 80 ms budget on macOS dev hardware (Pi validation pending — see
  ADR-011 status note).
- A clean "uncalibrated fallback" mode exists for debugging and
  passthrough testing.

### Negative

- Requires an explicit operator-driven calibration step before crater
  detection works.
- A single scalar baseline cannot represent sloped terrain; slope
  compensation (ADR-014) is the mitigation but is not a substitute for a
  per-region baseline.
- `min_hazard_size` now filters on XY footprint only; very tall, narrow
  features below the XY threshold will be missed.

## References

- ADR-004 — DBSCAN clustering parameters
- ADR-005, ADR-006 — superseded predecessor approaches
- ADR-008 — superseded stage structure (concurrency model still applies)
- ADR-011 — 80 ms performance budget (per-stage allocation now stale)
- ADR-014 — Slope compensation for sparse data
- ADR-020 — Coordinate transform applied upstream of this pipeline
