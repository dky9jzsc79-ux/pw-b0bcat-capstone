# **ADR-008: Pipeline Concurrency Model**

**Status: Partially Superseded by [ADR-021](ADR-021_Baseline_Plane_Differential_Analysis.md) (2026-05-18)**

The producer/consumer + `LifoQueue` architecture described here is still accurate (see also ADR-003). The 6-stage pipeline structure (RANSAC → pre-filter → positive DBSCAN ∥ negative depth map → classification → output) is **obsolete**. The current pipeline has ~3 stages (baseline-plane split → dual DBSCAN → classification) and parallelizes the two DBSCAN calls. Documentation file references (`pipeline/Documentation/ARCHITECTURE.md`, `PLAN.md`) no longer exist. See ADR-021.

Date: 2025-11-16
Deciders: Mason
Domain: Software

## **Context**

The core issue was the need to process PointCloud data in real-time (targeting >4 Hz) on a multi-core Raspberry Pi 5. A purely sequential execution of the processing stages was identified as a potential bottleneck, unlikely to meet the performance requirements. The pipeline was designed to be parallelizable after the initial ground plane segmentation stage.

## **Decision**

We decided to implement a multi-threaded, producer-consumer architecture to achieve real-time performance.

### **Technical Details**

*   **Producer/Consumer Pattern:**
    *   A `FrameProducer` thread simulates or acquires PointCloud frames at a target rate (e.g., 4 Hz) and places them into a thread-safe `data_queue`.
    *   A main consumer thread retrieves frames from the `data_queue` and orchestrates their processing.

*   **Parallel Stage Execution:**
    *   Within the `process_frame` function, after the initial sequential execution of Stage 1 (Ground Plane Segmentation) and Stage 2 (Pre-cluster Filtering), the pipeline spawns two worker threads to execute independent tasks concurrently.
    *   **Thread A:** Executes Stage 3 (Positive Hazard Detection - DBSCAN).
    *   **Thread B:** Executes Stage 4 (Negative Hazard Detection - Hybrid Depth Map).

*   **Synchronization:**
    *   A thread-safe `results_queue` is used to collect the outputs from the parallel stages (3 and 4).
    *   The main consumer thread blocks and waits until it has received results from both worker threads before proceeding to the sequential post-processing stages (5 and 6).
    *   A `threading.Event` is used for graceful shutdown, signaling all threads to terminate cleanly.

## **Alternatives Considered**

*   **Option A: Fully Sequential Pipeline:**
    *   **Description:** Process all stages (1 through 6) in a single thread.
    *   **Rejection Reason:** This approach would fail to utilize the multi-core capabilities of the target hardware (Raspberry Pi 5). Performance profiling indicated that while fast on a development machine, the sequential execution would likely not meet the 4 Hz target on the less powerful embedded platform. The measured speedup from parallelization (1.2-1.3x) provided a necessary performance margin.

## **Consequences**

*   **Positive:**
    *   **Performance:** Achieved a significant performance increase, with benchmarks showing a 33% speedup in the parallel portion, enabling the system to exceed the 4 Hz target on development hardware (328 Hz actual) and providing confidence for Pi deployment.
    *   **Responsiveness:** The producer-consumer pattern decouples frame acquisition from processing, making the system more resilient to transient processing spikes. The GUI remains responsive by running in the main thread while processing occurs in background threads.

*   **Negative:**
    *   **Increased Complexity:** The introduction of threading, queues, and synchronization events increases the overall code complexity, making debugging and maintenance more challenging.
    *   **Synchronization Overhead:** While minimal, there is overhead associated with queueing and thread management.
    *   **Race Conditions/Deadlocks:** Requires careful implementation to avoid concurrency-related bugs. Issues such as non-atomic counters and unsynchronized configuration reloads were identified and had to be addressed.

## **References**

*   `pipeline/Documentation/ARCHITECTURE.md` (Threading Model section)
*   `pipeline/Documentation/PLAN.md` (Concurrency Model section)
*   `main.py` (`run_continuous_mode` and `process_frame` functions)
*   `pipeline/data_producer.py`
