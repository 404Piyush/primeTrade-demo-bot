"""Binance Futures Testnet client wrapper.

A thin layer over :mod:`binance.client` that:

* loads credentials from environment / ``.env``,
* pins the futures testnet base URL,
* exposes a single :meth:`BinanceFuturesClient.place_order` entry point that
  the order layer calls.
"""

from __future__ import annotations

import os
import time
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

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
        self._clock_offset_ms = self._compute_clock_offset()
        self._client.timestamp_offset = self._clock_offset_ms
        logger.info(
            "Initialized Binance Futures Testnet client (recv_window=%dms, clock_offset=%dms)",
            recv_window, self._clock_offset_ms,
        )

    def _compute_clock_offset(self) -> int:
        """Average the round-trip time to the server and apply the offset.

        python-binance signs requests with ``time.time() * 1000 + timestamp_offset``,
        so we measure the local-vs-server skew and feed it back in.
        """
        offsets: list[int] = []
        for _ in range(3):
            local_before = int(time.time() * 1000)
            try:
                server_time_ms = self._client.get_server_time()["serverTime"]
            except (BinanceAPIException, BinanceRequestException) as exc:
                logger.warning("Could not fetch server time for offset: %s", exc)
                return 0
            local_after = int(time.time() * 1000)
            rtt = local_after - local_before
            estimated_local_at_request = local_before + rtt // 2
            offsets.append(server_time_ms - estimated_local_at_request)
        return sum(offsets) // len(offsets)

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

    def get_order(self, symbol: str, order_id: int) -> dict:
        """Fetch the current state of a single order.

        Returns a normalized dict in the same shape as :meth:`place_order`.
        Used after submission to pick up a fill that the matcher landed
        after the initial response.
        """
        logger.info("ORDER GET  symbol=%s orderId=%s", symbol, order_id)
        try:
            raw = self._client.futures_get_order(symbol=symbol, orderId=order_id)
        except BinanceAPIException as exc:
            logger.error("ORDER GET rejected: code=%s msg=%s", exc.code, exc.message)
            raise BinanceFuturesError(f"binance api error [{exc.code}]: {exc.message}") from exc
        except BinanceRequestException as exc:
            logger.error("ORDER GET network: %s", exc)
            raise BinanceFuturesNetworkError(f"binance request error: {exc}") from exc
        except Exception as exc:
            logger.error("ORDER GET unexpected: %s", exc, exc_info=True)
            raise BinanceFuturesNetworkError(f"unexpected error: {exc}") from exc

        logger.info("ORDER GET  orderId=%s status=%s executedQty=%s avgPrice=%s",
                    raw.get("orderId"), raw.get("status"),
                    raw.get("executedQty"), raw.get("avgPrice"))
        return self._normalize(raw)

    def place_order(self, params: Mapping[str, Any]) -> dict:
        """Submit an order to the appropriate Binance Futures Testnet endpoint.

        MARKET and LIMIT orders go to ``/fapi/v1/order``; STOP and STOP_LIMIT
        orders go to ``/fapi/v1/algoOrder`` because Binance moved conditional
        orders there in 2024. OCO is implemented as a paired TAKE_PROFIT_MARKET
        + STOP_MARKET (the testnet does not expose ``/fapi/v1/orderList/oto``).
        TWAP is handled in :mod:`bot.orders` as a client-side loop and never
        reaches this dispatcher.

        ``params`` is the validated payload from :mod:`bot.validators`.
        Returns a normalized dict of the order response.

        Raises:
            BinanceFuturesError: API rejected the order.
            BinanceFuturesNetworkError: transport failure.
        """
        ot = params["type"]
        if ot == "STOP_LIMIT":
            return self._place_algo_order(params)
        if ot == "OCO":
            return self._place_oco_pair(params)
        return self._place_regular_order(params)

    def _place_regular_order(self, params: Mapping[str, Any]) -> dict:
        payload: dict[str, Any] = {
            "symbol": params["symbol"],
            "side": params["side"],
            "type": self._wire_type(params["type"]),
            "quantity": self._fmt(params["quantity"]),
        }
        if params.get("price") is not None:
            payload["price"] = self._fmt(params["price"])
        if params.get("time_in_force") is not None:
            payload["timeInForce"] = params["time_in_force"]
        payload["recvWindow"] = self.recv_window

        logger.info("ORDER REQUEST  %s", payload)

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

    def _place_algo_order(self, params: Mapping[str, Any]) -> dict:
        payload: dict[str, Any] = {
            "algoType": "CONDITIONAL",
            "symbol": params["symbol"],
            "side": params["side"],
            "type": "STOP",
            "quantity": self._fmt(params["quantity"]),
            "price": self._fmt(params["price"]),
            "triggerPrice": self._fmt(params["stop_price"]),
            "timeInForce": params.get("time_in_force") or "GTC",
            "recvWindow": self.recv_window,
        }
        logger.info("ORDER REQUEST  %s", payload)

        try:
            response = self._client._request_futures_api(
                "post", "algoOrder", signed=True, data=payload,
            )
        except BinanceAPIException as exc:
            logger.error("ORDER REJECTED  code=%s msg=%s", exc.code, exc.message)
            raise BinanceFuturesError(f"binance api error [{exc.code}]: {exc.message}") from exc
        except BinanceRequestException as exc:
            logger.error("ORDER NETWORK   %s", exc)
            raise BinanceFuturesNetworkError(f"binance request error: {exc}") from exc
        except Exception as exc:
            logger.error("ORDER UNEXPECTED %s", exc, exc_info=True)
            raise BinanceFuturesNetworkError(f"unexpected error: {exc}") from exc

        algo_id = response.get("algoId") or response.get("orderId")
        logger.info("ORDER RESPONSE  algoId=%s status=%s",
                    algo_id, response.get("status") or "NEW")
        return self._normalize_algo(response)

    def _place_oco_pair(self, params: Mapping[str, Any]) -> dict:
        """Place a take-profit and a stop-loss as two algo orders.

        Atomicity: if any leg is rejected by the API, the legs that were
        already placed are cancelled before the error is raised, so a
        partial OCO never sits on the book.

        Returns a normalized ``{"type": "OCO", "pair": [...]}`` response
        that the CLI can render as a table.
        """
        tp = params.get("take_profit_price")
        sl = params.get("stop_loss_price")
        pair: list[dict] = []
        try:
            for leg_type, trigger in (("TAKE_PROFIT_MARKET", tp), ("STOP_MARKET", sl)):
                if trigger is None:
                    continue
                payload: dict[str, Any] = {
                    "algoType": "CONDITIONAL",
                    "symbol": params["symbol"],
                    "side": params["side"],
                    "type": leg_type,
                    "quantity": self._fmt(params["quantity"]),
                    "triggerPrice": self._fmt(trigger),
                    "recvWindow": self.recv_window,
                }
                logger.info("ORDER REQUEST (OCO leg %s)  %s", leg_type, payload)
                try:
                    response = self._client._request_futures_api(
                        "post", "algoOrder", signed=True, data=payload,
                    )
                except BinanceAPIException as exc:
                    logger.error("OCO LEG REJECTED (%s)  code=%s msg=%s",
                                 leg_type, exc.code, exc.message)
                    raise BinanceFuturesError(
                        f"binance api error [{exc.code}] on {leg_type}: {exc.message}"
                    ) from exc
                except BinanceRequestException as exc:
                    logger.error("OCO LEG NETWORK (%s)  %s", leg_type, exc)
                    raise BinanceFuturesNetworkError(f"binance request error: {exc}") from exc
                pair.append(self._normalize_algo(response, type_override=leg_type))
        except Exception:
            self._cancel_pair(pair)
            raise

        if not pair:
            raise BinanceFuturesError("OCO must have at least one of TP or SL price")

        logger.info("ORDER RESPONSE  OCO pair placed: %d leg(s)", len(pair))
        return {
            "type": "OCO",
            "symbol": params["symbol"],
            "side": params["side"],
            "quantity": self._fmt(params["quantity"]),
            "take_profit_price": self._fmt(tp) if tp is not None else None,
            "stop_loss_price": self._fmt(sl) if sl is not None else None,
            "pair": pair,
            "status": "NEW",
        }

    def _cancel_pair(self, pair: list[dict]) -> None:
        """Best-effort cancel of OCO legs placed so far, on failure."""
        for leg in pair:
            algo_id = leg.get("orderId")
            symbol = leg.get("symbol")
            if algo_id is None or symbol is None:
                continue
            try:
                self._client._request_futures_api(
                    "delete", "algoOrder", signed=True,
                    data={"symbol": symbol, "algoId": algo_id},
                )
                logger.warning("OCO rollback: cancelled leg %s (%s)", algo_id, leg.get("type"))
            except Exception as exc:
                logger.error("OCO rollback failed for leg %s: %s", algo_id, exc)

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

    @staticmethod
    def _normalize_algo(raw: Mapping[str, Any], *, type_override: str | None = None) -> dict:
        return {
            "orderId": raw.get("algoId"),
            "symbol": raw.get("symbol"),
            "side": raw.get("side"),
            "type": type_override or "STOP",
            "status": raw.get("status") or "NEW",
            "executedQty": raw.get("executedQty", "0"),
            "avgPrice": raw.get("avgPrice", "0"),
            "price": raw.get("price"),
            "stopPrice": raw.get("triggerPrice"),
            "timeInForce": raw.get("timeInForce"),
            "origQty": raw.get("quantity"),
            "updateTime": raw.get("updateTime") or raw.get("activateTime"),
            "raw": dict(raw),
        }
