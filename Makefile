# Makefile for Sam's Club Pictogram Crosswalk report generator
# Matches instructions in README.md. Uses 'uv' for high-performance virtual environments.

.PHONY: install install-dev report open test lint format clean

# Walmart internal artifactory index for secure, compliant pip installs.
INDEX_URL := https://pypi.ci.artifacts.walmart.com/artifactory/api/pypi/external-pypi/simple
ALLOW_HOST := pypi.ci.artifacts.walmart.com

VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
PYTEST := $(VENV)/bin/pytest
RUFF := $(VENV)/bin/ruff

# Detect if 'uv' is available on the system
UV_BIN := $(shell command -v uv 2> /dev/null)

install:
	@if [ -z "$(UV_BIN)" ]; then \
		echo "uv not found, using python3 -m venv..."; \
		python3 -m venv $(VENV); \
		$(PIP) install --upgrade pip; \
		$(PIP) install -r requirements.txt --index-url $(INDEX_URL) --allow-insecure-host $(ALLOW_HOST); \
	else \
		echo "Creating virtual environment via uv..."; \
		uv venv $(VENV); \
		uv pip install -r requirements.txt --index-url $(INDEX_URL) --allow-insecure-host $(ALLOW_HOST); \
	fi
	@echo "Installation complete. Run 'make open' to build and view the report."

install-dev: install
	@if [ -z "$(UV_BIN)" ]; then \
		$(PIP) install -r requirements-dev.txt --index-url $(INDEX_URL) --allow-insecure-host $(ALLOW_HOST); \
	else \
		uv pip install -r requirements-dev.txt --index-url $(INDEX_URL) --allow-insecure-host $(ALLOW_HOST); \
	fi
	@echo "Developer tools installed (pytest, ruff)."

report:
	@if [ ! -f $(PYTHON) ]; then \
		echo "Virtual environment not found. Please run 'make install' first."; \
		exit 1; \
	fi
	$(PYTHON) -m crosswalk --no-open

open:
	@if [ ! -f $(PYTHON) ]; then \
		echo "Virtual environment not found. Please run 'make install' first."; \
		exit 1; \
	fi
	$(PYTHON) -m crosswalk

test:
	@if [ ! -f $(PYTEST) ]; then \
		echo "pytest not found. Please run 'make install-dev' first."; \
		exit 1; \
	fi
	$(PYTEST)

lint:
	@if [ ! -f $(RUFF) ]; then \
		echo "ruff not found. Please run 'make install-dev' first."; \
		exit 1; \
	fi
	$(RUFF) check .

format:
	@if [ ! -f $(RUFF) ]; then \
		echo "ruff not found. Please run 'make install-dev' first."; \
		exit 1; \
	fi
	$(RUFF) format .

clean:
	rm -rf $(VENV)
	rm -rf reports/crosswalk.html
	rm -rf reports/index.html
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
