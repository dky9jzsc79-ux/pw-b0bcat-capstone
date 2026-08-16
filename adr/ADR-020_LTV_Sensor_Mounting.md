# **ADR-020: LTV Sensor Mounting & Coordinate Transform**

Date: 2026-02-21  
Updated: 2026-05-18  
Deciders: Team  
Supersedes: ADR-015

> **Note (2026-05-18):** This ADR was originally drafted as ADR-018 and later renumbered to ADR-020 (ADR-018 became Temporal Stacking, ADR-019 became RGB metadata). The Decision section's matrix derivation describes a full firmware-axis remap + inversion + tilt; the implemented transform in `pipeline/coordinate_transform.py` is simpler — see the **Implemented Transform** section below.

Domain: Hardware / Perception / Pipeline Architecture

## **Context**

ADR-015 specified a 0.5m height / -41° tilt mounting based on a compact chassis design constraint. With the move to the LTV (Lunar Terrain Vehicle) platform, the physical mounting point is at 2.0m and an analysis of the IWR6843LEVM antenna radiation patterns dictates:

1. **Inverted (upside-down) mounting** — the radiation pattern of the ODS antenna is better utilised when the board is flipped.
2. **26° downward tilt** — chosen to optimise the overlap of the main-lobe footprint with the operational terrain zone.

Additionally, the IWR6843LEVM firmware on this board outputs point cloud coordinates in a non-standard axis order:

| Radar axis | Physical meaning |
|------------|------------------|
| x | Elevation |
| y | Range (distance perpendicular to antenna) |
| z | Azimuth |

This differs from the standard TI SDK convention (x=azimuth, y=range, z=elevation) and, combined with the inverted mount, requires a coordinate transform before the spatial-intelligence pipeline can process the data.

## **Decision**

### Mounting Configuration

| Parameter | Value | Units |
|-----------|-------|-------|
| **Sensor Height** | 2.0 | meters |
| **Sensor Tilt** | -26° | degrees (downward from horizontal) |
| **Orientation** | Inverted | (upside-down) |
| **Ground Plane** | Z = -2.0 | meters (relative to sensor origin) |
| **Near Edge Range** | 2.19 | meters |
| **Far Edge Range** | SNR-limited | upper beam above horizon (see §Geometry) |
| **Azimuth FoV** | ±55° | degrees |
| **Elevation FoV** | ±40° | degrees |

### Coordinate Transform

A `radar_to_world()` function is applied as the first step of `process_frame()` in the pipeline (and before the passthrough branch in `runners.py`). The transform converts radar-native coordinates to the pipeline's world frame (X=lateral, Y=forward, Z=up, sensor at origin).

The combined transform (axis remap for firmware ordering + inversion for upside-down + tilt rotation) is a single 3×3 matrix:

$$\vec{p}_w = R \cdot \vec{p}_r  \quad\text{where}\quad R = \begin{pmatrix} 0 & 0 & -1 \\ -\sin\theta & \cos\theta & 0 \\ -\cos\theta & -\sin\theta & 0 \end{pmatrix}$$

with $\theta = 26°$.

**Derivation:**

*Step 1 — Axis remap + inversion*: Firmware outputs $(x_r, y_r, z_r) = (\text{elev}, \text{range}, \text{azim})$. Upside-down mounting flips the physical elevation and azimuth signs. Mapping to an intermediate boresight-aligned frame:

$$X' = -z_r, \quad Y' = y_r, \quad Z' = -x_r$$

*Step 2 — Tilt rotation*: Rotate by $\theta$ about the $X'$ axis (pitching boresight downward):

$$X_w = X', \quad Y_w = Y'\cos\theta + Z'\sin\theta, \quad Z_w = -Y'\sin\theta + Z'\cos\theta$$

Combining yields the matrix above.

### Configuration Schema

New keys in `sensor` section of `Defaults.json`:

| Key | Value | Description |
|-----|-------|-------------|
| `orientation` | `"inverted"` / `"standard"` | `"inverted"` activates the transform; `"standard"` is a no-op (for test data / simulation) |
| `radar_axes` | `"xyz_elev_range_azim"` | Documents firmware axis order (informational) |

### Transform Placement

The transform lives in `pipeline/coordinate_transform.py` and is called:
- At the top of `process_frame()` in `manager.py`
- In the consumer worker in `runners.py`, after the stacker drain and before the passthrough/process branch

This ensures all downstream stages receive world-frame data. Test data generators produce world-frame points directly and use `orientation: "standard"` to bypass the transform.

### Implemented Transform (2026-05-18)

In practice, the IWR6843 firmware on this board outputs point clouds already in (x=lateral, y=range, z=height) order, so **no axis permutation is applied**. The implemented `radar_to_world()` performs only:

- **Standard mounting:** a single tilt rotation about the lateral (X) axis.
- **Inverted mounting:** negate the height (Z) axis, then tilt about X.

Matrices actually constructed by `build_transform_matrix(tilt_deg, inverted)`:

$$R_{\text{standard}} = \begin{pmatrix} 1 & 0 & 0 \\ 0 & \cos\theta & \sin\theta \\ 0 & -\sin\theta & \cos\theta \end{pmatrix} \qquad R_{\text{inverted}} = \begin{pmatrix} 1 & 0 & 0 \\ 0 & \cos\theta & \sin\theta \\ 0 & \sin\theta & -\cos\theta \end{pmatrix}$$

The full $R$ matrix in the original Decision section above (with $-1$ in the $(0,2)$ entry) was based on a firmware axis ordering that does not match what the current board actually emits.

## **Technical Details**

### FoV Geometry at 2m / 26°

With $h = 2.0\text{m}$, $\theta_{\text{tilt}} = 26°$, $\phi_{\text{elev}} = 40°$:

**Near edge** (lower beam limit):
$$R_{\text{near}} = \frac{h}{\sin(\theta + \phi)} = \frac{2.0}{\sin(66°)} = 2.19\text{m}$$

**Far edge** (upper beam limit):
$$\theta - \phi = 26° - 40° = -14° \quad\text{(above horizon)}$$

The upper beam edge never intersects the ground — far-range coverage is limited by radar SNR, not geometry. Unlike the ADR-015 configuration (where tilt was specifically optimised to place the far edge at 30m), this mounting trades geometric far-range precision for optimal radiation pattern coverage.

### Impact on Negative Hazard Detection

The pipeline's negative hazard detection is largely geometry-agnostic (RANSAC discovers the plane, signed distance is plane-relative, depth map uses actual point bounds). Key considerations:

- **Coverage ratio gate**: The classification stage skips crater detection below 5% ground coverage. With different FoV geometry, the `thresholds.voxel_size` may need re-tuning to maintain >5% coverage.
- **Closing kernel**: Previously hardcoded at 7×7; now configurable via `thresholds.closing_kernel` to allow tuning for different point density distributions.
- **Depth window**: The 2.0m grey dilation window should be reviewed against expected crater diameters at operational ranges.

### Performance

The transform is a single matrix multiply on an N×3 array (`points @ R.T`). For 500 points this takes <0.1ms — negligible against the 80 ms spatial intelligence pipeline budget (ADR-011).

## **Alternatives Considered**

### Option A: Transform at Data Source (Producers)
- **Description:** Apply transform in `UartFrameProducer` / `CsvFrameProducer`
- **Pros:** Stacked frames arrive pre-transformed; producers output world-frame data
- **Cons:** Every producer needs transform logic; test producers need to opt out
- **Rejection Reason:** Duplicates logic across producers; pipeline-entry approach is cleaner

### Option B: Adjust Tilt to 44° for Geometric 30m Far Edge
- **Description:** Increase tilt to $\arcsin(2.0/30) + 40° = 44°$ for the ADR-015 far-edge formula
- **Pros:** Geometric guarantee of 30m coverage
- **Cons:** Suboptimal radiation pattern; the 26° angle was chosen from antenna analysis
- **Rejection Reason:** Radiation pattern performance takes priority; 30m is achievable via SNR

### Option C: No Transform (Require Standard TI Axes)
- **Description:** Reconfigure firmware to output standard axes
- **Pros:** No software transform needed
- **Cons:** Firmware axis order is fixed by board configuration; inversion still requires handling
- **Rejection Reason:** Hardware constraint — firmware outputs this axis ordering

## **Consequences**

### Positive

- **Correct World Frame:** All pipeline stages receive properly oriented data regardless of physical mounting
- **Configurable:** `orientation` flag allows clean switching between live hardware and test/simulation modes
- **Minimal Performance Cost:** <0.1ms per frame for the transform
- **Backward Compatible:** `orientation: "standard"` preserves existing test behavior; `config_loader` applies defaults for older config files
- **Closing Kernel Parameterised:** `thresholds.closing_kernel` allows tuning for different mounting configurations without code changes

### Negative

- **FoV Geometry Uncertainty:** Far-range coverage is SNR-limited, not geometry-bounded; actual detection range must be validated empirically
- **Threshold Re-tuning Required:** `voxel_size`, `dbscan.eps`, `depth_window`, and `closing_kernel` may need adjustment for the new point density distribution
- **Near-range blind spot increased:** 2.19m minimum (was 0.65m) means no detection in the first 2m ahead of the vehicle

## **Implementation Notes**

### Files Changed

| File | Change |
|------|--------|
| `pipeline/coordinate_transform.py` | **New** — transform matrix builder and `radar_to_world()` function |
| `pipeline/manager.py` | Call `radar_to_world()` as Stage 0 at top of `process_frame()` |
| `pipeline/runners.py` | Apply transform in consumer workers (GUI + headless) before passthrough/process branch |
| `pipeline/config_loader.py` | Apply sensor orientation defaults for backward compat |
| `pipeline/hazard_detection.py` | Parameterize closing kernel from `thresholds.closing_kernel` |
| `Defaults.json` | Updated sensor block with LTV params; added `closing_kernel` to thresholds |
| `testing/test_data_gen.py` | Updated defaults to ground_z=-2.0, tilt=-26°, min_range=2.19m |
| `testing/test_spatial_subsystem.py` | Updated `get_test_config()` with LTV params + `orientation: "standard"` |
| `testing/test_coordinate_transform.py` | **New** — unit tests for transform matrix and `radar_to_world()` |
| `adr/ADR-015_Optimal_Sensor_Mounting.md` | Marked as superseded |

### Verification

- Existing 20-test spatial subsystem suite passes with updated ground-height defaults
- New coordinate transform tests validate axis mapping, boresight projection, ground hit, and batch correctness
- Integration validation: feed recorded CSV data with `orientation: "inverted"`, confirm ground at Z ≈ −2.0m

## **References**

- ADR-015: Optimal Sensor Mounting Configuration (superseded)
- ADR-005: Negative Crater Detection
- ADR-011: 80ms Performance Budget
- ADR-014: Slope Compensation and Sparse Data Handling
- IWR6843LEVM Product Specification (TI)
- LTV antenna radiation pattern analysis
