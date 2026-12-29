#!/usr/bin/env bash
# Keep failures and timings of the container checks separate in the build log.
set -euo pipefail
node --version
case "${1:-}" in
    full)
        time make test
        time uv run --no-sync ruff check .
        time uv run --no-sync mypy
        ;;
    smoke)
        time make test-fast TESTS='tests/test_setup_path.py tests/test_frontend_harness.py::test_cards_production_window_and_calculation_time'
        ;;
    *) echo "Invalid container test profile" >&2; exit 2 ;;
esac
