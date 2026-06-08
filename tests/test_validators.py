"""Tests for ``bot.validators``.

Pure unit tests — no network, no I/O. Every validator is exercised on its
happy path and on at least one rejection path.
"""

from __future__ import annotations

import pytest

from bot.validators import (
    ValidationError,
    validate_order_bundle,
    validate_order_type,
    validate_price,
    validate_quantity,
    validate_side,
    validate_stop_price,
    validate_symbol,
    validate_time_in_force,
)


# ── validate_symbol ──────────────────────────────────────────────────────────

class TestValidateSymbol:
    def test_uppercases_lowercase(self) -> None:
        assert validate_symbol("btcusdt") == "BTCUSDT"

    def test_strips_whitespace(self) -> None:
        assert validate_symbol("  ETHUSDT  ") == "ETHUSDT"

    @pytest.mark.parametrize("good", ["BTCUSDT", "ethusdt", "SOLUSDT", "1000SHIBUSDT"])
    def test_accepts_valid(self, good: str) -> None:
        assert validate_symbol(good).isalnum()
        assert validate_symbol(good) == good.upper()

    @pytest.mark.parametrize("bad", ["", "BTC", "BTC-USDT", "BTC USDT", "BTCUSDT!" * 5, None])
    def test_rejects_invalid(self, bad: object) -> None:
        with pytest.raises(ValidationError):
            validate_symbol(bad)  # type: ignore[arg-type]


# ── validate_side ────────────────────────────────────────────────────────────

class TestValidateSide:
    @pytest.mark.parametrize("side,expected", [("BUY", "BUY"), ("SELL", "SELL"), ("buy", "BUY"), ("sell", "SELL")])
    def test_accepts_valid(self, side: str, expected: str) -> None:
        assert validate_side(side) == expected

    @pytest.mark.parametrize("bad", ["", "HOLD", "LONG", "B"])
    def test_rejects_invalid(self, bad: str) -> None:
        with pytest.raises(ValidationError):
            validate_side(bad)


# ── validate_order_type ──────────────────────────────────────────────────────

class TestValidateOrderType:
    @pytest.mark.parametrize("t,expected", [
        ("MARKET", "MARKET"),
        ("LIMIT", "LIMIT"),
        ("STOP_LIMIT", "STOP_LIMIT"),
        ("stop_limit", "STOP_LIMIT"),
        ("oco", "OCO"),
        ("twap", "TWAP"),
    ])
    def test_accepts_and_normalizes(self, t: str, expected: str) -> None:
        assert validate_order_type(t) == expected

    @pytest.mark.parametrize("bad", ["", "garbage", "OCO_TRAILING", "market-maker"])
    def test_rejects_invalid(self, bad: str) -> None:
        with pytest.raises(ValidationError):
            validate_order_type(bad)


# ── validate_quantity ────────────────────────────────────────────────────────

class TestValidateQuantity:
    @pytest.mark.parametrize("qty", [1, 0.001, "0.5", Decimal := __import__("decimal").Decimal("0.01")])
    def test_accepts_positive(self, qty: object) -> None:
        result = validate_quantity(qty)
        assert result > 0

    @pytest.mark.parametrize("qty", [0, -1, "-0.5", "abc", "", None])
    def test_rejects_invalid(self, qty: object) -> None:
        with pytest.raises(ValidationError):
            validate_quantity(qty)  # type: ignore[arg-type]


# ── validate_price ───────────────────────────────────────────────────────────

class TestValidatePrice:
    def test_required_missing_raises(self) -> None:
        with pytest.raises(ValidationError, match="required"):
            validate_price(None, required=True)

    def test_optional_missing_returns_none(self) -> None:
        assert validate_price(None, required=False) is None

    @pytest.mark.parametrize("bad", [0, -100, "abc", ""])
    def test_rejects_non_positive(self, bad: object) -> None:
        with pytest.raises(ValidationError):
            validate_price(bad, required=True)  # type: ignore[arg-type]

    @pytest.mark.parametrize("good", [100, 0.01, "1234.5"])
    def test_accepts_positive(self, good: object) -> None:
        result = validate_price(good, required=True)
        assert result is not None
        assert result > 0


# ── validate_stop_price (alias) ──────────────────────────────────────────────

class TestValidateStopPrice:
    def test_optional_none(self) -> None:
        assert validate_stop_price(None) is None

    def test_rejects_zero(self) -> None:
        with pytest.raises(ValidationError):
            validate_stop_price(0)


# ── validate_time_in_force ───────────────────────────────────────────────────

class TestValidateTimeInForce:
    def test_default_is_gtc(self) -> None:
        assert validate_time_in_force(None) == "GTC"

    @pytest.mark.parametrize("tif", ["GTC", "IOC", "FOK", "GTX", "ioc"])
    def test_accepts_known(self, tif: str) -> None:
        assert validate_time_in_force(tif).upper() in {"GTC", "IOC", "FOK", "GTX"}

    def test_rejects_unknown(self) -> None:
        with pytest.raises(ValidationError):
            validate_time_in_force("DAY")


# ── validate_order_bundle ───────────────────────────────────────────────────

class TestValidateOrderBundle:
    def test_market_bundle_minimal(self) -> None:
        bundle = validate_order_bundle(symbol="btcusdt", side="buy", order_type="market", quantity=0.001)
        assert bundle["symbol"] == "BTCUSDT"
        assert bundle["side"] == "BUY"
        assert bundle["type"] == "MARKET"
        assert bundle["price"] is None
        assert bundle["stop_price"] is None
        assert bundle["time_in_force"] is None

    def test_limit_bundle_requires_price(self) -> None:
        with pytest.raises(ValidationError, match="required"):
            validate_order_bundle(symbol="BTCUSDT", side="BUY", order_type="LIMIT", quantity=0.001)

    def test_limit_bundle_with_price(self) -> None:
        bundle = validate_order_bundle(
            symbol="BTCUSDT", side="BUY", order_type="LIMIT",
            quantity=0.001, price=50000, time_in_force="GTC",
        )
        assert bundle["price"] is not None and bundle["price"] > 0
        assert bundle["time_in_force"] == "GTC"

    def test_stop_limit_requires_both_prices(self) -> None:
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="STOP_LIMIT",
                quantity=0.001, price=49000,
            )
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="STOP_LIMIT",
                quantity=0.001, stop_price=49500,
            )

    def test_stop_limit_full(self) -> None:
        bundle = validate_order_bundle(
            symbol="BTCUSDT", side="BUY", order_type="STOP_LIMIT",
            quantity=0.001, price=49000, stop_price=49500,
        )
        assert bundle["price"] is not None
        assert bundle["stop_price"] is not None

    def test_oco_requires_at_least_one_leg(self) -> None:
        with pytest.raises(ValidationError, match="at least one"):
            validate_order_bundle(
                symbol="BTCUSDT", side="SELL", order_type="OCO", quantity=0.001,
            )

    def test_oco_with_only_tp(self) -> None:
        bundle = validate_order_bundle(
            symbol="BTCUSDT", side="SELL", order_type="OCO",
            quantity=0.001, take_profit_price=72000,
        )
        assert bundle["take_profit_price"] is not None
        assert bundle["stop_loss_price"] is None

    def test_oco_with_both_legs(self) -> None:
        bundle = validate_order_bundle(
            symbol="BTCUSDT", side="SELL", order_type="OCO",
            quantity=0.001, take_profit_price=72000, stop_loss_price=65000,
        )
        assert bundle["take_profit_price"] is not None
        assert bundle["stop_loss_price"] is not None

    def test_twap_defaults(self) -> None:
        bundle = validate_order_bundle(
            symbol="BTCUSDT", side="BUY", order_type="TWAP", quantity=0.005,
        )
        assert bundle["twap_slices"] == 5
        assert bundle["twap_interval"] == 5.0

    def test_twap_rejects_bad_slices(self) -> None:
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="TWAP",
                quantity=0.005, twap_slices=1,
            )
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="TWAP",
                quantity=0.005, twap_slices=200,
            )

    def test_twap_rejects_bad_interval(self) -> None:
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="TWAP",
                quantity=0.005, twap_interval=0.01,
            )
        with pytest.raises(ValidationError):
            validate_order_bundle(
                symbol="BTCUSDT", side="BUY", order_type="TWAP",
                quantity=0.005, twap_interval=99999,
            )
