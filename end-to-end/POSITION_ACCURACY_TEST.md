# Position Accuracy vs Range — Test Explanation

## Overview

The **Average Ranging Error vs Distance** chart (`plots/position_accuracy_vs_range.png`) visualizes how the pipeline's ability to accurately localize a hazard degrades as the object moves farther from the radar sensor. It is the key deliverable of the Tier 2 end-to-end accuracy evaluation.

---

## Test Methodology

### Physical Setup

A single target object was placed at a known distance from an IWR6843LEVM mmWave radar sensor. Nine separate data captures were performed across 7 distances (2 m, 3 m, 5 m, 10 m, 15 m, 25 m, 30 m) using three different sensor configurations. Each capture was recorded as a CSV log of raw radar frames.

### Ground Truth

For each capture, a **manifest JSON** records:

| Field | Purpose |
|---|---|
| `csv_file` | Path to the recorded radar log |
| `sensor_cfg` | DSP configuration file used on the IWR6843 |
| `baseline_z` | Pre-calibrated ground plane height (or `null` if uncalibrated) |
| `objects[].type` | Obstacle class (`rock`) |
| `objects[].material` | Physical description of the test target |
| `objects[].approx_distance_m` | Tape-measured distance from sensor to object |
| `objects[].physical_dimensions_m` | Measured `[W, D, H]` in metres |
| `pipeline_parameters` | DBSCAN eps, min_points, voxel_size, etc. |

### Test Targets

| Distance Range | Target | Dimensions (m) | Largest Face Area |
|---|---|---|---|
| 2–3 m | Plastic trashcan | 0.41 × 0.41 × 0.97 | 0.40 m² |
| 2–3 m | Concrete cinderblock | 0.20 × 0.20 × 0.38 | 0.08 m² |
| 5–15 m | Plastic trashcan | 0.41 × 0.41 × 0.97 | 0.40 m² |
| 25–30 m | Whiteboard on wheels | 1.52 × 0.10 × 1.22 | 1.85 m² |

The test intentionally uses a much larger target (whiteboard: 1.85 m²) at long range compared to short range (cinderblock: 0.08 m²) to maximise the chance of detection at extreme distances.

### Sensor Configurations

Three IWR6843 DSP configurations were used, each optimized for a different operating regime:

| Config | Label in Chart | Range Res. | Max Range | Frame Period | FoV (Az × El) |
|---|---|---|---|---|---|
| `high_res_med_noise.cfg` | High Resolution | 3.9 cm | ~12 m | 200 ms | 120° × 90° |
| `high_res_med_noise_high_range.cfg` | Medium Noise | 3.9 cm | ~30 m | 200 ms | 120° × 90° |
| `New30m.cfg` | High Range | 9.8 cm | ~35 m | 100 ms | 10° × 10° |

The High Range config (`New30m.cfg`) trades angular FoV and range resolution for maximum detection distance by narrowing the beam to ±5° azimuth/elevation and reducing ADC samples.

### Pipeline Execution

Each CSV log is replayed through the full detection pipeline (`process_frame()`) with:

1. **Coordinate transform** — axis remapping to world frame
2. **Baseline plane split** — if `baseline_z` is provided, points are classified as positive/negative; otherwise DBSCAN runs on the full cloud
3. **DBSCAN clustering** — with per-manifest eps and min_points
4. **Classification** — cluster filtering and AABB bounding box generation
5. **Hazard tracking** — IoU-based tracker with EMA smoothing across all frames

### Metric: Ranging Error

For each trial, matched detections are compared against ground truth using the **Y-axis (forward) distance error**:

$$\text{Ranging Error} = |y_{\text{detected}} - y_{\text{ground truth}}|$$

where $y_{\text{detected}}$ is the Y-coordinate of the detection center (either from a tracked bounding box or aggregated raw detections), and $y_{\text{ground truth}}$ is the tape-measured distance.

The matching algorithm in `accuracy_metrics.py`:
1. Computes 3D Euclidean distance from each detection center to each ground-truth position (assumed on-axis: `[0, dist, 0]`)
2. Filters candidates by type match and a 10 m tolerance
3. Greedily assigns 1:1 matches, shortest distance first

When multiple frames produce detections near the ground-truth distance, the raw detections are aggregated by taking the **median center** of all qualifying bounding box centers.

---

## Results

| Distance | Config | Ranging Error | Frame Detection Rate | Detection Source |
|---|---|---|---|---|
| **2.0 m** | High Resolution | **0.09 m** | High | Tracked |
| **3.0 m** | High Resolution | **0.10 m** | High | Tracked |
| **5.0 m** | Medium Noise | **0.16 m** | Moderate | Tracked |
| **10.0 m** | Medium Noise | **0.07 m** | Moderate | Tracked |
| **15.0 m** | Medium Noise | **0.11 m** | Moderate | Tracked |
| **25.0 m** | High Range | **0.77 m** | 11.1% (26/235 frames) | Raw aggregated |
| **30.0 m** | High Range | **2.85 m** | 5.9% (2/34 frames) | Raw aggregated |

The chart plots these as horizontal bars colour-coded by sensor config. The legend includes the smallest object face area successfully detected by each config.

---

## Analysis of the 30 m Extreme Error (2.85 m)

The 30 m trial exhibits a ranging error of **2.85 m** — an order of magnitude worse than every other distance. Several compounding factors explain this:

### 1. Extremely Low Detection Rate (5.9%)

Only **2 out of 34 frames** produced any detection at all. The detection centre was derived from the median of just 2 raw hits rather than a properly tracked bounding box. With so few samples, the aggregate is dominated by noise rather than converging toward the true position.

### 2. Range Resolution Degradation

The `New30m.cfg` profile has a range resolution of **9.8 cm** — 2.5× coarser than the high-res configs (3.9 cm). At 30 m, the radar's range bins are spaced nearly 10 cm apart, contributing a quantization floor to distance measurement. More critically, the coarser resolution produces fewer and more diffuse point returns, making centroid estimation unreliable.

### 3. Signal-to-Noise Ratio at Maximum Range

Radar received power follows an $R^{-4}$ relationship (round-trip path loss). At 30 m vs 15 m, the received signal power is:

$$\frac{P_{30}}{P_{15}} = \left(\frac{15}{30}\right)^4 = \frac{1}{16}$$

The signal is **16× weaker** at 30 m than at 15 m, pushing returns close to the noise floor. The whiteboard target (0.10 m depth, essentially a flat sheet) also has a very small radar cross-section when not perfectly perpendicular.

### 4. Narrow FoV Creates Alignment Sensitivity

The `New30m.cfg` narrows the field of view to **±5° azimuth and ±5° elevation**. Any slight misalignment between the sensor boresight and the target means the object sits at the edge of (or outside) the beam, further reducing returns. This likely contributed to the extremely sparse detection rate.

### 5. Aggressive DBSCAN Parameters

The 30 m manifests use `eps=0.5, min_points=1` — the most permissive clustering settings. While necessary to form any cluster from sparse returns, this also means a single noise point can create a spurious detection, and the cluster centroid is not meaningfully averaged.

### 6. No Baseline Calibration

The 30 m manifest has `baseline_z: null`, meaning the differential analysis plane split was bypassed. Without ground-plane separation, the pipeline runs DBSCAN on the entire point cloud, increasing the chance of clustering noise points together with the actual target return and pulling the centroid off-position.

---

## Mitigation Strategies

### Short Term (Configuration Tuning)

| Strategy | Expected Impact |
|---|---|
| **Increase frame count** — The 30 m trial had only 34 frames. Collecting 200+ frames (as the 25 m trial did) would improve the aggregated detection and allow the tracker to stabilize. | Reduces variance from $n=2$ to a statistically meaningful sample |
| **Raise `min_points` to 2+** — Requiring at least 2 points per cluster would eliminate single-point noise detections | Filters spurious returns |
| **Establish `baseline_z` calibration** — Performing the calibration phase before the 30 m test would enable ground-plane separation, removing clutter below the surface plane | Reduces false matches and centroid bias |
| **Widen FoV slightly** (±15°) — Relaxes alignment requirements while still concentrating energy at range | Better target illumination |

### Medium Term (Algorithm Improvements)

| Strategy | Expected Impact |
|---|---|
| **Temporal stacking** (`frame_stacker.py`) — Accumulate points across N frames before clustering, boosting effective point density at range | Already implemented; enabling it for long-range configs would directly improve cluster quality |
| **Range-adaptive DBSCAN parameters** — Scale `eps` proportionally to distance (e.g., `eps = 0.5 + 0.03 * range_m`) since point spread increases with range | Prevents over-splitting sparse long-range clusters |
| **Weighted centroid** — Weight each point by its SNR (available via TLV7 RGB metadata per ADR-019) when computing cluster centres | Reduces bias from low-SNR outlier points |
| **CFAR threshold tuning** — Lower the on-sensor CFAR detection threshold for the long-range profile to pass more candidate points to the host | More raw points → better clustering |

### Long Term (System Design)

| Strategy | Expected Impact |
|---|---|
| **Multi-config sweep** — Alternate between high-res (near) and high-range (far) configs every N frames, fusing detections across both | Best of both worlds: accurate near-field + detection at range |
| **Sensor fusion** — Combine radar with a camera or LIDAR for cross-validated ranging at distance | Eliminates single-sensor path-loss limitation |
| **Chirp sequence optimization** — Redesign the `New30m.cfg` FMCW profile to improve range resolution at 30 m (e.g., increase bandwidth while maintaining max range) | Better point localization at the range resolution level |

---

## How to Reproduce

```bash
# 1. Run the accuracy test (collects data into results/e2e_accuracy.json)
cd end-to-end && python -m pytest test_e2e_accuracy.py -v -s

# 2. Generate plots (reads results JSON, writes plots/)
cd end-to-end && python generators/plots/plot_e2e_accuracy.py
```

The plot is generated by `plot_position_accuracy_vs_range()` in `generators/plots/plot_e2e_accuracy.py`, which:
1. Loads `results/e2e_accuracy.json`
2. Extracts the first match's `distance_error_m` for each trial
3. Deduplicates by (config, distance), averaging errors for duplicates
4. Renders a horizontal bar chart with bars coloured by sensor config

### Source Files

| File | Role |
|---|---|
| `test_e2e_accuracy.py` | Test harness — replays CSVs, runs pipeline, saves JSON |
| `accuracy_metrics.py` | Matching algorithm and metric computation |
| `generators/plots/plot_e2e_accuracy.py` | All plotting functions including `plot_position_accuracy_vs_range()` |
| `manifests/*.json` | Ground-truth manifests for each trial |
| `results/e2e_accuracy.json` | Intermediate results (input to plotter) |
