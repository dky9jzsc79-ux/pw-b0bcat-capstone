# **ADR-016: Data-Link and Spatial-Intelligence Merge**

Date: 2026-02-05
Deciders: Mason, Zach
Domain: Software / Integration

## **Context**

The system has two branches under active development:

1. **Data-Link Branch:** Implements UART serial communication with the IWR6843 radar sensor, parsing TLV packets into (N,3) XYZ arrays and converting them to Open3D PointCloud objects.

2. **Spatial-Intelligence Branch:** Implements the processing pipeline that consumes PointCloud frames, performs ground plane segmentation, clustering, and hazard detection.

These branches must be merged to create the complete real-time system. Currently, the spatial-intelligence branch uses a simulated `FrameProducer` that reads from a `.pcd` file. Post-merge, the Data-Link UART reader will replace this simulation as the frame source.

## **Decision**

We will merge by implementing a **drop-in replacement pattern**, where the Data-Link producer conforms to the existing `FrameProducer` interface. This minimizes changes to the spatial-intelligence pipeline.

## **Technical Details**

### **Interface Contract**

The Data-Link producer must implement the following interface (from `pipeline/data_producer.py`):

```python
def run_threaded(
    self,
    data_queue: queue.LifoQueue,  # Push frames here
    max_frames: Optional[int],    # None = infinite
    stop_event: threading.Event,  # Signal to terminate
    pause_event: threading.Event  # Signal to pause production
) -> None
```

**Frame Format:** Each frame must be an `o3d.geometry.PointCloud` with points set:
```python
pcd = o3d.geometry.PointCloud()
pcd.points = o3d.utility.Vector3dVector(xyz_array)  # (N, 3) float64
```

### **Required Changes**

| File | Change | Owner |
|------|--------|-------|
| `spatial-intelligence/pipeline/runners.py` (L43) | Change `Queue(maxsize=10)` → `LifoQueue(maxsize=10)` | spatial-intelligence |
| `spatial-intelligence/pipeline/runners.py` (L5) | Update import: `from queue import LifoQueue, Empty` | spatial-intelligence |
| `data-link/kirkster96_modified_scripts/read_tlv_terminal.py` | Wrap `main()` logic into a class matching `run_threaded` signature | data-link |
| `data-link/kirkster96_modified_scripts/read_tlv_terminal.py` | Respect `stop_event` and `pause_event` in the read loop | data-link |

### **Data-Link Producer Implementation**

The existing `read_tlv_terminal.py` already has the core functionality:
- `to_xyz_array()` — converts x/y/z lists to (N,3) numpy array
- `xyz_to_pointcloud()` — converts numpy array to Open3D PointCloud
- `main()` loop with optional `data_queue` parameter

Required refactoring:
```python
class UartFrameProducer:
    """Drop-in replacement for FrameProducer using live UART data."""
    
    def __init__(self, config_file: str, cli_port: str = '/dev/ttyUSB0',
                 data_port: str = '/dev/ttyUSB1'):
        self.config_file = config_file
        self.cli_port = cli_port
        self.data_port = data_port
        self.running = False
    
    def run_threaded(self, data_queue, max_frames, stop_event, pause_event):
        """Match FrameProducer.run_threaded signature."""
        CLIport, Dataport = serialConfig(self.config_file)
        configParameters = parseConfigFile(self.config_file)
        self.running = True
        frames_produced = 0
        
        try:
            while self.running:
                if stop_event and stop_event.is_set():
                    break
                if pause_event and pause_event.is_set():
                    time.sleep(0.1)
                    continue
                if max_frames and frames_produced >= max_frames:
                    break
                
                dataOK, detObj = readAndParseData(Dataport, configParameters)
                if dataOK:
                    pcd = xyz_to_pointcloud(detObj["xyz"])
                    try:
                        data_queue.put(pcd, timeout=0.01)
                        frames_produced += 1
                    except Full:
                        pass  # Queue full, LIFO will drop oldest
        finally:
            CLIport.write(('sensorStop\n').encode())
            CLIport.close()
            Dataport.close()
    
    def stop(self):
        self.running = False
```

### **Queue Type Change (ADR-003 Compliance)**

Per ADR-003, the system requires LIFO semantics to ensure the operator always sees the most recent frame. The current implementation incorrectly uses FIFO:

```python
# Current (incorrect):
from queue import Queue, Empty
data_queue = Queue(maxsize=10)

# Required (per ADR-003):
from queue import LifoQueue, Empty
data_queue = LifoQueue(maxsize=10)
```

### **Merge Checklist**

- [x] Data-Link: Implement `UartFrameProducer` class with `run_threaded()` interface
- [x] Data-Link: Add `stop_event` and `pause_event` handling to UART read loop
- [x] Spatial-Intelligence: Change `Queue` → `LifoQueue` in `runners.py`
- [x] Spatial-Intelligence: Update imports in `runners.py`
- [x] Integration: Create factory function to select producer (simulation vs. UART)
- [ ] Integration: Test with captured TLV data or live hardware
- [ ] Integration: Verify frame rate meets 4 Hz target

## **Alternatives Considered**

* **Adapter Layer:** Create an intermediate adapter that translates between UART output and pipeline input.
  * **Rejection Reason:** Adds unnecessary abstraction. The existing `xyz_to_pointcloud()` function already produces the correct format.

* **Direct Coupling:** Have the pipeline call UART functions directly.
  * **Rejection Reason:** Violates separation of concerns and makes testing difficult. The producer-consumer pattern with a queue is already established per ADR-003 and ADR-008.

## **Consequences**

* **Positive:** Minimal changes to either branch; each can be tested independently.
* **Positive:** Simulation mode (`FrameProducer`) remains available for development/testing.
* **Positive:** Complies with ADR-003 (LIFO) and ADR-008 (concurrency model).
* **Negative:** Requires coordination between branch owners on interface contract.
* **Negative:** Full integration testing requires hardware or captured TLV data.

## **References**

* ADR-001: Data Link Protocol (UART @ 921,600 bps)
* ADR-003: Concurrency Architecture (LIFO Queue)
* ADR-008: Pipeline Concurrency Model (Producer-Consumer)
* `spatial-intelligence/pipeline/data_producer.py` — `FrameProducer` reference implementation
* `data-link/kirkster96_modified_scripts/read_tlv_terminal.py` — UART parsing implementation
