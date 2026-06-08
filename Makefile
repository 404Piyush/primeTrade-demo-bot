.PHONY: help install dev test test-fast lint typecheck smoke smoke-live clean cancel-open run

PYTHON ?= python
VENV   ?= .venv
BIN    := $(VENV)/Scripts/$(PYTHON)  # Windows
ifeq ($(OS),Linux)
	BIN := $(VENV)/bin/$(PYTHON)
endif
ifeq ($(OS),Darwin)
	BIN := $(VENV)/bin/$(PYTHON)
endif

help:  ## show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

install:  ## install runtime dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN) -m pip install --upgrade pip
	$(BIN) -m pip install -r requirements.txt

dev:  ## install runtime + dev dependencies
	$(BIN) -m pip install -r requirements-dev.txt
	$(BIN) -m pip install mypy ruff

test:  ## run unit tests with coverage (must hit 85%+)
	$(BIN) -m pytest --cov=bot --cov-fail-under=85

test-fast:  ## run unit tests without coverage
	$(BIN) -m pytest

lint:  ## run ruff
	$(BIN) -m ruff check bot/ cli.py tests/

typecheck:  ## run mypy
	$(BIN) -m mypy bot/ cli.py

smoke:  ## run the live testnet smoke test (talks to testnet.binancefuture.com)
	$(BIN) scripts/smoke_test.py

smoke-live:  ## run the opt-in live testnet assertions inside the pytest suite
	PRIMEBOT_RUN_LIVE_TESTS=1 $(BIN) -m pytest tests/test_cli.py -k Live

cancel-open:  ## cancel all open regular + algo orders on the testnet
	$(BIN) scripts/cancel_open.py

run:  ## run the CLI (example: make run SYM=BTCUSDT SIDE=BUY TYPE=MARKET QTY=0.001)
	$(BIN) cli.py --symbol $(or $(SYM),BTCUSDT) --side $(or $(SIDE),BUY) --type $(or $(TYPE),MARKET) --quantity $(or $(QTY),0.001)

clean:  ## remove caches, build artifacts, and the venv
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
	rm -rf $(VENV)
	find . -name __pycache__ -type d -exec rm -rf {} +
