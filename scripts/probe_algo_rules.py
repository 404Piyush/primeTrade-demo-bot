"""Probe Binance Futures Testnet to figure out the trigger-price rules
for algo orders. We try a few combinations and report what the testnet
accepts vs rejects."""
import hashlib
import hmac
import os
import time
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

load_dotenv()
KEY = os.getenv("BINANCE_API_KEY", "")
SEC = os.getenv("BINANCE_API_SECRET", "")
BASE = "https://testnet.binancefuture.com"
OFFSET = -2180


def call(payload):
    payload = {**payload, "timestamp": int(time.time() * 1000) + OFFSET, "recvWindow": 5000}
    qs = urlencode(payload)
    sig = hmac.new(SEC.encode(), qs.encode(), hashlib.sha256).hexdigest()
    url = f"{BASE}/fapi/v1/algoOrder?{qs}&signature={sig}"
    r = requests.post(url, headers={"X-MBX-APIKEY": KEY}, timeout=10)
    return r.status_code, r.text[:200]


cases = [
    # SELL legs around market ~67k
    ("SELL STOP_MARKET  trigger=72000  closePos=T",  {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "72000", "closePosition": "true"}),
    ("SELL STOP_MARKET  trigger=65000  closePos=T",  {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "65000", "closePosition": "true"}),
    ("SELL STOP_MARKET  trigger=72000  working=CONTRACT_PRICE",  {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "72000", "workingType": "CONTRACT_PRICE"}),
    ("SELL STOP_MARKET  trigger=65000  working=MARK_PRICE",     {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "65000", "workingType": "MARK_PRICE"}),
    ("BUY STOP_MARKET   trigger=65000",                          {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "BUY",  "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "65000"}),
    ("BUY STOP_MARKET   trigger=72000",                          {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "BUY",  "type": "STOP_MARKET", "quantity": "0.001", "triggerPrice": "72000"}),
    ("SELL STOP (limit) trigger=72000  price=72500",             {"algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP", "quantity": "0.001", "triggerPrice": "72000", "price": "72500"}),
]
for label, payload in cases:
    code, body = call(payload)
    print(f"{label:<55s} -> {code} {body}")
    time.sleep(0.3)
