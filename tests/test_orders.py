"""Tests for ``bot.orders`` (the order placement layer).

Mocks :class:`bot.client.BinanceFuturesClient` so the dispatcher tests
don't need network access. The TWAP loop is exercised against a fake
client that records calls.
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest

from bot.orders import (
    _round_step,
    place,
    place_limit_order,
    place_market_order,
    place_oco_order,
    place_stop_limit_order,
    place_twap_order,
)


class FakeClient:
    """Records place_order calls; returns a canned response."""

    def __init__(self, response: dict | None = None) -> None:
        self.calls: list[dict] = []
        self.response = response or {"orderId": 1, "status": "NEW", "executedQty": "0"}

    def place_order(self, params: dict) -> dict:
        self.calls.append(params)
        if isinstance(self.response, list):
            return self.response[len(self.calls) - 1]
        return self.response


# ── place() dispatcher ───────────────────────────────────────────────────────

class TestPlaceDispatcher:
    def test_routes_market(self) -> None:
        client = FakeClient()
        order = {
            "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
            "quantity": Decimal("0.001"), "price": None, "stop_price": None,
            "take_profit_price": None, "stop_loss_price": None, "time_in_force": None,
            "twap_slices": None, "twap_interval": None,
        }
        place(client, order)
        assert client.calls == [{
            "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET", "quantity": Decimal("0.001"),
        }]

    def test_routes_limit(self) -> None:
        client = FakeClient()
        order = {
            "symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT",
            "quantity": Decimal("0.001"), "price": Decimal("100000"),
            "stop_price": None, "take_profit_price": None, "stop_loss_price": None,
            "time_in_force": "GTC", "twap_slices": None, "twap_interval": None,
        }
        place(client, order)
        assert client.calls[0]["type"] == "LIMIT"
        assert client.calls[0]["price"] == Decimal("100000")
        assert client.calls[0]["time_in_force"] == "GTC"

    def test_routes_stop_limit(self) -> None:
        client = FakeClient()
        order = {
            "symbol": "BTCUSDT", "side": "BUY", "type": "STOP_LIMIT",
            "quantity": Decimal("0.001"), "price": Decimal("49000"),
            "stop_price": Decimal("49500"), "take_profit_price": None,
            "stop_loss_price": None, "time_in_force": "GTC",
            "twap_slices": None, "twap_interval": None,
        }
        place(client, order)
        assert client.calls[0]["type"] == "STOP_LIMIT"
        assert client.calls[0]["stop_price"] == Decimal("49500")

    def test_routes_oco(self) -> None:
        client = FakeClient()
        order = {
            "symbol": "BTCUSDT", "side": "SELL", "type": "OCO",
            "quantity": Decimal("0.001"), "price": None, "stop_price": None,
            "take_profit_price": Decimal("72000"), "stop_loss_price": Decimal("65000"),
            "time_in_force": None, "twap_slices": None, "twap_interval": None,
        }
        place(client, order)
        assert client.calls[0]["type"] == "OCO"
        assert client.calls[0]["take_profit_price"] == Decimal("72000")
        assert client.calls[0]["stop_loss_price"] == Decimal("65000")

    def test_rejects_unknown_type(self) -> None:
        client = FakeClient()
        order = {
            "symbol": "BTCUSDT", "side": "BUY", "type": "GARBAGE",
            "quantity": Decimal("0.001"), "price": None, "stop_price": None,
            "take_profit_price": None, "stop_loss_price": None, "time_in_force": None,
            "twap_slices": None, "twap_interval": None,
        }
        with pytest.raises(ValueError, match="unsupported"):
            place(client, order)


# ── place_twap_order ─────────────────────────────────────────────────────────

class TestTwap:
    def test_runs_n_slices(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Patch time.sleep so the test doesn't actually wait
        monkeypatch.setattr("bot.orders.time.sleep", lambda s: None)
        client = FakeClient(response={"orderId": 1, "status": "NEW", "executedQty": "0"})
        result = place_twap_order(
            client, symbol="BTCUSDT", side="BUY",
            quantity=0.003, slices=3, interval_seconds=1.0,
        )
        assert result["slices"] == 3
        assert len(client.calls) == 3
        assert all(c["type"] == "MARKET" for c in client.calls)
        assert result["per_slice_quantity"] == "0.001"

    def test_per_slice_uses_finer_precision_for_tiny_qty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("bot.orders.time.sleep", lambda s: None)
        client = FakeClient()
        result = place_twap_order(
            client, symbol="BTCUSDT", side="BUY",
            quantity=0.001, slices=3, interval_seconds=0.1,
        )
        # 0.001/3 = 0.000333..., which rounds to 0.0003 at 4dp (not 0)
        assert float(result["per_slice_quantity"]) > 0

    def test_propagates_slice_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("bot.orders.time.sleep", lambda s: None)
        client = FakeClient()

        def failing_place_order(params: dict) -> dict:
            raise RuntimeError("simulated slice failure")

        client.place_order = failing_place_order  # type: ignore[assignment]
        with pytest.raises(RuntimeError, match="simulated"):
            place_twap_order(
                client, symbol="BTCUSDT", side="BUY",
                quantity=0.003, slices=3, interval_seconds=0.1,
            )


# ── _round_step ──────────────────────────────────────────────────────────────

class TestRoundStep:
    def test_basic(self) -> None:
        assert _round_step(0.333, 3) == "0.333"

    def test_falls_back_to_finer_precision(self) -> None:
        # 0.001/3 = 0.000333...; rounding at 3dp would give 0, so we
        # expect the function to fall back to 4dp.
        result = _round_step(0.001 / 3, 3)
        assert float(result) > 0
        assert result.startswith("0.000")

    def test_zero_input(self) -> None:
        assert _round_step(0, 3) == "0"

    def test_strips_trailing_zeros(self) -> None:
        assert _round_step(1.0, 3) == "1"
        assert _round_step(1.50, 3) == "1.5"
