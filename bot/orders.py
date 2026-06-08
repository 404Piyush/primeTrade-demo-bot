"""Order placement layer.

Functions in this module are the only callers of
:meth:`bot.client.BinanceFuturesClient.place_order`. They accept
already-validated payloads and return normalized result dicts.
"""

from __future__ import annotations

from typing import Any, Mapping

from bot.client import BinanceFuturesClient
from bot.logging_config import get_logger

logger = get_logger("orders")


def place_market_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity,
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
    quantity,
    price,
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
    quantity,
    price,
    stop_price,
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


def place(client: BinanceFuturesClient, normalized_order: Mapping[str, Any]) -> dict:
    """Dispatch a normalized order dict to the correct handler.

    The ``normalized_order`` shape is what :func:`bot.validators.validate_order_bundle`
    returns.
    """
    ot = normalized_order["type"]
    common = {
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
    raise ValueError(f"unsupported order type: {ot!r}")
