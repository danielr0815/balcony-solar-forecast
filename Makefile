# Balcony Solar Forecast — developer environment (thin wrapper around uv).
#
#   make install     create ./.venv from uv.lock and install the dev tooling
#                    (Home Assistant, pytest, pytest-cov,
#                    pytest-asyncio, ruff, mypy) —
#                    uv.lock is the single source of truth, also used by CI
#   make test        run the portable unit suite (HA layer included, PHACC plugin
#                    disabled — see CONTRIBUTING.md §4)
#   make test BSF_TEST_WORKERS=1  serial reference for the portable suite
#   make test-change          short local regressions inferred from the current diff
#   make test-impact          feature acceptance with contract and affected HA tests
#   make test-pr              complete local checks and timing evidence
#   make test-fast TESTS=...  check the contract and run selected pytest tests
#   make test-core   run only the pure-core tests (no Home Assistant)
#   make test-lifecycle  run the real HA lifecycle suite (Linux)
#   make lint        ruff check
#   make format      ruff check --fix   (lint autofix — `ruff format`, the
#                    formatter, is deliberately NOT used: the code is
#                    intentionally hand-formatted, see CONTRIBUTING.md §1)
#   make clean       remove the venv
#
# uv is the only bootstrap: it installs Python 3.14 itself (`.python-version`)
# and works identically on Linux, macOS, WSL and Windows. On a machine WITHOUT
# uv, run scripts/setup-env.sh (Linux/macOS/WSL) or scripts/setup-env.ps1
# (Windows) — they install uv first, then delegate to the same `uv sync`.

UV ?= uv
TESTS ?=
CONTRACT_TESTS = tests/test_spec_integrity.py tests/test_traceability.py tests/test_trace_ids.py

# The only OS-specific target left: removing the venv (cmd vs POSIX shell).
ifeq ($(OS),Windows_NT)
    RM = rmdir /s /q .venv
else
    RM = rm -rf .venv
endif

.PHONY: install test test-fast test-core test-lifecycle lint format clean

install:
	$(UV) sync --locked --group dev

test:
	$(UV) run --no-sync python -m scripts.test_timing portable pytest tests --ignore=tests/integration -p no:homeassistant

test-fast:
	$(UV) run --no-sync pytest -p no:homeassistant $(CONTRACT_TESTS) $(TESTS)

test-core:
	$(UV) run --no-sync python -m scripts.test_timing core pytest tests/core -p no:homeassistant

test-lifecycle:
	$(UV) run --no-sync python -m scripts.test_timing lifecycle pytest --confcutdir=tests/integration tests/integration -p no:homeassistant

lint:
	$(UV) run --no-sync ruff check .

format:
	$(UV) run --no-sync ruff check --fix .

clean:
	$(RM)

# Local evidence levels. Environment variables preserve spaces and pytest
# brackets without expanding selectors as shell patterns.
.PHONY: test-focus test-change test-impact test-contract test-geometry test-pr test-mutations test-benchmark test-isolation
export REQ FEATURE BASE EXPLAIN TESTS CASE GROUP JOBS

test-focus:
	$(UV) run --no-sync python -m scripts.test_impact --focus

test-change:
	$(UV) run --no-sync python -m scripts.test_impact

test-impact:
	$(UV) run --no-sync python -m scripts.test_impact --impact

test-contract:
	$(UV) run --no-sync python -m scripts.test_timing contract pytest -p no:homeassistant $(CONTRACT_TESTS)

test-geometry:
	$(UV) run --no-sync python -m scripts.test_timing geometry pytest -p no:homeassistant tests/test_geometry_campaign.py

test-pr:
	$(UV) run --no-sync python -m scripts.check_pr

test-mutations:
	$(UV) run --no-sync python -m scripts.test_impact --mutations

test-benchmark:
	$(UV) run --no-sync python -m scripts.test_benchmark

test-isolation:
	$(UV) run --no-sync python -m scripts.test_timing isolated pytest -p no:homeassistant tests/core/test_winter_intraday.py
	$(UV) run --no-sync python -m scripts.test_timing shuffled pytest -p no:homeassistant tests/core/test_winter_intraday.py tests/core/test_forecast_scenarios.py tests/core/test_measurement_regression.py tests/test_test_isolation.py
