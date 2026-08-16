#!/usr/bin/env bash
# End-to-end test runner for pw-b0bcat
# Usage:
#   ./run_tests.sh              # run all e2e tests, save plots + results
#   ./run_tests.sh latency      # run only the latency test
#   ./run_tests.sh -k "scaling" # pass arbitrary pytest args
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Activate venv if present (macOS or Pi)
for venv in "$PROJECT_ROOT/venv-mac" "$PROJECT_ROOT/venv" "$PROJECT_ROOT/.venv"; do
    if [[ -f "$venv/bin/activate" ]]; then
        source "$venv/bin/activate"
        break
    fi
done

cd "$SCRIPT_DIR"

# Default: run all tests with plots
if [[ $# -eq 0 ]]; then
    python -m pytest -v -s --save-plots
    exit $?
fi

# Shorthand names for specific tests
case "$1" in
    latency)
        shift
        python -m pytest test_e2e_latency.py -v -s --save-plots "$@"
        ;;
    accuracy)
        shift
        python -m pytest test_e2e_accuracy.py -v -s "$@"
        ;;
    accuracy-plots)
        shift
        python generators/plots/plot_e2e_accuracy.py "$@"
        ;;
    *)
        # Pass everything through to pytest
        python -m pytest -v -s --save-plots "$@"
        ;;
esac
