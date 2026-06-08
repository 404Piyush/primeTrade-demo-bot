"""Tests for ``bot.client`` (the Binance Futures Testnet wrapper).

Mocks the underlying ``binance.client.Client`` so we exercise the wrapper
without any network calls. Covers error translation, secret scrubbing,
order-type routing, and the OCO rollback path.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from binance.exceptions import BinanceAPIException, BinanceRequestException

from bot.client import (
    BinanceFuturesClient,
    BinanceFuturesError,
    BinanceFuturesNetworkError,
)
from bot.logging_config import scrub

# ── fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def client() -> BinanceFuturesClient:
    with patch("bot.client.Client") as MockClient:
        instance = MagicMock()
        MockClient.return_value = instance
        c = BinanceFuturesClient(api_key="test_key", api_secret="test_secret", recv_window=5000)
    c._client = instance
    return c


# ── init / credentials ──────────────────────────────────────────────────────

class TestInit:
    def test_loads_creds_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("BINANCE_API_KEY", "k")
        monkeypatch.setenv("BINANCE_API_SECRET", "s")
        with patch("bot.client.Client") as MockClient:
            BinanceFuturesClient()
        args, kwargs = MockClient.call_args
        # Client is constructed as Client(key, secret, testnet=True)
        assert args[0] == "k"
        assert args[1] == "s"
        assert kwargs.get("testnet") is True

    def test_pins_testnet_base_url(self, client: BinanceFuturesClient) -> None:
        # After BinanceFuturesClient.__init__, _client.FUTURES_URL is the testnet base
        assert "testnet.binancefuture.com" in client._client.FUTURES_URL

    def test_missing_creds_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("BINANCE_API_KEY", raising=False)
        monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
        with pytest.raises(BinanceFuturesError, match="must be set"):
            BinanceFuturesClient()


# ── ping ─────────────────────────────────────────────────────────────────────

class TestPing:
    def test_ping_success(self, client: BinanceFuturesClient) -> None:
        client._client.futures_ping.return_value = {}
        client._client.futures_time.return_value = {"serverTime": 1_700_000_000_000}
        assert client.ping() is True

    def test_ping_api_error_translates(self, client: BinanceFuturesClient) -> None:
        # BinanceAPIException(response, status_code, text) — the third arg is
        # the response text, json-parsed internally to extract code/msg.
        bad_response = MagicMock()
        bad_response.status_code = 400
        bad_response.text = "ignored (json.loads runs on the third arg)"
        client._client.futures_ping.side_effect = BinanceAPIException(
            bad_response, 400, '{"code": -1000, "msg": "boom"}',
        )
        with pytest.raises(BinanceFuturesError, match="boom"):
            client.ping()

    def test_ping_network_error_translates(self, client: BinanceFuturesClient) -> None:
        client._client.futures_ping.side_effect = ConnectionError("refused")
        with pytest.raises(BinanceFuturesNetworkError):
            client.ping()


# ── place_order routing ─────────────────────────────────────────────────────

class TestPlaceOrderRouting:
    def test_market_routes_to_futures_create_order(self, client: BinanceFuturesClient) -> None:
        client._client.futures_create_order.return_value = {
            "orderId": 1, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
            "status": "NEW", "executedQty": "0",
        }
        result = client.place_order({
            "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
            "quantity": "0.001", "price": None, "stop_price": None, "time_in_force": None,
        })
        assert result["orderId"] == 1
        client._client.futures_create_order.assert_called_once()
        client._client._request_futures_api.assert_not_called()

    def test_limit_routes_to_futures_create_order(self, client: BinanceFuturesClient) -> None:
        client._client.futures_create_order.return_value = {
            "orderId": 2, "status": "NEW", "executedQty": "0",
        }
        client.place_order({
            "symbol": "BTCUSDT", "side": "SELL", "type": "LIMIT",
            "quantity": "0.001", "price": "100000", "stop_price": None, "time_in_force": "GTC",
        })
        client._client.futures_create_order.assert_called_once()

    def test_stop_limit_routes_to_algo_endpoint(self, client: BinanceFuturesClient) -> None:
        client._client._request_futures_api.return_value = {
            "algoId": 999, "symbol": "BTCUSDT", "side": "BUY",
        }
        result = client.place_order({
            "symbol": "BTCUSDT", "side": "BUY", "type": "STOP_LIMIT",
            "quantity": "0.001", "price": "49000", "stop_price": "49500", "time_in_force": "GTC",
        })
        assert result["orderId"] == 999
        kwargs = client._client._request_futures_api.call_args.kwargs
        payload = kwargs["data"]
        assert payload["type"] == "STOP"
        assert payload["algoType"] == "CONDITIONAL"
        assert payload["triggerPrice"] == "49500"


# ── OCO pair placement ──────────────────────────────────────────────────────

class TestOcoPair:
    def test_places_two_legs(self, client: BinanceFuturesClient) -> None:
        client._client._request_futures_api.side_effect = [
            {"algoId": 1, "symbol": "BTCUSDT", "side": "SELL"},
            {"algoId": 2, "symbol": "BTCUSDT", "side": "SELL"},
        ]
        result = client.place_order({
            "symbol": "BTCUSDT", "side": "SELL", "type": "OCO",
            "quantity": "0.001", "price": None, "stop_price": None,
            "take_profit_price": "72000", "stop_loss_price": "65000", "time_in_force": None,
        })
        assert result["type"] == "OCO"
        assert len(result["pair"]) == 2
        assert client._client._request_futures_api.call_count == 2

    def test_rollback_on_leg_failure(self, client: BinanceFuturesClient) -> None:
        # TP leg succeeds, SL leg fails → SL should be cancelled
        bad_response = MagicMock()
        bad_response.status_code = 400
        bad_response.text = "ignored"
        call_count = {"n": 0}

        def fake_request(method, path, *args, **kwargs):
            call_count["n"] += 1
            if method == "delete":
                return {"code": 200, "msg": "cancelled"}
            # First POST (TP leg) succeeds, second POST (SL leg) fails
            if call_count["n"] == 1:
                return {"algoId": 1, "symbol": "BTCUSDT", "side": "SELL"}
            raise BinanceAPIException(
                bad_response, 400,
                '{"code": -2021, "msg": "Order would immediately trigger."}',
            )

        client._client._request_futures_api.side_effect = fake_request

        with pytest.raises(BinanceFuturesError, match="immediately trigger"):
            client.place_order({
                "symbol": "BTCUSDT", "side": "SELL", "type": "OCO",
                "quantity": "0.001", "price": None, "stop_price": None,
                "take_profit_price": "72000", "stop_loss_price": "65000", "time_in_force": None,
            })
        # Three calls expected: TP leg, SL leg, rollback
        assert call_count["n"] == 3
        assert client._client._request_futures_api.call_args_list[0].args[0] == "post"   # TP placement
        assert client._client._request_futures_api.call_args_list[1].args[0] == "post"   # SL placement (fails)
        assert client._client._request_futures_api.call_args_list[2].args[0] == "delete"  # rollback

    def test_single_leg_oco_is_ok(self, client: BinanceFuturesClient) -> None:
        client._client._request_futures_api.return_value = {
            "algoId": 1, "symbol": "BTCUSDT", "side": "SELL",
        }
        result = client.place_order({
            "symbol": "BTCUSDT", "side": "SELL", "type": "OCO",
            "quantity": "0.001", "price": None, "stop_price": None,
            "take_profit_price": "72000", "stop_loss_price": None, "time_in_force": None,
        })
        assert len(result["pair"]) == 1


# ── secret scrubbing ────────────────────────────────────────────────────────

class TestSecretScrubbing:
    def test_scrubs_signature(self) -> None:
        scrubbed = scrub("ORDER REQUEST signature=deadbeef123 symbol=BTCUSDT")
        assert "signature=***" in scrubbed
        assert "deadbeef" not in scrubbed

    def test_scrubs_api_key(self) -> None:
        scrubbed = scrub("headers: apiKey=ABCDEFGHIJ1234567890")
        assert "apiKey=***" in scrubbed
        assert "ABCDEFGHIJ" not in scrubbed

    def test_leaves_unrelated_text_alone(self) -> None:
        text = "ORDER REQUEST symbol=BTCUSDT price=100000"
        assert scrub(text) == text


# ── get_order (post-placement status refresh) ───────────────────────────────

class TestGetOrder:
    def test_returns_normalized_response(self, client: BinanceFuturesClient) -> None:
        client._client.futures_get_order.return_value = {
            "orderId": 1, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
            "status": "FILLED", "executedQty": "0.001", "avgPrice": "67500",
        }
        result = client.get_order("BTCUSDT", 1)
        assert result["orderId"] == 1
        assert result["status"] == "FILLED"
        assert result["executedQty"] == "0.001"
        assert result["avgPrice"] == "67500"

    def test_passes_args_to_underlying_client(self, client: BinanceFuturesClient) -> None:
        client._client.futures_get_order.return_value = {"orderId": 42, "status": "NEW"}
        client.get_order("ETHUSDT", 42)
        kwargs = client._client.futures_get_order.call_args.kwargs
        assert kwargs["symbol"] == "ETHUSDT"
        assert kwargs["orderId"] == 42

    def test_api_error_translates(self, client: BinanceFuturesClient) -> None:
        bad_response = MagicMock()
        bad_response.status_code = 400
        bad_response.text = "ignored"
        client._client.futures_get_order.side_effect = BinanceAPIException(
            bad_response, 400, '{"code": -2013, "msg": "order not found"}',
        )
        with pytest.raises(BinanceFuturesError, match="order not found"):
            client.get_order("BTCUSDT", 999)

    def test_network_error_translates(self, client: BinanceFuturesClient) -> None:
        client._client.futures_get_order.side_effect = ConnectionError("refused")
        with pytest.raises(BinanceFuturesNetworkError):
            client.get_order("BTCUSDT", 1)


# ── _normalize and _normalize_algo ───────────────────────────────────────────

class TestNormalizers:
    def test_normalize_regular_order(self) -> None:
        raw = {
            "orderId": 1, "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
            "status": "NEW", "executedQty": "0.001", "avgPrice": "67000.00",
        }
        result = BinanceFuturesClient._normalize(raw)
        assert result["orderId"] == 1
        assert result["type"] == "MARKET"
        assert result["status"] == "NEW"
        assert result["executedQty"] == "0.001"

    def test_normalize_algo_order(self) -> None:
        raw = {"algoId": 999, "symbol": "BTCUSDT", "side": "BUY", "triggerPrice": "49500"}
        result = BinanceFuturesClient._normalize_algo(raw)
        assert result["orderId"] == 999
        assert result["type"] == "STOP"
        assert result["stopPrice"] == "49500"
        assert result["status"] == "NEW"


# ── error translation ───────────────────────────────────────────────────────

class TestErrorTranslation:
    def test_api_exception_becomes_binance_futures_error(self, client: BinanceFuturesClient) -> None:
        bad_response = MagicMock()
        bad_response.status_code = 400
        bad_response.text = "ignored"
        client._client.futures_create_order.side_effect = BinanceAPIException(
            bad_response, 400, '{"code": -1003, "msg": "too many requests"}',
        )
        with pytest.raises(BinanceFuturesError, match="too many requests"):
            client.place_order({
                "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
                "quantity": "0.001", "price": None, "stop_price": None, "time_in_force": None,
            })

    def test_request_exception_becomes_network_error(self, client: BinanceFuturesClient) -> None:
        client._client.futures_create_order.side_effect = BinanceRequestException("service unavailable")
        with pytest.raises(BinanceFuturesNetworkError):
            client.place_order({
                "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
                "quantity": "0.001", "price": None, "stop_price": None, "time_in_force": None,
            })

    def test_generic_exception_becomes_network_error(self, client: BinanceFuturesClient) -> None:
        client._client.futures_create_order.side_effect = ConnectionError("refused")
        with pytest.raises(BinanceFuturesNetworkError):
            client.place_order({
                "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET",
                "quantity": "0.001", "price": None, "stop_price": None, "time_in_force": None,
            })
