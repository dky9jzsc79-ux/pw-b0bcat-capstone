# **ADR-003: Concurrency Architecture (LIFO)**

Date: 2025-10-24  
Deciders: Mason  
Domain: Software / Architecture  

## **Context**

The system operates in real-time with a sensor refresh rate of approximately 7.69Hz (130ms per frame). Processing a complex frame with high clutter may occasionally take longer than this interval. If we process every frame sequentially using a standard queue, latency will accumulate, causing the operator's display to lag progressively behind reality, which is a safety hazard.

## **Decision**

We will implement a **Producer-Consumer** architecture using a **LIFO (Last-In, First-Out) Queue** acting as a stack with a limited size.

## **Technical Details**

* **Threading:**  
  * **Producer Thread:** dedicated to reading serial data from the UART buffer and pushing complete frames to the stack.  
  * **Consumer Thread:** dedicated to popping frames and executing the processing pipeline.  
* **Queue Logic:** We utilize Python's queue.LifoQueue.  
  * When the Consumer is ready, it pops the *newest* available frame.  
  * If the Consumer is busy and multiple frames arrive, older frames in the stack are effectively discarded/ignored in favor of the most recent one.

## **Alternatives Considered**

* **Single Thread:** Rejected. I/O blocking would pause processing, and processing would pause I/O reading, likely leading to buffer overflows and dropped packets at the UART level.  
* **FIFO (First-In, First-Out) Queue:** Rejected. In overload conditions, the system would process old data while new data waited in line. This latency accumulation renders the system unfit for real-time teleoperation.

## **Consequences**

* **Positive:** Latency Guarantee. The operator always sees the processing results of the most current state of the world available.  
* **Positive:** Graceful Degradation. The system automatically recovers from CPU spikes by skipping frames rather than crashing or lagging.  
* **Negative:** Data Loss. Frames are deliberately dropped during high-load scenarios, meaning the system does not analyze every single sensor reading.