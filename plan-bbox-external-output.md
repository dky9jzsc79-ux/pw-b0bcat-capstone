# Plan: External Bounding Box Output Adapter

## Problem

Bounding box data from the hazard detection pipeline currently terminates at the GUI (`streaming_gui.py`). No external system can consume detection results.

## Current Data Flow

```
process_frame() → render_dict → render_queue → StreamingIntegratedGUI (display only)
```

The `render_dict['bounding_boxes']` list contains tracker-enriched bbox dicts:

```python
{
    'type': 'rock' | 'crater',
    'min_bound': [x, y, z],
    'max_bound': [x, y, z],
    'center': [x, y, z],
    'extent': [width, depth, height],
    'volume': float,
    'color': [r, g, b],
    'track_id': int
}
```

## Proposed Integration Point

Tap the consumer thread in `runners.py` (lines 209–213), immediately after `tracker.update()` applies track IDs. This is the earliest point where bounding boxes are finalized.

## Options

### Option A — UDP JSON Broadcast (Recommended for real-time)

- Add a lightweight UDP sender in `runners.py` after tracker update.
- Serialize `bounding_boxes` + `hazard_summary` + timestamp as JSON.
- Broadcast to a configurable `host:port` (default `localhost:5005`).
- Zero-copy, fire-and-forget — no backpressure risk on the pipeline.
- Add `udp_output` section to `Parameters.json` (`enabled`, `host`, `port`).

**Pros:** Lowest latency, no blocking, simple consumer implementation.  
**Cons:** Unreliable delivery (UDP), consumer must be listening.

### Option B — MQTT Publish

- Publish bbox JSON to an MQTT topic (e.g., `bobcat/hazards`).
- Requires an MQTT broker (Mosquitto) running on the Pi or network.
- Add `paho-mqtt` dependency.

**Pros:** Pub/sub decoupling, multiple consumers, QoS options.  
**Cons:** Extra dependency and broker process.

### Option C — Shared Memory / Memory-Mapped File

- Write bbox data to a fixed-size shared memory segment or mmap file.
- Consumer reads at its own cadence.
- Good for co-located C/C++ consumers on the Pi.

**Pros:** Zero-copy, lowest overhead.  
**Cons:** Platform-specific, complex serialization, single-machine only.

### Option D — CSV/JSON File Logging

- Append each frame's bbox data to a log file.
- Useful for post-processing and analysis, not real-time consumption.

**Pros:** Simplest, good for replay analysis.  
**Cons:** Not real-time, disk I/O overhead, file growth.

## Implementation Steps (Option A — UDP)

1. **Add config** — New `udp_output` key in `Defaults.json` and `Parameters.json`:
   ```json
   "udp_output": {
       "enabled": false,
       "host": "127.0.0.1",
       "port": 5005
   }
   ```

2. **Create output module** — `spatial-intelligence/pipeline/bbox_output.py`:
   - `BboxUdpSender` class: opens a UDP socket, provides `send(bboxes, summary, timestamp)`.
   - JSON-serializes the payload, converts NumPy arrays to lists.
   - Catches and logs send errors without blocking the pipeline.

3. **Wire into consumer thread** — In `runners.py`, after `tracker.update()`:
   ```python
   if udp_sender and udp_config.get('enabled'):
       udp_sender.send(render_dict['bounding_boxes'], render_dict['hazard_summary'], frame_ts)
   ```

4. **Add example consumer script** — `tools/bbox_listener.py`:
   - Simple UDP socket listener that prints incoming hazard JSON.
   - Serves as documentation and integration reference.

5. **Test** — Unit test for `BboxUdpSender` with a mock socket. Integration test with loopback listener.

## Message Schema

```json
{
    "timestamp_ms": 1712500000000,
    "frame_id": 142,
    "hazard_summary": {
        "total_hazards": 2,
        "num_rock_hazards": 1,
        "num_crater_hazards": 1,
        "slope_hazard": false,
        "slope_angle_deg": 3.2
    },
    "bounding_boxes": [
        {
            "track_id": 7,
            "type": "rock",
            "center": [0.3, 1.2, 0.15],
            "extent": [0.4, 0.5, 0.3],
            "min_bound": [0.1, 0.95, 0.0],
            "max_bound": [0.5, 1.45, 0.3]
        }
    ]
}
```

## Constraints

- Must not add more than ~1 ms to the per-frame budget (80 ms total).
- Must fail silently if no consumer is listening (UDP satisfies this).
- Must be opt-in via config (`enabled: false` by default).
- No new threads — send inline in the consumer thread (UDP sendto is non-blocking for small payloads).
