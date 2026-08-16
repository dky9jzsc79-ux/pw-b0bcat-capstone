# **ADR-011: 80 ms Spatial Intelligence Pipeline Budget**

**Status: Total pipeline budget still in force; per-stage allocations stale (2026-05-18)**

The 80 ms / 12.5 Hz budget for the spatial intelligence pipeline (`process_frame()` entry to render-dict ready) is still the project target. The per-stage table below allocates time to stages that no longer exist (RANSAC, pre-filter, depth-map crater detection). The current pipeline has ~3 stages — see ADR-021 — and budget re-allocation against the new structure is pending.

Date: 2025-11-28  
Deciders: Mason  
Domain: Performance / Architecture

## **Context**

The end-to-end **motion-to-photon** budget for the full system (sensor frame on the wire → operator display update) is **250 ms / 4 Hz**. Of that, the spatial intelligence pipeline owns **80 ms / 12.5 Hz**; the remainder covers UART transport, queueing, rendering, and GUI refresh. This ADR governs only the 80 ms pipeline slice.

Development hardware (macOS) measured **1.55ms total**, but Raspberry Pi 5 is expected to be **50-60x slower** due to ARM64 architecture, lower clock speed, and less optimized Open3D builds. **Projected Pi performance: 78-93ms**.

The pipeline consists of 6 sequential stages: Ground Plane (RANSAC), Pre-filter, Positive Hazards (DBSCAN), Negative Hazards (depth map with grey_dilation), Classification, and Output Generation.

## **Decision**

Implement a **staged optimization framework** with per-stage budget allocation and a tiered optimization strategy to keep the spatial intelligence pipeline within its 80 ms slice of the 250 ms motion-to-photon budget on Raspberry Pi.

## **Technical Details**

### Budget Allocation (80ms Total)

| Stage | Budget (ms) | Rationale |
|-------|-------------|-----------|
| Ground Plane (RANSAC) | 15.0 | O(n×iterations), most CPU-intensive |
| Pre-filter | 2.0 | O(n), simple arithmetic |
| Positive Hazards (DBSCAN) | 12.0 | O(n log n), spatial indexing |
| Negative Hazards (Depth Map) | 38.0 | O(grid²), grey_dilation dominant |
| Classification | 8.0 | O(clusters), geometry calc |
| Overhead | 5.0 | Python/system overhead |

Stage 4 receives largest budget due to O(grid²) complexity of `grey_dilation`.

### Optimization Strategy (If Budget Exceeded)

**Priority 1: RANSAC Iterations** (1000 → 9)  
- Expected: 111x speedup in Stage 1  
- Risk: Must maintain ≥75% inlier ratio

**Priority 2: Input Downsampling** (8cm voxels)  
- Expected: 2x speedup in Stages 1 & 3  
- Tradeoff: Acceptable (spec minimum hazard is 10cm)

**Priority 3: Depth Map Voxels** (4cm → 6-8cm)  
- Expected: 2-4x speedup in Stage 4  
- Tradeoff: Still detects 20cm+ craters

**Priority 4: Alternative Algorithms**  
- Replace grey_dilation with local max pooling  
- Approximate nearest neighbor for DBSCAN

### Testing Infrastructure

Created test framework aligned with `unit_tests.md`:
- `generate_unit_test_data.py` - 15 test PCD files
- `run_performance_tests.py` - Performance measurement with 10-iteration statistics
- Per-stage timing with budget tracking

## **Alternatives Considered**

* **Parallel Stage Execution:** Rejected. ADR-008 already handles frame-level concurrency (LIFO queue). Per-frame parallelism adds complexity without providing the 3x speedup needed.
* **GPU Acceleration:** Deferred. Open3D does not support ARM GPU out-of-box. Can revisit if CPU optimizations insufficient.
* **Reduce Detection Range (30m → 20m):** Deferred. Requires requirements change. Should exhaust algorithm optimizations first.

## **Consequences**

* **Positive:** Quantifiable per-stage targets with empirical test framework. Staged approach allows incremental optimization with quality validation at each step.
* **Positive:** Multiple fallback tiers if primary optimizations insufficient.
* **Negative:** Cannot finalize optimization until Raspberry Pi hardware measurements available.
* **Negative:** Downsampling reduces spatial resolution (acceptable per spec but requires validation with all 15 unit tests).
