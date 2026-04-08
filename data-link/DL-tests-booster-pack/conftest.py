def pytest_addoption(parser):
    parser.addoption("--save-plots", action="store_true", default=False,
                     help="Save characterization plots as PNG")
