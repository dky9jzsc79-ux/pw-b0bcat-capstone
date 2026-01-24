# **ADR-010: Refactoring Main Entry Point for Clean Architecture**

Date: 2025-11-22  
Deciders: Mason
Domain: Software Architecture

## **Context**

As the project evolved through multiple phases (Sequential, Interface, Threading), the `main.py` file accumulated responsibilities. It was handling:
1.  Command-line argument parsing.
2.  Core pipeline orchestration logic (`process_frame`).
3.  Complex threading and queue management for continuous mode.
4.  GUI initialization and event loop management.
5.  Legacy code paths for different development phases.

This "God Object" pattern made the codebase difficult to maintain, navigate, and test. It also complicated the deployment strategy, as the Raspberry Pi requires a streamlined, headless execution mode distinct from the Mac development environment.

## **Decision**

We decided to refactor the application entry point to follow **Clean Architecture** principles, separating the Command Line Interface (CLI) from the Business Logic and Execution Runners.

The refactoring splits `main.py` into three distinct components:

1.  **`main.py` (CLI Entry Point):**
    *   Sole responsibility: Parse arguments and dispatch execution.
    *   Contains no business logic or complex loops.
    *   Imports and calls functions from the `pipeline` package.

2.  **`pipeline/manager.py` (Orchestrator):**
    *   Contains `process_frame()`.
    *   Responsible for coordinating the 6-stage pipeline for a single frame.
    *   Handles the logic of sequential vs. parallel execution for stages 3 & 4.

3.  **`pipeline/runners.py` (Execution Runners):**
    *   Contains `run_continuous_mode()` and `run_continuous_mode_with_gui()`.
    *   Responsible for the "outer loop" of the application (Producer/Consumer patterns).
    *   Handles environment-specific setup (e.g., initializing queues, launching GUI threads).

## **Technical Details**

*   **`pipeline/manager.py`**: Now serves as the primary API for running the algorithm. It is pure Python and independent of the UI framework.
*   **`pipeline/runners.py`**: Encapsulates the complexity of threading and UI integration. This allows us to easily add new runners (e.g., a `run_headless_pi_mode`) without modifying the core logic.
*   **Historical Cleanup**: Removed "Phase 1/2/3" comments from the code to reflect the current production readiness state.

## **Alternatives Considered**

*   **Status Quo (Monolithic `main.py`):** Rejected. The file was becoming unmanageable (~600 lines) and prone to regression bugs when modifying specific modes.
*   **Split by Phase (`main_v1.py`, `main_v2.py`):** Rejected. This leads to code duplication and confusion about the "source of truth" for the pipeline logic.
*   **Separate `deploy.py` and `debug.py`:** Rejected. While valid, we preferred a single entry point (`main.py`) that adapts behavior via flags (`--continuous`, `--gui`) to maintain a consistent developer experience.

## **Consequences**

*   **Positive:** **Separation of Concerns**: The CLI, Logic, and UI/Threading code are now decoupled.
*   **Positive:** **Testability**: `process_frame` can be imported and tested in isolation without mocking CLI arguments.
*   **Positive:** **Deployability**: The Raspberry Pi can import `run_continuous_mode` directly, avoiding overhead from unused GUI libraries.
*   **Negative:** **File Count**: Increased the number of files in the `pipeline/` directory, requiring developers to navigate multiple files to trace the full execution path.
