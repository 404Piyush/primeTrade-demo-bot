"""Cleanup script: cancel any open orders on the Binance Futures Testnet.

Useful for clearing a testnet account after a smoke test. Cancels both
regular and algo (stop / stop-limit) orders.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
import time
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY: str = os.getenv("BINANCE_API_KEY", "")
API_SECRET: str = os.getenv("BINANCE_API_SECRET", "")
BASE: str = "https://testnet.binancefuture.com"
CLOCK_OFFSET_MS: int = -2_180


def _signed(method: str, path: str, params: dict | None = None) -> dict | list:
    params = dict(params or {})
    params["timestamp"] = int(time.time() * 1000) + CLOCK_OFFSET_MS
    params["recvWindow"] = 5_000
    qs = urlencode(params)
    sig = hmac.new(API_SECRET.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{BASE}{path}?{qs}&signature={sig}"
    headers = {"X-MBX-APIKEY": API_KEY}
    response = requests.request(method, url, headers=headers, timeout=10)
    response.raise_for_status()
    return response.json()


def main() -> int:
    if not API_KEY or not API_SECRET:
        print("BINANCE_API_KEY / BINANCE_API_SECRET not set in .env", file=sys.stderr)
        return 1

    opens = _signed("get", "/fapi/v1/openOrders") or []
    if not isinstance(opens, list):
        opens = []
    for o in opens:
        oid = o.get("orderId")
        symbol = o.get("symbol")
        print(f"cancelling {oid} ({symbol} {o.get('side')} {o.get('type')} qty={o.get('origQty')})")
        _signed("delete", "/fapi/v1/order", {"symbol": symbol, "orderId": oid})
    print(f"cancelled {len(opens)} regular order(s)")

    algos = _signed("get", "/fapi/v1/openAlgoOrders") or []
    if isinstance(algos, dict):
        algos = algos.get("data") or algos.get("orders") or []
    for a in algos or []:
        algo_id = a.get("algoId")
        symbol = a.get("symbol")
        print(f"cancelling algo {algo_id} ({symbol} {a.get('side')} {a.get('type')})")
        _signed("delete", "/fapi/v1/algoOrder", {"symbol": symbol, "algoId": algo_id})
    print(f"cancelled {len(algos or [])} algo order(s)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
