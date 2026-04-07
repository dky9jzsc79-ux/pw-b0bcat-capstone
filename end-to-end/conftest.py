import os, sys, pytest

# ── Project path setup ────────────────────────────────────────────────
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "spatial-intelligence"))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "data-link"))
sys.path.insert(0, PROJECT_ROOT)

# ── CLI options ───────────────────────────────────────────────────────
def pytest_addoption(parser):
    parser.addoption("--save-plots", action="store_true", default=False,
                     help="Save characterization plots as PNG")

# ── Shared fixtures ───────────────────────────────────────────────────
SAVE_PLOTS = False
PLOT_DIR = os.path.join(os.path.dirname(__file__), "plots")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")

@pytest.fixture(autouse=True, scope="session")
def _save_plots_flag(request):
    global SAVE_PLOTS
    SAVE_PLOTS = request.config.getoption("--save-plots", default=False)
    os.makedirs(RESULTS_DIR, exist_ok=True)
    if SAVE_PLOTS:
        os.makedirs(PLOT_DIR, exist_ok=True)
