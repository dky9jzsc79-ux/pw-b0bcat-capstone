# **ADR-001: Data Link Protocol**

Date: 2025-10-04   
Deciders: Zach, Mason  
Domain: Communication / Firmware

## **Context**

The system requires a reliable data link to transfer processed Point Cloud Data (PCD) from the TI IWR6843LEVM DSP to the Raspberry Pi 5 host. The connection must support sufficient throughput to maintain the target refresh rate of 4Hz (250ms latency budget) while transmitting frames containing up to 500 points, each with 3 float values (x, y, z).

## **Decision**

We will use **UART over USB** at a baud rate of **921,600 bps**.

Data will be packaged in a custom binary format containing a header followed by the payload.

## **Technical Details**

* **Physical Interface:** Standard Micro-USB cable connecting the TI board's USB port to the Raspberry Pi 5\.  
* **Protocol:** 8N1 (8 data bits, No parity, 1 stop bit).  
* **Baud Rate:** 921,600 bps.  
* **Packet Structure:**

## **Alternatives Considered**

* **SPI:** Initially preferred for higher theoretical throughput. Rejected because accessing the SPI pins on the IWR6843LEVM requires the additional MMWAVEICBOOST carrier board, which was not sourced/available for this project phase.  
* **LVDS:** Rejected. The LVDS interface on the TI board is designed for streaming raw ADC data, not processed point clouds. Using it would require complex external capture hardware (FPGA/Deserializer) and would force the Raspberry Pi to perform DSP tasks it is not optimized for.

## **Consequences**

* **Positive:** Hardware simplicity; requires only a standard USB cable.  
* **Positive:** Easy debugging using standard serial terminal tools on the Pi or a laptop.  
* **Negative:** Throughput bottleneck. Transmitting a large frame (e.g., \>500 points) at \~1 Mbps consumes a significant portion (\~100ms) of the 250ms latency budget, potentially limiting the maximum point density.