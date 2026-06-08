"""Input validation for trading bot CLI arguments.

Every validator returns the cleaned value on success and raises
:class:`ValidationError` with a human-friendly message on failure.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Final

VALID_SIDES: Final[tuple[str, ...]] = ("BUY", "SELL")
VALID_TYPES: Final[tuple[str, ...]] = ("MARKET", "LIMIT", "STOP_LIMIT", "OCO", "TWAP")
VALID_TIME_IN_FORCE: Final[tuple[str, ...]] = ("GTC", "IOC", "FOK", "GTX")


class ValidationError(ValueError):
    """Raised when a CLI argument fails validation."""


def validate_symbol(symbol: str) -> str:
    """Symbols must be uppercase, alphanumeric, 6 to 20 characters."""
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("symbol is required")
    cleaned = symbol.strip().upper()
    if not cleaned.isalnum() or not (6 <= len(cleaned) <= 20):
        raise ValidationError(
            f"invalid symbol {symbol!r}: must be 6-20 alphanumeric chars (e.g. BTCUSDT)"
        )
    return cleaned


def validate_side(side: str) -> str:
    if not side:
        raise ValidationError("side is required")
    cleaned = side.strip().upper()
    if cleaned not in VALID_SIDES:
        raise ValidationError(
            f"invalid side {side!r}: must be one of {', '.join(VALID_SIDES)}"
        )
    return cleaned


def validate_order_type(order_type: str) -> str:
    if not order_type:
        raise ValidationError("order type is required")
    cleaned = order_type.strip().upper().replace("-", "_")
    if cleaned not in VALID_TYPES:
        raise ValidationError(
            f"invalid order type {order_type!r}: must be one of {', '.join(VALID_TYPES)}"
        )
    return cleaned


def validate_quantity(quantity: str | float | int) -> Decimal:
    if quantity is None or quantity == "":
        raise ValidationError("quantity is required")
    try:
        value = Decimal(str(quantity))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"invalid quantity {quantity!r}: must be a positive number") from exc
    if value <= 0:
        raise ValidationError(f"invalid quantity {quantity!r}: must be greater than zero")
    return value


def validate_price(price: str | float | int | None, *, required: bool) -> Decimal | None:
    if price is None or price == "":
        if required:
            raise ValidationError("price is required for LIMIT and STOP_LIMIT orders")
        return None
    try:
        value = Decimal(str(price))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"invalid price {price!r}: must be a positive number") from exc
    if value <= 0:
        raise ValidationError(f"invalid price {price!r}: must be greater than zero")
    return value


def validate_stop_price(stop_price: str | float | int | None) -> Decimal | None:
    return validate_price(stop_price, required=False)


def validate_time_in_force(tif: str | None) -> str:
    if not tif:
        return "GTC"
    cleaned = tif.strip().upper()
    if cleaned not in VALID_TIME_IN_FORCE:
        raise ValidationError(
            f"invalid time-in-force {tif!r}: must be one of {', '.join(VALID_TIME_IN_FORCE)}"
        )
    return cleaned


def validate_order_bundle(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float | int,
    price: str | float | int | None = None,
    stop_price: str | float | int | None = None,
    stop_loss_price: str | float | int | None = None,
    take_profit_price: str | float | int | None = None,
    time_in_force: str | None = "GTC",
    twap_slices: int | None = None,
    twap_interval: float | None = None,
) -> dict:
    """Validate the full order payload and return a normalized dict."""
    ot = validate_order_type(order_type)

    price_required = ot in ("LIMIT", "STOP_LIMIT")
    stop_required = ot == "STOP_LIMIT"

    if ot == "OCO":
        if stop_loss_price is None and take_profit_price is None:
            raise ValidationError(
                "OCO requires at least one of --take-profit-price or --stop-loss-price"
            )

    return {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "type": ot,
        "quantity": validate_quantity(quantity),
        "price": validate_price(price, required=price_required),
        "stop_price": validate_price(stop_price, required=stop_required) if ot == "STOP_LIMIT" else validate_price(stop_price, required=False),
        "take_profit_price": validate_price(take_profit_price, required=False),
        "stop_loss_price": validate_price(stop_loss_price, required=False) if ot == "OCO" else None,
        "time_in_force": validate_time_in_force(time_in_force) if ot not in ("MARKET", "TWAP") else None,
        "twap_slices": _validate_twap_slices(twap_slices) if ot == "TWAP" else None,
        "twap_interval": _validate_twap_interval(twap_interval) if ot == "TWAP" else None,
    }


def _validate_twap_slices(value: int | None) -> int:
    if value is None:
        return 5
    if not isinstance(value, int) or value < 2 or value > 100:
        raise ValidationError("twap-slices must be an integer between 2 and 100")
    return value


def _validate_twap_interval(value: float | None) -> float:
    if value is None:
        return 5.0
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("twap-interval must be a number of seconds") from exc
    if result < 0.1 or result > 3600:
        raise ValidationError("twap-interval must be between 0.1 and 3600 seconds")
    return result
