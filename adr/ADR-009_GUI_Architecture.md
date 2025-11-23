# **ADR-009: GUI Architecture**

Date: 2025-11-16
Deciders: Mason
Domain: Software

## **Context**

The project required a graphical user interface for two primary functions: real-time 3D visualization of the hazard detection results and interactive tuning of pipeline parameters. Initial development revealed significant platform-specific issues, particularly on macOS, where GUI frameworks have strict main-thread requirements, leading to instability and crashes when using separate windows for visualization and controls.

## **Decision**

We decided to implement a single, integrated GUI that embeds the Matplotlib 3D plot directly within a Tkinter window. This unified interface runs on the application's main thread, while the continuous pipeline processing is executed in a background worker thread.

### **Technical Details**

*   **Embedding Matplotlib in Tkinter:** The core of the solution is the use of `matplotlib.backends.backend_tkagg.FigureCanvasTkAgg` to render the Matplotlib 3D scatter plot onto a Tkinter canvas widget.
*   **Unified Window:** A single Tkinter window is laid out with a split-pane view: the embedded Matplotlib plot on one side, and the parameter control sliders and hazard summary on the other.
*   **Threading Model:** To ensure GUI responsiveness and stability, the architecture was designed as follows:
    *   The **Main Thread** is exclusively responsible for running the Tkinter event loop and updating the GUI.
    *   A **Consumer Thread** runs the entire data processing pipeline in the background.
    *   A thread-safe `render_queue` is used to pass processed frame data from the consumer thread to the main GUI thread for visualization.
    *   The GUI polls this queue at a regular interval (e.g., 100ms) to check for new data and redraw the plot.

## **Alternatives Considered**

*   **Option A: Separate Visualization and Control Windows:**
    *   **Description:** The initial Phase 2 approach was to launch the 3D visualization in a standalone Matplotlib window and the parameter controls in a separate Tkinter window.
    *   **Rejection Reason:** This was explicitly rejected due to unresolved framework conflicts on macOS. The `IMPLEMENTATION_LOG.md` notes: "GUI crash on macOS with error 'NSWindow should only be instantiated on the main thread!'". Running two separate GUI event loops sequentially or in parallel proved unstable. This approach also provided a disjointed user experience, requiring the operator to switch between windows. The integrated GUI (Phase 2.5) was created specifically to solve this problem.

## **Consequences**

*   **Positive:**
    *   **Platform Stability:** Resolves the macOS main-thread execution conflict, resulting in a stable application on all target platforms.
    *   **Improved User Experience:** Provides a seamless, single-window interface where operators can simultaneously view 3D results and adjust parameters.
    *   **Decoupled Architecture:** The use of a background worker thread for processing prevents the GUI from freezing during intensive pipeline calculations, ensuring a responsive interface.

*   **Negative:**
    *   **Increased Code Complexity:** The integrated GUI module (`streaming_gui.py`) is more complex than the separate components, as it must manage the Matplotlib canvas lifecycle, thread-safe data polling, and efficient redrawing within the Tkinter event loop.
    *   **Framework Dependency:** Tightly couples the interface to the `backend_tkagg` backend of Matplotlib.

## **References**

*   `pipeline/Documentation/IMPLEMENTATION_LOG.md` (Phase 2, 2.5, and 3.5 Results)
*   `pipeline/Documentation/ARCHITECTURE.md` (Interface Components and Threading Model sections)
*   `interface/integrated_gui.py`
*   `interface/streaming_gui.py`
