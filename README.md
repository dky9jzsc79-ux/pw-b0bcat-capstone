# pw-b0bcat — Lunar Rover Hazard Detection

Real-time 3D hazard detection for a lunar terrain vehicle. A TI IWR6843LEVM
mmWave radar streams sparse point clouds; this pipeline classifies rocks
(positive obstacles) and craters (negative obstacles), tracks them across
frames, drives an operator GUI, and optionally drives an 8-light auxiliary
array for low-sun terrain.

---

## Why mmWave Radar

At the Lunar South Pole the sun stays near the horizon and casts long,
high-contrast shadows that hide hazards from cameras. mmWave radar works
in darkness, tolerates dust, and returns sparse 3D points without GPUs or
neural nets — at the cost of returning **only anomalies, never the ground
itself**. That single fact drives most of the architecture below.

---

## Performance Budget

| Slice | Budget | Notes |
|-------|--------|-------|
| **Motion-to-photon (system)** | 250 ms / 4 Hz | Sensor wire → operator pixel |
| **Spatial intelligence pipeline** | 80 ms / 12.5 Hz | `process_frame()` entry → render dict ready (ADR-011) |

Under load the system prefers **newer frames over older ones** (LIFO queue,
ADR-003) so latency cannot silently accumulate.

---

## Architecture

```mermaid
flowchart LR
    A[Frame source] --> B[LifoQueue]
    B --> C[Consumer thread]
    C --> D[radar_to_world]
    D --> E{baseline_z?}
    E -- no --> F[DBSCAN-only fallback]
    E -- yes --> G[segment_by_plane]
    G --> H[DBSCAN rocks ∥ craters]
    H --> I[classify_hazards_v2]
    F --> J[HazardTracker]
    I --> J
    J --> K[Lighting plugin]
    K --> L[render_queue]
    L --> M[Tkinter GUI / main thread]
```

The pipeline has **three logical stages** (baseline split → dual DBSCAN →
classification). See [ADR-021](adr/ADR-021_Baseline_Plane_Differential_Analysis.md)
for the full rationale and the predecessor approaches it replaced.

**Frame sources** are interchangeable; all implement
`run_threaded(data_queue, max_frames, stop_event, pause_event)`:

| Mode | Flag | Producer |
|------|------|----------|
| Simulated `.pcd` | (default) | `FrameProducer` |
| Live radar | `--live` | `UartFrameProducer` |
| CSV replay | `--replay <csv>` | `CsvFrameProducer` |

---

## Coordinate Frame & Calibration

World frame: **X = lateral, Y = forward (range), Z = up**, sensor at origin.

`radar_to_world()` ([coordinate_transform.py](spatial-intelligence/pipeline/coordinate_transform.py))
applies a tilt rotation about X; in `orientation: "inverted"` mode it
negates Z before the tilt. The firmware on the current board emits axes
that map directly to world axes — no axis permutation is applied. See
[ADR-020](adr/ADR-020_LTV_Sensor_Mounting.md).

**Calibration is operator-driven and per-session.** With the GUI open,
press *Calibrate Now* while the near field shows flat ground only. The
consumer collects `differential.calibration_frames` frames, DBSCAN-clusters
each, filters ground candidates by `Y ∈ [0, calibration_y_max]`, and
averages their Z into a single scalar `baseline_z`. Without calibration,
`process_frame()` falls back to DBSCAN-only mode and sets
`render_dict["calibration_required"] = True` — clusters appear but rocks
cannot be distinguished from craters.

---

## Running It

All commands run from the repo root with the venv active.

```bash
# Safest first run — simulated frames, GUI
python main.py --continuous-gui --infinite

# Replay a recorded log
python main.py --continuous-gui --infinite \
  --replay data-link/radar_log_20260204_121407.csv --replay-loop

# Live radar (macOS ports typically /dev/cu.usbmodem*)
python main.py --continuous-gui --infinite --live \
  --config DSP_cfg/high_res_less_noise.cfg \
  --cli-port /dev/ttyACM0 --data-port /dev/ttyACM1
```

Other useful flags (run `python main.py --help` for the full list):
`--passthrough` (skip perception, show raw cloud), `--dbscan-only` (skip
baseline split), `--log --csv-dir <dir>` (record live radar to CSV),
`--test-viz --scene <name>` (synthetic scene visualiser).

---

## Configuration

Two files at the repo root:

- **`Defaults.json`** — source-controlled template. Do not mutate at runtime.
- **`Parameters.json`** — active runtime config. GUI sliders write here;
  the consumer hot-reloads it every ~5 s. Created from defaults on first
  run.

---

## Repository Map

```text
main.py                          CLI entry; dispatches to runners
Defaults.json / Parameters.json  config template / live config
data-link/                       UART, TLV parsing, CSV log + replay
DSP_cfg/                        radar chirp profiles (*.cfg)
spatial-intelligence/
  pipeline/                     perception pipeline
  testing/                      pytest suite (run from this dir)
interface/                      Tkinter + Matplotlib GUIs
lighting-array/                 8-light operator-assist plugin
end-to-end/                     accuracy/latency tests, figure generators
optical-segmentation/           companion U-Net study (separate env — ADR-024)
adr/                            Architecture Decision Records
```

**`optical-segmentation/` is not part of the pipeline.** It is a companion
study — a U-Net that segments rocks from rendered lunar imagery, i.e. the
optical approach this project deliberately avoided for the reasons in
[Why mmWave Radar](#why-mmwave-radar). It shares no code and no environment
with the radar path; **do not install its TensorFlow dependencies into the
radar venv.** See [ADR-024](adr/ADR-024_Optical_Segmentation_Companion_Study.md)
and its own [README](optical-segmentation/README.md).

The render-dict and bbox schemas live in
[rendering.py](spatial-intelligence/pipeline/rendering.py); the CSV log
schema is fixed by [ADR-023](adr/ADR-023_CSV_Log_Schema.md); the lighting
plugin's solar-state table is in
[ADR-022](adr/ADR-022_Lighting_Array_Plugin.md).

---

## Non-Obvious Gotchas

- **The sensor returns only anomalies.** This is why RANSAC ground
  segmentation doesn't work here and why a calibrated baseline plane is
  needed.
- **Deprecated files still in tree:** `pipeline/ground_plane.py` (entire
  file) and the legacy depth-map code in `pipeline/hazard_detection.py`.
  `run_dbscan()` in `hazard_detection.py` is the part that is still live.
  Do not import from the deprecated paths.
- **Tkinter must run on the main thread on macOS.** Producer and
  consumer run in background threads; the GUI loop owns main.
- **`Parameters.json` is rewritten by the GUI.** If you hand-edit it
  while the GUI is open, your edits may be overwritten on the next
  slider event.
- **Calibration does not persist between sessions** — recalibrate on
  every launch.
- **Frame stacking is hardcoded to 8 frames / 4000-point cap** in
  [frame_stacker.py](spatial-intelligence/pipeline/frame_stacker.py);
  only `stack.enabled` is config-driven.
- **TLV7 parsing is on.** [ADR-019](adr/ADR-019_PointCloud_RGB_Metadata_for_Velocity_SNR.md)
  reversed ADR-017; velocity/SNR can be packed into Open3D RGB channels.

---

## Setup

Python 3.12 with Tk support is the intended runtime.

> **Hardware access.** Running in `--live` mode needs the IWR6843LEVM board,
> and the headless-Open3D shortcut below needs an account on the project's
> Raspberry Pi 5. Neither is required to run the simulated or CSV-replay
> modes, which cover everything in [Running It](#running-it). Credentials for
> the Pi are not published here — ask the maintainer.

```bash
python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If GUI imports fail, install a Python build that includes Tk
(`python.org` installer or `brew install python-tk@3.12`) and reinstall
deps.

### Raspberry Pi 5 — headless Open3D

The Pi 5 lacks full OpenGL, so the stock `pip install open3d` wheel won't
run the Open3D GUI/visualizer. We don't need it to: the Pi runs perception
only, packages results into a render dict, and the Tkinter + Matplotlib
GUI in [interface/](interface/) handles display. Open3D is used purely as
a compute library (PointCloud, `cluster_dbscan`).

**Preferred path: clone the build from the project Pi** (`scp` the prebuilt
wheel / installed package out of its venv). The from-source build below
takes ~4 hours of heavy CPU on the Pi and is easy to get wrong.

If you must build from source, follow the
[Open3D ARM guide](https://www.open3d.org/docs/latest/arm.html) and
configure CMake with GUI/CUDA/ML ops disabled:

```bash
cmake .. \
  -DBUILD_GUI:BOOL=OFF \
  -DBUILD_GLFW:BOOL=OFF \
  -DBUILD_CUDA_MODULE:BOOL=OFF \
  -DBUILD_TENSORFLOW_OPS:BOOL=OFF \
  -DBUILD_PYTORCH_OPS:BOOL=OFF
```

Reference: *"If the full OpenGL is not available (e.g. on Raspberry Pi
devices), the Open3D GUI code will compile but it won't run. In this case,
we recommend setting `-DBUILD_GUI=OFF` during the cmake configuration
step."* — Open3D ARM docs.

**Open questions / future work** (not blocking):

- We have not formally confirmed the Pi 5 is *not* exposing full OpenGL.
  Worth re-checking before any future attempt to run the Open3D visualizer
  on-device.
- Experimental GL on the VideoCore VII could come from the V3D driver or
  the [Zink-on-V3DV](https://blogs.igalia.com/itoral/2020/11/05/v3dv-zink/)
  Vulkan stack; see also [V3DLib](https://github.com/wimrijnders/V3DLib).
  If any of those mature, the render-dict → Matplotlib hop in
  [interface/](interface/) could be replaced by Open3D's own visualizer.
- An alternative dev loop is: Pi computes → write `.ply`/`.pcd`/`.npz` to
  disk → `scp` to a MacBook with full Open3D → `o3d.visualization.draw(...)`.

---

## Testing

```bash
# Main suite
cd spatial-intelligence && python -m pytest

# Data-link tests (from repo root)
python -m pytest data-link/test_tlv_unpacking.py data-link/test_csv_logging.py
```

The strongest signal for current behaviour comes from `test_baseline_plane.py`,
`test_classification_v2.py`, `test_hazard_tracker.py`,
`test_frame_stacker.py`, `test_coordinate_transform.py`,
`test_light_array.py`, and `test_stress_performance.py`. Older tests that
mention RANSAC are vestigial.

---

## Architecture Decision Records

ADRs live in [adr/](adr/). Start with the latest audit —
[ADR_Audit_2026-05-18.md](adr/ADR_Audit_2026-05-18.md) — for a map of
which ADRs are current, superseded, or partially stale. Key active ADRs:

- ADR-003 — LIFO queue concurrency
- ADR-011 — 80 ms spatial intelligence pipeline budget (within 250 ms system)
- ADR-018 — Temporal frame stacking
- ADR-019 — RGB metadata for velocity / SNR
- ADR-020 — LTV sensor mounting & coordinate transform
- ADR-021 — Baseline-plane + dual-DBSCAN pipeline
- ADR-022 — 8-light operator-assist plugin
- ADR-023 — CSV log schema
- ADR-024 — Optical segmentation companion study & sensor-fusion groundwork

---

## License

MIT — see [LICENSE](LICENSE). Third-party components (TI mmWave SDK demo code,
the kirkster96-derived TLV reader, and the Kaggle dataset used by
`optical-segmentation/`) carry their own terms; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
