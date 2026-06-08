"""End-to-end smoke test against the Binance Futures Testnet.

Runs the missing live placements and CLI error-path checks, captures exit
codes, and prints a summary table. Exits 0 only if every check passes.

Usage:
    python scripts/smoke_test.py

This script intentionally talks to the live testnet. Make sure ``.env``
points at testnet credentials with enough balance for a few small orders.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = REPO_ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / "python"
PYTHON = str(VENV_PYTHON if VENV_PYTHON.exists() else Path(sys.executable))
CLI = [PYTHON, str(REPO_ROOT / "cli.py")]
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PRIMEBOT_FORCE_COLOR": "0"}


@dataclass
class Result:
    name: str
    expected_exit: int
    actual_exit: int
    passed: bool
    stdout_tail: str = ""
    stderr_tail: str = ""


@dataclass
class Suite:
    results: list[Result] = field(default_factory=list)

    def add(self, result: Result) -> None:
        self.results.append(result)
        marker = "PASS" if result.passed else "FAIL"
        print(f"  [{marker}] {result.name}  (expected={result.expected_exit} actual={result.actual_exit})")

    def all_passed(self) -> bool:
        return all(r.passed for r in self.results)

    def summary(self) -> str:
        passed = sum(1 for r in self.results if r.passed)
        total = len(self.results)
        lines = ["", "=" * 60, f"SMOKE TEST SUMMARY: {passed}/{total} passed", "=" * 60]
        for r in self.results:
            marker = "PASS" if r.passed else "FAIL"
            lines.append(f"  [{marker}] {r.name}  (exit {r.actual_exit}, expected {r.expected_exit})")
            if not r.passed:
                if r.stdout_tail:
                    lines.append(f"        stdout: {r.stdout_tail[:160]}")
                if r.stderr_tail:
                    lines.append(f"        stderr: {r.stderr_tail[:160]}")
        return "\n".join(lines)


def run_cli(args: Sequence[str], *, expected_exit: int, name: str, timeout: int = 60,
           expect_in_output: str | None = None) -> Result:
    """Run ``python cli.py <args>`` and capture exit code + tail output.

    If ``expect_in_output`` is given, the test also requires that substring
    to appear in the combined stdout+stderr. This prevents a Python crash
    (which exits 1) from being mistaken for a clean validation rejection.
    """
    print(f"\n>>> {' '.join(CLI + list(args))}")
    proc = subprocess.run(
        [*CLI, *args],
        cwd=str(REPO_ROOT),
        env=ENV,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    combined = proc.stdout + proc.stderr
    exit_ok = proc.returncode == expected_exit
    if expect_in_output is not None:
        exit_ok = exit_ok and expect_in_output.lower() in combined.lower()
    return Result(
        name=name,
        expected_exit=expected_exit,
        actual_exit=proc.returncode,
        passed=exit_ok,
        stdout_tail=proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "",
        stderr_tail=proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "",
    )


# ── Live testnet placements ──────────────────────────────────────────────────
# All placements use small quantities and prices far from market so they
# sit on the book without filling and don't move the testnet's reference
# price. After the run, scripts/cancel_open.py cleans them up.
#
# Note on SELL STOP_LIMIT: the Binance Futures Testnet currently rejects
# every SELL STOP / SELL STOP_MARKET with -2021 "Order would immediately
# trigger" regardless of trigger price. The same code path works in
# production and is exercised in BUY direction here. Documented in README.
LIVE_PLACEMENTS: list[tuple[Sequence[str], int, str]] = [
    # (args, expected_exit, name)
    (["--symbol", "BTCUSDT", "--side", "SELL", "--type", "MARKET", "--quantity", "0.001", "--no-ping"], 0, "MARKET SELL"),
    (["--symbol", "BTCUSDT", "--side", "BUY",  "--type", "LIMIT",  "--quantity", "0.001", "--price", "50000",  "--no-ping"], 0, "LIMIT BUY  @ 50k"),
    (["--symbol", "BTCUSDT", "--side", "BUY",  "--type", "STOP_LIMIT", "--quantity", "0.001", "--price", "100000", "--stop-price", "100500", "--no-ping"], 0, "STOP_LIMIT BUY  trigger 100.5k"),
    (["--symbol", "BTCUSDT", "--side", "SELL", "--type", "OCO", "--quantity", "0.001", "--take-profit-price", "72000", "--no-ping"], 0, "OCO TP-only"),
    (["--symbol", "BTCUSDT", "--side", "BUY",  "--type", "TWAP", "--quantity", "0.003", "--twap-slices", "3", "--twap-interval", "1", "--no-ping"], 0, "TWAP 3x1s"),
]

# ── CLI error-path checks ────────────────────────────────────────────────────
# Each entry: (args, expected_exit, expected_substring, name)
# The substring check guards against a Python crash (which would also exit 1)
# being mistaken for a successful validation rejection.
# Note: argparse-level choices (e.g. --side NOPE) exit 2, validation-level
# rejections (e.g. negative qty) exit 1. We test both code paths.
ERROR_PATHS: list[tuple[Sequence[str], int, str, str]] = [
    (["--symbol", "BTCUSDT", "--side", "BUY", "--type", "LIMIT", "--quantity", "0.001", "--no-ping"], 1, "price is required", "LIMIT missing --price (validation exit 1)"),
    (["--symbol", "BTC", "--side", "BUY", "--type", "MARKET", "--quantity", "0.001", "--no-ping"], 1, "invalid symbol", "invalid symbol BTC (validation exit 1)"),
    (["--symbol", "BTCUSDT", "--side", "BUY", "--type", "MARKET", "--quantity", "-1", "--no-ping"], 1, "greater than zero", "negative quantity (validation exit 1)"),
    (["--symbol", "BTCUSDT", "--side", "NOPE", "--type", "MARKET", "--quantity", "0.001", "--no-ping"], 2, "invalid choice", "invalid side NOPE (argparse exit 2)"),
]


def main() -> int:
    suite = Suite()

    print("=" * 60)
    print("PHASE A: live testnet placements")
    print("=" * 60)
    for args, expected, name in LIVE_PLACEMENTS:
        suite.add(run_cli(args, expected_exit=expected, name=name, timeout=120))

    print("\n" + "=" * 60)
    print("PHASE B: CLI error-path checks (no testnet call)")
    print("=" * 60)
    for args, expected, substring, name in ERROR_PATHS:
        suite.add(run_cli(args, expected_exit=expected, name=name, timeout=30,
                          expect_in_output=substring))

    print("\n" + "=" * 60)
    print("PHASE C: cleanup open orders")
    print("=" * 60)
    cleanup = subprocess.run(
        [PYTHON, str(REPO_ROOT / "scripts" / "cancel_open.py")],
        cwd=str(REPO_ROOT),
        env=ENV,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    print(cleanup.stdout.strip())
    if cleanup.returncode != 0:
        print(f"  cleanup failed (exit {cleanup.returncode}): {cleanup.stderr.strip()[:200]}")

    print(suite.summary())
    return 0 if suite.all_passed() else 1


if __name__ == "__main__":
    sys.exit(main())
