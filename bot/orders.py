"""Order placement layer.

Functions in this module are the only callers of
:meth:`bot.client.BinanceFuturesClient.place_order`. They accept
already-validated payloads and return normalized result dicts.

Supported types:
* ``MARKET``      — fill at the current market price
* ``LIMIT``       — rest on the book at a fixed price
* ``STOP_LIMIT``  — trigger at ``stop_price``, then become a LIMIT at ``price``
* ``OCO``         — paired take-profit + stop-loss algo orders
* ``TWAP``        — slice a MARKET order into N timed pieces
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from bot.client import BinanceFuturesClient
from bot.logging_config import get_logger

logger = get_logger("orders")

QuantityLike = str | int | float | Any  # Decimal/str/float are all accepted


def place_market_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: QuantityLike,
) -> dict:
    """Place a MARKET order on the futures testnet."""
    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": "MARKET",
        "quantity": quantity,
    }
    logger.info("Placing MARKET %s %s qty=%s", side, symbol, quantity)
    return client.place_order(payload)


def place_limit_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: QuantityLike,
    price: QuantityLike,
    time_in_force: str = "GTC",
) -> dict:
    """Place a LIMIT order on the futures testnet."""
    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": "LIMIT",
        "quantity": quantity,
        "price": price,
        "time_in_force": time_in_force,
    }
    logger.info("Placing LIMIT %s %s qty=%s @ %s (%s)", side, symbol, quantity, price, time_in_force)
    return client.place_order(payload)


def place_stop_limit_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: QuantityLike,
    price: QuantityLike,
    stop_price: QuantityLike,
    time_in_force: str = "GTC",
) -> dict:
    """Place a STOP (a.k.a. stop-limit) order on the futures testnet.

    The order sits idle until the market price crosses ``stop_price``;
    it then becomes a LIMIT order at ``price``.
    """
    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": "STOP_LIMIT",
        "quantity": quantity,
        "price": price,
        "stop_price": stop_price,
        "time_in_force": time_in_force,
    }
    logger.info("Placing STOP_LIMIT %s %s qty=%s trigger=%s limit=%s (%s)",
                side, symbol, quantity, stop_price, price, time_in_force)
    return client.place_order(payload)


def place_oco_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: QuantityLike,
    take_profit_price: QuantityLike | None = None,
    stop_loss_price: QuantityLike | None = None,
) -> dict:
    """Place a paired take-profit / stop-loss (OCO) as two algo orders.

    The Binance Futures Testnet does not currently expose a native
    ``/fapi/v1/orderList/oto`` endpoint, so an OCO is implemented as a
    pair of independent algo orders (one ``TAKE_PROFIT_MARKET`` and one
    ``STOP_MARKET``) placed in a single round trip. The application is
    responsible for cancelling the loser when one fills.

    Returns a dict with both order IDs and a ``pair`` flag.
    """
    payload: dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": "OCO",
        "quantity": quantity,
        "take_profit_price": take_profit_price,
        "stop_loss_price": stop_loss_price,
    }
    logger.info(
        "Placing OCO %s %s qty=%s tp=%s sl=%s",
        side, symbol, quantity, take_profit_price, stop_loss_price,
    )
    return client.place_order(payload)


def place_twap_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: QuantityLike,
    slices: int = 5,
    interval_seconds: float = 5.0,
) -> dict:
    """Slice a MARKET order into N pieces spaced by ``interval_seconds``.

    The function blocks until all slices have been placed. It is intended
    to be run with a small slice count (≤ 10) and a short interval for
    interactive CLI use. The per-slice quantity equals ``quantity / slices``
    rounded down to the exchange's step size; overshoot is ignored.

    Returns a dict containing the per-slice responses and a summary.
    """
    total = float(quantity)
    per_slice_raw = total / slices
    per_slice = _round_step(per_slice_raw, 3)
    logger.info(
        "Placing TWAP %s %s total_qty=%s slices=%d interval=%.2fs per_slice=%s",
        side, symbol, total, slices, interval_seconds, per_slice,
    )

    responses: list[dict] = []
    for i in range(slices):
        if i > 0:
            time.sleep(interval_seconds)
        logger.info("TWAP slice %d/%d", i + 1, slices)
        try:
            response = place_market_order(
                client, symbol=symbol, side=side, quantity=per_slice,
            )
            responses.append(response)
        except Exception as exc:
            logger.error("TWAP slice %d/%d failed: %s", i + 1, slices, exc)
            responses.append({"error": str(exc), "slice": i + 1})
            raise

    return {
        "type": "TWAP",
        "symbol": symbol,
        "side": side,
        "total_quantity": total,
        "slices": slices,
        "interval_seconds": interval_seconds,
        "per_slice_quantity": per_slice,
        "responses": responses,
    }


def _round_step(value: float, precision: int) -> str:
    """Round a quantity to a fixed decimal precision, returned as a string.

    Tries coarser precisions first (3) and falls back to finer ones (up to 8)
    so TWAP slices don't collapse to zero for small quantities divided by
    large slice counts.
    """
    for p in (precision, 4, 5, 6, 7, 8):
        quant = 10 ** p
        rounded = f"{int(value * quant) / quant:.{p}f}".rstrip("0").rstrip(".") or "0"
        try:
            if float(rounded) > 0:
                return rounded
        except ValueError:
            continue
    return "0"


def place(client: BinanceFuturesClient, normalized_order: Mapping[str, Any]) -> dict:
    """Dispatch a normalized order dict to the correct handler.

    The ``normalized_order`` shape is what :func:`bot.validators.validate_order_bundle`
    returns.
    """
    ot = normalized_order["type"]
    common: dict[str, Any] = {
        "symbol": normalized_order["symbol"],
        "side": normalized_order["side"],
        "quantity": normalized_order["quantity"],
    }
    if ot == "MARKET":
        return place_market_order(client, **common)
    if ot == "LIMIT":
        return place_limit_order(
            client,
            price=normalized_order["price"],
            time_in_force=normalized_order["time_in_force"],
            **common,
        )
    if ot == "STOP_LIMIT":
        return place_stop_limit_order(
            client,
            price=normalized_order["price"],
            stop_price=normalized_order["stop_price"],
            time_in_force=normalized_order["time_in_force"],
            **common,
        )
    if ot == "OCO":
        return place_oco_order(
            client,
            take_profit_price=normalized_order.get("take_profit_price"),
            stop_loss_price=normalized_order.get("stop_loss_price"),
            **common,
        )
    if ot == "TWAP":
        return place_twap_order(
            client,
            slices=normalized_order["twap_slices"],
            interval_seconds=normalized_order["twap_interval"],
            **common,
        )
    raise ValueError(f"unsupported order type: {ot!r}")
