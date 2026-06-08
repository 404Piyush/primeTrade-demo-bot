"""End-to-end tests for ``cli.py`` via subprocess.

These tests run the CLI in a fresh Python process and assert exit codes
plus (for error paths) that the expected error substring appears in
combined stdout+stderr. No mocking of the network layer — these tests
either run in pure-validation mode (no client init) or against the live
testnet when ``PRIMEBOT_RUN_LIVE_TESTS=1`` is set in the environment.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = REPO_ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / "python"
PYTHON = str(VENV_PYTHON if VENV_PYTHON.exists() else Path(sys.executable))
CLI = [PYTHON, str(REPO_ROOT / "cli.py")]
BASE_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PRIMEBOT_FORCE_COLOR": "0"}


def _run(args: list[str], *, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*CLI, *args],
        cwd=str(REPO_ROOT),
        env=BASE_ENV,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


# ── help and missing args ───────────────────────────────────────────────────

class TestHelp:
    def test_help_exits_zero(self) -> None:
        result = _run(["--help"])
        assert result.returncode == 0
        assert "--symbol" in result.stdout
        assert "--type" in result.stdout

    def test_no_args_enters_interactive_mode(self) -> None:
        # With no flags, the CLI should drop into interactive mode and
        # exit cleanly when stdin is closed (EOF on input() raises
        # KeyboardInterrupt, which we return as 130).
        result = _run([])
        assert "Interactive mode" in result.stdout
        assert "Cancelled" in result.stdout
        assert result.returncode == 130  # SIGINT-style exit on EOF


# ── validation paths (no testnet) ───────────────────────────────────────────

class TestValidationPaths:
    def test_missing_price_for_limit(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "BUY",
            "--type", "LIMIT", "--quantity", "0.001",
        ])
        assert result.returncode == 1
        assert "price is required" in (result.stdout + result.stderr).lower()

    def test_bad_symbol(self) -> None:
        result = _run([
            "--symbol", "BTC", "--side", "BUY",
            "--type", "MARKET", "--quantity", "0.001",
        ])
        assert result.returncode == 1
        assert "invalid symbol" in (result.stdout + result.stderr).lower()

    def test_negative_quantity(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "BUY",
            "--type", "MARKET", "--quantity", "-1",
        ])
        assert result.returncode == 1
        assert "greater than zero" in (result.stdout + result.stderr).lower()

    def test_oco_with_no_legs(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "SELL",
            "--type", "OCO", "--quantity", "0.001",
        ])
        assert result.returncode == 1
        assert "at least one" in (result.stdout + result.stderr).lower()

    def test_twap_with_bad_slices(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "BUY",
            "--type", "TWAP", "--quantity", "0.001",
            "--twap-slices", "1",
        ])
        assert result.returncode == 1
        assert "twap-slices" in (result.stdout + result.stderr).lower()

    def test_invalid_side_argparse(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "NOPE",
            "--type", "MARKET", "--quantity", "0.001",
        ])
        assert result.returncode == 2  # argparse
        assert "invalid choice" in (result.stdout + result.stderr).lower()


# ── live testnet paths (opt-in) ─────────────────────────────────────────────

LIVE_TESTS_ENABLED = os.environ.get("PRIMEBOT_RUN_LIVE_TESTS") == "1"


@pytest.mark.skipif(not LIVE_TESTS_ENABLED, reason="set PRIMEBOT_RUN_LIVE_TESTS=1 to run live testnet tests")
class TestLiveTestnet:
    def test_market_order_accepted(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "BUY",
            "--type", "MARKET", "--quantity", "0.001", "--no-ping",
        ], timeout=60)
        assert result.returncode == 0
        assert "ORDER ACCEPTED" in result.stdout

    def test_limit_order_accepted(self) -> None:
        result = _run([
            "--symbol", "BTCUSDT", "--side", "SELL",
            "--type", "LIMIT", "--quantity", "0.001",
            "--price", "100000", "--no-ping",
        ], timeout=60)
        assert result.returncode == 0
        assert "ORDER ACCEPTED" in result.stdout
