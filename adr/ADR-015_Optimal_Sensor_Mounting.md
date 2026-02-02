# **ADR-015: Optimal Sensor Mounting Configuration**

Date: 2026-01-31  
Deciders: Mason  
Domain: Hardware / System Configuration

## **Context**

The TI IWR6843LEVM mmWave radar sensor requires physical mounting to scan terrain for hazard detection. The original test data generation (ADR-012) assumed a simplified "modular" configuration:

- Sensor Height: 0.5m
- Sensor Tilt: 0° (horizontal)
- Ground Plane: Z = -0.5m

This assumption was convenient for unit testing but did not reflect realistic deployment geometry. With a 0° tilt and ±40° elevation FoV, only the lower portion of the sensor's beam would intersect the ground plane, resulting in:

1. Reduced ground coverage area
2. Lower point density at operational ranges
3. Unrealistic test data that doesn't match sensor behavior

An analysis was needed to determine the optimal mounting configuration that maximizes ground coverage while achieving the specified 30m detection range.

## **Decision**

We will mount the sensor with the following configuration:

| Parameter | Value | Units |
|-----------|-------|-------|
| **Sensor Height** | 0.5 | meters |
| **Sensor Tilt** | -41° | degrees (downward) |
| **Ground Plane** | Z = -0.5 | meters (relative to sensor) |
| **Far Edge Range** | 30.0 | meters |
| **Near Edge Range** | 0.65 | meters |
| **Azimuth FoV** | ±55° | degrees |
| **Elevation FoV** | ±40° | degrees |

### **Technical Details**

#### IWR6843LEVM Specifications (per product spec)

| Parameter | Spec Value | Notes |
|-----------|------------|-------|
| Azimuth FoV | ±60° (use ±55° for gain) | Accounting for antenna gain drop-off |
| Elevation FoV | ±40° | ODS antenna pattern (wider than ISK) |
| Max Detection Range | 35m | Limited by 6dBi antenna gain |
| Azimuth Resolution | 15° | Cannot distinguish objects in same bin |
| Elevation Resolution | 58° | Cannot distinguish vertically stacked objects |

#### Mounting Geometry Derivation

For a tilted sensor at height $h$ with downward tilt angle $\theta_{tilt}$ and elevation FoV half-angle $\phi$:

**Far edge** (upper beam limit hits ground):
$$R_{far} = \frac{h}{\sin(\theta_{tilt} - \phi)}$$

**Near edge** (lower beam limit hits ground):
$$R_{near} = \frac{h}{\sin(\theta_{tilt} + \phi)}$$

Given requirements:
- $h = 0.5m$ (compact mounting)
- $R_{far} = 30m$ (operational range requirement)
- $\phi = 40°$ (elevation FoV half-angle)

Solving for tilt angle:
$$\theta_{tilt} = \arcsin\left(\frac{h}{R_{far}}\right) + \phi$$
$$\theta_{tilt} = \arcsin\left(\frac{0.5}{30}\right) + 40° \approx 0.96° + 40° = 40.96°$$

Rounding to **41°** for practical mounting.

Near edge calculation:
$$R_{near} = \frac{0.5}{\sin(41° + 40°)} = \frac{0.5}{\sin(81°)} = \frac{0.5}{0.988} \approx 0.51m$$

*Note: Practical minimum is ~0.65m due to near-field antenna effects.*

#### Coverage Diagram

```
                    Sensor @ 0.5m
                    Tilt: -41° (downward)
                         |
                        \|/
                    ±40° \ | / elevation FoV
                          \|/
    ______________________\|/___________________________________ Ground (Z=0)
                        0.65m                              30m
                        (near)                             (far)
    
    <------ Azimuth coverage: ±55° (110° total) ------>
```

#### Ground Coverage Area

At the optimal mounting:

| Range | Azimuth Width | Coverage Area |
|-------|---------------|---------------|
| 5m | 9.5m | ~24 m² |
| 10m | 19.0m | ~95 m² |
| 20m | 38.0m | ~380 m² |
| 30m | 57.1m | ~857 m² |

Total usable detection volume: ~2,800 m³

## **Alternatives Considered**

### Option A: 0° Tilt (Original Test Configuration)
- **Description:** Horizontal sensor orientation, simpler geometry
- **Pros:** Easier test data generation, symmetric coordinate system
- **Cons:** Only lower ±15° of beam hits ground at near ranges, poor coverage efficiency
- **Rejection Reason:** Wastes 50%+ of sensor FoV on empty space above ground

### Option B: 1.0m Height with -30° Tilt
- **Description:** Higher mount, shallower angle
- **Pros:** Better near-range coverage (1.0m minimum), less extreme tilt
- **Cons:** Larger physical mounting structure required
- **Rejection Reason:** 0.5m height constraint from vehicle/robot chassis design

### Option C: 0.5m Height with -60° Tilt (Steep Downward)
- **Description:** Aggressive downward angle
- **Pros:** Excellent near-range coverage (~0.3m)
- **Cons:** Far edge only reaches ~12m, insufficient for 30m requirement
- **Rejection Reason:** Does not meet 30m range specification

### Option D: Variable Tilt (Servo-Actuated)
- **Description:** Dynamically adjust tilt angle based on terrain
- **Pros:** Optimal coverage at all ranges
- **Cons:** Mechanical complexity, calibration drift, additional failure modes
- **Rejection Reason:** Out of scope for current system design; fixed mount preferred

## **Consequences**

### Positive

- **Maximum Ground Coverage:** -41° tilt places the center of the elevation FoV directly at the ground, maximizing point density across the operational range
- **30m Specification Met:** Far edge of detection cone reaches exactly 30m as required
- **Minimal Blind Spot:** Near edge at 0.65m provides close-range detection for immediate hazards
- **Realistic Test Data:** Test data generator now produces points within actual sensor geometry (ADR-012 updated)
- **Consistent Configuration:** Single mounting spec for all deployment scenarios

### Negative

- **Fixed Geometry:** Cannot adapt to different operational ranges without hardware modification
- **Near-Field Gap:** 0.65m minimum range means hazards directly beneath the sensor are not detected (acceptable for forward-looking hazard detection)
- **Tilt Sensitivity:** ±2° mounting error shifts coverage by ~1-2m at far range; requires careful installation
- **Coordinate Transform:** Pipeline must account for tilted sensor frame when interpreting point cloud data

## **Implementation Notes**

### Configuration Files Updated

1. **Defaults.json** — `sensor.tilt_deg: -41.0`, `sensor.min_range_m: 0.65`
2. **test_spatial_subsystem.py** — Test config matches deployment parameters
3. **test_data_gen.py** — `PointCloudGenerator` defaults to -41° tilt

### Verification

Test suite (ADR-012) re-verified with realistic parameters — all 20 tests pass.

## **References**

- IWR6843LEVM Product Specification (TI)
- Spec_limitations.pdf (Project hardware constraints document)
- ADR-012: Verification Test Suite Architecture
- ADR-013: Test Landscape Visualization Mode
- ADR-014: Slope Compensation and Sparse Data Handling
