# data-link Module Overview

The `data-link` folder implements the **UART data-link layer** between the IWR6843 mmWave radar sensor and the spatial-intelligence pipeline.  It handles serial configuration, binary TLV parsing, point-cloud construction, CSV logging/replay, and a legacy PyQt visualizer.

## Module Flow

```mermaid
flowchart TD
    subgraph Hardware
        RADAR[IWR6843 Radar Sensor]
    end

    subgraph DSP_cfg[DSP_cfg/]
        CFG[".cfg chirp profile"]
    end

    subgraph data-link

        RTT[read_tlv_terminal.py]
        PMD[parser_mmw_demo.py]
        CFP[csv_frame_producer.py]
        MPS[mmw_parse_script.py]
        CSV[(radar_log_*.csv)]
        TUT[test_tlv_unpacking.py]

        %% Live UART path
        CFG --> RTT
        RADAR -- "UART bytes\n(/dev/ttyACM1)" --> RTT
        RTT -- "raw byte buffer" --> PMD
        PMD -- "parsed arrays\n(x,y,z,v,snr,noise)" --> RTT
        RTT -- "Open3D PointCloud\n(UartFrameProducer)" --> QUEUE([data_queue\nLifoQueue])
        RTT -- "--log" --> CSV

        %% CSV replay path
        CSV -- "offline replay" --> CFP
        CFP -- "Open3D PointCloud\n(CsvFrameProducer)" --> QUEUE

        %% Legacy visualizer
        RADAR -- "UART bytes" --> MPS
        MPS -- "imports" --> PMD
        MPS -- "PyQt scatter plot" --> PYQT[PyQt5 GUI]

        %% Tests
        CSV -- "test data" --> TUT
        TUT -- "imports" --> RTT
    end

    QUEUE --> PIPELINE[spatial-intelligence pipeline]
```

## Module Descriptions

### [parser_mmw_demo.py](parser_mmw_demo.py)
**Low-level TLV binary parser** (derived from TI's mmWave SDK).  
- Scans a byte buffer for the 8-byte magic word that marks the start of each radar frame.
- Extracts the 40-byte packet header (frame number, CPU cycles, detected-object count, TLV count).
- Unpacks **TLV Type 1** (detected points — x, y, z, v as IEEE-754 floats) and **TLV Type 7** (SNR / noise as uint16 pairs).
- Computes derived values: range, azimuth, and elevation angle for each detected object.
- Returns parallel arrays consumed by upstream callers.

### [read_tlv_terminal.py](read_tlv_terminal.py)
**Primary live-UART reader and pipeline data producer.**  
- Opens CLI + Data serial ports to the radar, sends the `.cfg` chirp profile, and enters a read loop.
- Buffers incoming bytes, locates the magic word, and delegates to `parser_mmw_demo.parser_one_mmw_demo_output_packet()` for frame parsing.
- Converts parsed arrays into an **Open3D `PointCloud`** with velocity/SNR packed into RGB channels (`xyz_to_pointcloud`, `pack_velocity_snr_as_rgb`).
- Exposes `UartFrameProducer` — a drop-in producer for the spatial-intelligence pipeline's threaded runner (see ADR-016).
- Provides CLI modes: `--log` (CSV logging), `--commit` (auto git-commit), `--stream` (raw hex dump), `--stop` (halt sensor).
- Helper utilities: `to_xyz_array`, `parseConfigFile`, `initCsvLogging`, `saveCsvLog`, `commitCsvLog`.

### [csv_frame_producer.py](csv_frame_producer.py)
**Offline CSV replay producer** for development and testing without live hardware.  
- Reads a `radar_log_*.csv` written by `read_tlv_terminal.py --log`.
- Groups rows by timestamp to reconstruct per-frame point sets.
- Supports two timing modes: **original-timestamp replay** (scaled by `replay_speed`) or **fixed-rate** (`frame_rate` Hz).
- Exposes `CsvFrameProducer` with the same `run_threaded` / `iter_frames` API as `UartFrameProducer`, making it a transparent stand-in for the pipeline runner.
- Supports `--loop` for infinite replay (`--infinite` mode in `main.py`).

### [mmw_parse_script.py](mmw_parse_script.py)
**Legacy standalone visualizer** (PyQt5 + pyqtgraph scatter plot).  
- Combines serial configuration, config-file parsing, and a `readAndParseData14xx` loop with a `MyWidget` PyQt5 window for real-time 2-D point display.
- Imports `parser_one_mmw_demo_output_packet` from `parser_mmw_demo.py`.
- Largely superseded by `read_tlv_terminal.py` + the integrated GUI, but retained as a quick standalone debugging tool.

### [test_tlv_unpacking.py](test_tlv_unpacking.py)
**Verification test suite** for TLV unpacking and point-cloud creation.  
- Loads real radar data from `radar_log_20260204_121407.csv`.
- 10 tests covering: XYZ coordinate validation, velocity/SNR ranges, multi-frame consistency, RGB channel packing accuracy, numerical stability, data-type consistency, performance metrics, and an end-to-end CSV → PointCloud pipeline test.
- Open3D-dependent tests are gracefully skipped when the library is unavailable.

### [radar_log_20260204_121407.csv](radar_log_20260204_121407.csv)
**Sample recorded dataset** — timestamped per-object rows (X, Y, Z, V, Range, Azimuth, Elevation, SNR, Noise) used for offline replay and testing.
