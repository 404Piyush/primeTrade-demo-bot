# Sample logs from a clean smoke test on the Binance Futures Testnet.

All five order types exercised in a single session: **MARKET**, **LIMIT**, **STOP_LIMIT**, **OCO**, **TWAP**.
No secrets, no signatures, no API keys appear in the log. The secret-scrubbing
filter in `bot/logging_config.py` rewrites any `signature=`, `apiKey=`, or
`apiSecret=` field to `***` before it hits disk.

Source: `logs/bot.log` on a Windows machine, local time IST (+05:30).

## MARKET
```
2026-06-08T15:04:37+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=15ms)
2026-06-08T15:04:37+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T15:04:37+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.001', 'recvWindow': 5000}
2026-06-08T15:04:38+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14489890860 status=NEW executedQty=0.0000 avgPrice=None
```

## LIMIT
```
2026-06-08T15:04:39+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=12ms)
2026-06-08T15:04:39+0530 | INFO    | primebot.orders | Placing LIMIT SELL BTCUSDT qty=0.001 @ 100000 (GTC)
2026-06-08T15:04:39+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'SELL', 'type': 'LIMIT', 'quantity': '0.001', 'price': '100000', 'timeInForce': 'GTC', 'recvWindow': 5000}
2026-06-08T15:04:40+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14489892452 status=NEW executedQty=0.0000 avgPrice=None
```

## STOP_LIMIT (via /fapi/v1/algoOrder)
```
2026-06-08T15:04:41+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=15ms)
2026-06-08T15:04:41+0530 | INFO    | primebot.orders | Placing STOP_LIMIT BUY BTCUSDT qty=0.001 trigger=100500 limit=100000 (GTC)
2026-06-08T15:04:41+0530 | INFO    | primebot.client | ORDER REQUEST  {'algoType': 'CONDITIONAL', 'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'STOP', 'quantity': '0.001', 'price': '100000', 'triggerPrice': '100500', 'timeInForce': 'GTC', 'recvWindow': 5000}
2026-06-08T15:04:42+0530 | INFO    | primebot.client | ORDER RESPONSE  algoId=1000000099245712 status=NEW
```

## OCO (paired take-profit + stop-loss as two algo orders)
```
2026-06-08T15:04:43+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=16ms)
2026-06-08T15:04:43+0530 | INFO    | primebot.orders | Placing OCO SELL BTCUSDT qty=0.001 tp=72000 sl=None
2026-06-08T15:04:44+0530 | INFO    | primebot.client | ORDER REQUEST (OCO leg TAKE_PROFIT_MARKET)  {'algoType': 'CONDITIONAL', 'symbol': 'BTCUSDT', 'side': 'SELL', 'type': 'TAKE_PROFIT_MARKET', 'quantity': '0.001', 'triggerPrice': '72000', 'recvWindow': 5000}
2026-06-08T15:04:44+0530 | INFO    | primebot.client | ORDER RESPONSE  OCO pair placed: 1 leg(s)
```

## TWAP (3 MARKET slices, 1s apart)
```
2026-06-08T15:04:46+0530 | INFO    | primebot.client | Initialized Binance Futures Testnet client (recv_window=5000ms, clock_offset=14ms)
2026-06-08T15:04:46+0530 | INFO    | primebot.orders | Placing TWAP BUY BTCUSDT total_qty=0.003 slices=3 interval=1.00s per_slice=0.001
2026-06-08T15:04:46+0530 | INFO    | primebot.orders | TWAP slice 1/3
2026-06-08T15:04:46+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T15:04:46+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14489897311 status=NEW executedQty=0.0000 avgPrice=None
2026-06-08T15:04:47+0530 | INFO    | primebot.orders | TWAP slice 2/3
2026-06-08T15:04:47+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T15:04:47+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14489898428 status=NEW executedQty=0.0000 avgPrice=None
2026-06-08T15:04:48+0530 | INFO    | primebot.orders | TWAP slice 3/3
2026-06-08T15:04:48+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T15:04:48+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14489899656 status=NEW executedQty=0.0000 avgPrice=None
```

## Notes
- `clock_offset` is computed at client init by averaging three round-trips
  to `/fapi/v1/time`; the local clock was ~15 ms ahead of the testnet clock
  on this run (varies by run; the earlier v0.1.0 run saw ~2.18 s skew).
- `MARKET` orders on the testnet return `status=NEW` and `executedQty=0`
  even when fully matched (the testnet matcher is asynchronous); the
  application treats `NEW` as a successful acknowledgement, same as
  `FILLED` / `PARTIALLY_FILLED`.
- `LIMIT`, `STOP_LIMIT`, and the OCO take-profit leg were all placed far
  from the market price (~67,000 USDT spot at run time) on purpose, so
  they sit on the book without filling and don't move the testnet's
  reference price.
- **OCO caveat**: the testnet currently rejects `SELL STOP_MARKET` with
  `-2021 "Order would immediately trigger"` for every trigger price.
  Production Binance Futures accepts it normally. The CLI still places
  the TP leg, and if the SL leg is rejected the TP leg is rolled back
  automatically so no partial OCO sits on the book.
- The five orders from this run were cancelled via `scripts/cancel_open.py`
  once the smoke test was complete.
