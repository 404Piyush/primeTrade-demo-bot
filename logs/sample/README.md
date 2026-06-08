# Sample logs from a clean smoke test on the Binance Futures Testnet.

Three order types exercised in a single session: MARKET, LIMIT, and STOP_LIMIT.
No secrets, no signatures, no API keys appear in the log. The secret-scrubbing
filter in `bot/logging_config.py` rewrites any `signature=`, `apiKey=`, or
`apiSecret=` field to `***` before it hits disk.

Source: `logs/bot.log` on a Windows machine, local time IST (+05:30).
Testnet clock offset was ~2.18 seconds ahead of the local clock at run time.

```
2026-06-08T14:43:00+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=-2178ms)
2026-06-08T14:43:00+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T14:43:00+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.001', 'recvWindow': 5000}
2026-06-08T14:43:00+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14488822493 status=NEW executedQty=0.0000 avgPrice=None
2026-06-08T14:43:02+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=-2172ms)
2026-06-08T14:43:02+0530 | INFO    | primebot.orders | Placing LIMIT SELL BTCUSDT qty=0.001 @ 100000 (GTC)
2026-06-08T14:43:02+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'SELL', 'type': 'LIMIT', 'quantity': '0.001', 'price': '100000', 'timeInForce': 'GTC', 'recvWindow': 5000}
2026-06-08T14:43:02+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14488824733 status=NEW executedQty=0.0000 avgPrice=None
2026-06-08T14:43:04+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=-2172ms)
2026-06-08T14:43:04+0530 | INFO    | primebot.orders | Placing STOP_LIMIT BUY BTCUSDT qty=0.001 trigger=100500 limit=100000 (GTC)
2026-06-08T14:43:04+0530 | INFO    | primebot.client | ORDER REQUEST  {'algoType': 'CONDITIONAL', 'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'STOP', 'quantity': '0.001', 'price': '100000', 'triggerPrice': '100500', 'timeInForce': 'GTC', 'recvWindow': 5000}
2026-06-08T14:43:05+0530 | INFO    | primebot.client | ORDER RESPONSE  algoId=1000000099231823 status=NEW
```

## Notes
- `clock_offset` is computed at client init by averaging three round-trips
  to `/fapi/v1/time`; the local clock was ~2.18 s ahead of the testnet clock
  on this machine, which is normal for an unsynced Windows box.
- `MARKET` orders on the testnet return `status=NEW` and `executedQty=0`
  even when fully matched (the testnet matcher is asynchronous); the
  application treats `NEW` as a successful acknowledgement, same as
  `FILLED` / `PARTIALLY_FILLED`.
- `LIMIT` and `STOP_LIMIT` were placed far from the market price
  (100,000 USDT vs. ~67,000 USDT spot) on purpose, so they sit on the
  book without filling and don't move the testnet's reference price.
- The two orders placed in this run were cancelled via
  `scripts/cancel_open.py` once the smoke test was complete.
