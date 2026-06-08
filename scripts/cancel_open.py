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
PROBE_SAMPLES: int = 3
PROBE_TIMEOUT_SECONDS: float = 5.0


def _measure_clock_offset_ms() -> int:
    """Average three round-trips to ``/fapi/v1/time`` to compute local-clock skew.

    Returns 0 if the probe fails; the subsequent signed requests will then
    fall back to a small ``recvWindow`` and may return ``-1021`` if the
    skew is real.
    """
    if not API_KEY or not API_SECRET:
        return 0
    offsets: list[int] = []
    for _ in range(PROBE_SAMPLES):
        local_before = int(time.time() * 1000)
        try:
            response = requests.get(f"{BASE}/fapi/v1/time", timeout=PROBE_TIMEOUT_SECONDS)
            response.raise_for_status()
            server_time_ms = int(response.json().get("serverTime", local_before))
        except (requests.RequestException, ValueError, KeyError):
            continue
        local_after = int(time.time() * 1000)
        rtt = local_after - local_before
        offsets.append(server_time_ms - (local_before + rtt // 2))
    return sum(offsets) // len(offsets) if offsets else 0


def _signed(method: str, path: str, params: dict | None = None, *, clock_offset_ms: int = 0) -> dict | list:
    params = dict(params or {})
    params["timestamp"] = int(time.time() * 1000) + clock_offset_ms
    params["recvWindow"] = 5_000
    qs = urlencode(params)
    sig = hmac.new(API_SECRET.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{BASE}{path}?{qs}&signature={sig}"
    headers = {"X-MBX-APIKEY": API_KEY}
    response = requests.request(method, url, headers=headers, timeout=PROBE_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def main() -> int:
    if not API_KEY or not API_SECRET:
        print("BINANCE_API_KEY / BINANCE_API_SECRET not set in .env", file=sys.stderr)
        return 1

    offset = _measure_clock_offset_ms()
    print(f"clock offset: {offset} ms (averaged over {PROBE_SAMPLES} samples)")

    opens = _signed("get", "/fapi/v1/openOrders", clock_offset_ms=offset) or []
    if not isinstance(opens, list):
        opens = []
    for o in opens:
        oid = o.get("orderId")
        symbol = o.get("symbol")
        print(f"cancelling {oid} ({symbol} {o.get('side')} {o.get('type')} qty={o.get('origQty')})")
        _signed("delete", "/fapi/v1/order", {"symbol": symbol, "orderId": oid}, clock_offset_ms=offset)
    print(f"cancelled {len(opens)} regular order(s)")

    algos = _signed("get", "/fapi/v1/openAlgoOrders", clock_offset_ms=offset) or []
    if isinstance(algos, dict):
        algos = algos.get("data") or algos.get("orders") or []
    for a in algos or []:
        algo_id = a.get("algoId")
        symbol = a.get("symbol")
        print(f"cancelling algo {algo_id} ({symbol} {a.get('side')} {a.get('type')})")
        _signed("delete", "/fapi/v1/algoOrder", {"symbol": symbol, "algoId": algo_id}, clock_offset_ms=offset)
    print(f"cancelled {len(algos or [])} algo order(s)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
