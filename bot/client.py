"""Binance Futures Testnet client wrapper.

A thin layer over :mod:`binance.client` that:

* loads credentials from environment / ``.env``,
* pins the futures testnet base URL,
* exposes a single :meth:`BinanceFuturesClient.place_order` entry point that
  the order layer calls.
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any, Mapping

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException
from dotenv import load_dotenv

from bot.logging_config import get_logger

load_dotenv()

TESTNET_FUTURES_BASE_URL: str = "https://testnet.binancefuture.com"
RECV_WINDOW_DEFAULT: int = 5_000

logger = get_logger("client")


class BinanceFuturesError(RuntimeError):
    """Raised when the Binance Futures Testnet returns a non-success response."""


class BinanceFuturesNetworkError(ConnectionError):
    """Raised on transport-level failures (timeout, DNS, refused, etc.)."""


class BinanceFuturesClient:
    """Wrapper around :class:`binance.client.Client` for USDT-M futures testnet."""

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        *,
        recv_window: int = RECV_WINDOW_DEFAULT,
    ) -> None:
        self.api_key = api_key or os.getenv("BINANCE_API_KEY", "").strip()
        self.api_secret = api_secret or os.getenv("BINANCE_API_SECRET", "").strip()
        if not self.api_key or not self.api_secret:
            raise BinanceFuturesError(
                "BINANCE_API_KEY and BINANCE_API_SECRET must be set "
                "(see .env.example for the template)."
            )

        self.recv_window = recv_window
        self._client = Client(self.api_key, self.api_secret, testnet=True)
        self._client.FUTURES_URL = TESTNET_FUTURES_BASE_URL
        logger.info("Initialized Binance Futures Testnet client (recv_window=%dms)", recv_window)

    def ping(self) -> bool:
        """Return True if the testnet is reachable and the clock is sane."""
        try:
            self._client.futures_ping()
            server_time = self._client.futures_time()
        except (BinanceAPIException, BinanceRequestException) as exc:
            logger.error("Testnet ping failed: %s", exc)
            raise BinanceFuturesError(f"testnet ping failed: {exc}") from exc
        except Exception as exc:  # network-level
            logger.error("Testnet ping network error: %s", exc)
            raise BinanceFuturesNetworkError(f"testnet unreachable: {exc}") from exc
        logger.debug("Testnet server time: %s", server_time)
        return True

    def place_order(self, params: Mapping[str, Any]) -> dict:
        """Submit an order to ``/fapi/v1/order``.

        ``params`` is the validated payload from :mod:`bot.validators`.
        Returns a normalized dict of the order response.

        Raises:
            BinanceFuturesError: API rejected the order.
            BinanceFuturesNetworkError: transport failure.
        """
        payload: dict[str, Any] = {
            "symbol": params["symbol"],
            "side": params["side"],
            "type": self._wire_type(params["type"]),
            "quantity": self._fmt(params["quantity"]),
        }
        if params.get("price") is not None:
            payload["price"] = self._fmt(params["price"])
        if params.get("stop_price") is not None:
            payload["stopPrice"] = self._fmt(params["stop_price"])
        if params.get("time_in_force") is not None:
            payload["timeInForce"] = params["time_in_force"]
        payload["recvWindow"] = self.recv_window
        payload["timestamp"] = self._client.get_server_time()["serverTime"]

        logger.info("ORDER REQUEST  %s", {k: v for k, v in payload.items() if k != "timestamp"})

        try:
            response = self._client.futures_create_order(**payload)
        except BinanceAPIException as exc:
            logger.error("ORDER REJECTED  code=%s msg=%s", exc.code, exc.message)
            raise BinanceFuturesError(f"binance api error [{exc.code}]: {exc.message}") from exc
        except BinanceRequestException as exc:
            logger.error("ORDER NETWORK   %s", exc)
            raise BinanceFuturesNetworkError(f"binance request error: {exc}") from exc
        except Exception as exc:
            logger.error("ORDER UNEXPECTED %s", exc, exc_info=True)
            raise BinanceFuturesNetworkError(f"unexpected error: {exc}") from exc

        logger.info("ORDER RESPONSE  orderId=%s status=%s executedQty=%s avgPrice=%s",
                    response.get("orderId"),
                    response.get("status"),
                    response.get("executedQty"),
                    response.get("avgPrice"))
        return self._normalize(response)

    @staticmethod
    def _wire_type(internal_type: str) -> str:
        return {
            "MARKET": "MARKET",
            "LIMIT": "LIMIT",
            "STOP_LIMIT": "STOP",
        }[internal_type]

    @staticmethod
    def _fmt(value: Any) -> str:
        if isinstance(value, Decimal):
            return format(value.normalize(), "f")
        return str(value)

    @staticmethod
    def _normalize(raw: Mapping[str, Any]) -> dict:
        return {
            "orderId": raw.get("orderId"),
            "symbol": raw.get("symbol"),
            "side": raw.get("side"),
            "type": raw.get("type"),
            "status": raw.get("status"),
            "executedQty": raw.get("executedQty", "0"),
            "avgPrice": raw.get("avgPrice", "0"),
            "price": raw.get("price"),
            "stopPrice": raw.get("stopPrice"),
            "timeInForce": raw.get("timeInForce"),
            "origQty": raw.get("origQty"),
            "cumQuote": raw.get("cumQuote"),
            "updateTime": raw.get("updateTime"),
            "raw": dict(raw),
        }
