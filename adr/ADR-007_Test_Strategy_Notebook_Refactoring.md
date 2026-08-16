# **ADR-007: Test Strategy and Notebook Refactoring**

**Status: Superseded by [ADR-012](ADR-012_Verification_Test_Suite.md) (2026-05-18)**

The notebook-based test strategy was replaced by a `pytest` suite under `spatial-intelligence/testing/`. No `.ipynb` files remain. See ADR-012.

Date: 2025-11-16
Deciders: Mason
Domain: Software

## **Context**

The original test artifact was a single, monolithic Jupyter notebook (`pipeline-test.ipynb`) that served multiple purposes: algorithm validation, performance checks, and visualization. This all-in-one format was not ideal for targeted, automated testing (e.g., in a CI/CD pipeline) or for creating clear, focused documentation for different audiences (developers vs. performance engineers).

## **Decision**

We decided to refactor the single test notebook into a suite of focused test artifacts, each with a distinct purpose. The original notebook was renamed to `pipeline-test-original.ipynb` for historical reference, and two new, specialized notebooks were created.

### **Technical Details**

1.  **`pipeline-test-performance.ipynb` (Performance Analysis):**
    *   **Focus:** Purely on performance metrics and data flow analysis.
    *   **Changes:** All graphical visualization cells (both Matplotlib and Open3D) were removed to create a lightweight, non-interactive script. Timers (`time.time()`) were added at the start and end of each pipeline stage to measure execution duration. Logging was added to print the size and shape of the data output from each stage.

2.  **`pipeline-test-algorithm-explanation.ipynb` (Algorithm Documentation):**
    *   **Focus:** Explaining the *how* and *why* of the core algorithms.
    *   **Changes:** High-level 3D visualizations were removed. New Markdown cells were added to provide detailed conceptual explanations of the key algorithms, such as RANSAC and DBSCAN, defining their parameters and behavior. This notebook serves as executable documentation.

## **Alternatives Considered**

*   **Option A: Maintain a Single, Monolithic Test Notebook:**
    *   **Description:** Continue using the original `pipeline-test.ipynb` for all testing and documentation purposes.
    *   **Rejection Reason:** This was implicitly rejected by the act of creating the `PIPELINE_TEST_VERSIONS.md` document. A single, heavy notebook is ill-suited for automated environments that lack a GUI, making performance testing in a CI pipeline difficult. It also forces users who only want to understand the algorithm to wade through unrelated performance and visualization code. The decision to split the notebook enables more focused and appropriate testing for different objectives.

## **Consequences**

*   **Positive:**
    *   **Focused Testing:** Enables targeted testing. The performance notebook is ideal for automated, headless execution in a CI environment to track performance regressions.
    *   **Improved Documentation:** The algorithm explanation notebook becomes a valuable piece of "living documentation," making it easier for new developers to understand the core logic of the pipeline.
    *   **Modularity:** The test suite now reflects the modular design of the pipeline itself.

*   **Negative:**
    *   **Maintenance Overhead:** Increases the number of test files that must be maintained. A change to a core pipeline stage may now require updates across multiple test notebooks to ensure they remain synchronized with the production code.

## **References**

*   `pipeline/Documentation/PIPELINE_TEST_VERSIONS.md`
*   `pipeline/Documentation/TEST_PLAN.md`
