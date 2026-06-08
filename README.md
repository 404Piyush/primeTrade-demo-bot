# primebot

A small, honest CLI for placing **MARKET**, **LIMIT**, and **STOP_LIMIT** orders on the **Binance Futures Testnet** (USDT-M). Built as a take-home submission for the Primetrade.ai Python Developer intern application, then kept around because it was the cleanest CLI in my `~/src` folder.

It does three things on purpose. It does them with structure, validation, and a real log file.

```
   ____                      _       __        _
  |  _ \ _ __ ___  _ __   ___| |__   / _|_ __ | |
  | |_) | '__/ _ \| '_ \ / __| '_ \ | |_| '__|| |
  |  __/| | | (_) | |_) | (__| | | ||  _| | _ | |
  |_|   |_|  \___/| .__/ \___|_| |_||_| |_|  |_|
                  |_|
        futures testnet  ·  market · limit · stop-limit
```

## What it is, what it isn't

- **Is**: a thin wrapper around `python-binance` that loads testnet creds from `.env`, validates your CLI input, signs and submits an order, prints the response, and writes everything to `logs/bot.log`.
- **Is**: structured code (a `bot/` package with `client`, `orders`, `validators`, `logging_config`, `pretty` modules) and a single `cli.py` entry point.
- **Isn't**: a trading framework. No websockets, no position management, no strategy engine, no backtester. If you want those, you want [ccxt](https://github.com/ccxt/ccxt) or [Hummingbot](https://hummingbot.org/).
- **Isn't**: a production trading system. The testnet only. Don't point it at `https://fapi.binance.com` unless you enjoy donating USDT to the market.

## Architecture

```
   ┌──────────┐    argparse    ┌───────────┐   validated    ┌──────────┐
   │  cli.py  │ ─────────────▶ │ validators│ ─────────────▶ │  orders  │
   └────┬─────┘                └───────────┘                └────┬─────┘
        │ banner, summary, response                              │
        │                                                         ▼
        │                                                  ┌──────────┐
        │                                                  │  client  │
        │                                                  └────┬─────┘
        │                                                       │ HMAC-signed
        ▼                                                       │ REST
   ┌──────────┐                                          ┌──────▼───────┐
   │  stdout  │ ◀──── pretty-printed summary ──────────── │  testnet     │
   └──────────┘                                          │  binance     │
   ┌──────────┐                                          └──────────────┘
   │ bot.log  │ ◀──── full request/response/error stream (rotating)
   └──────────┘
```

The five modules are deliberately narrow:

| Module | Responsibility |
|---|---|
| `bot/client.py` | Build the testnet client, sign and submit orders, translate exceptions into domain errors. |
| `bot/orders.py` | The only callers of `client.place_order`. One function per order type, plus a dispatcher. |
| `bot/validators.py` | Pure validation functions that raise `ValidationError` with friendly messages. |
| `bot/logging_config.py` | Rotating file handler + console handler, with a secret-scrubbing filter. |
| `bot/pretty.py` | Tiny ANSI color helper. No log noise, no marketing. |
| `cli.py` | argparse, banner, request/response rendering, exit codes. |

## Quick start

You need Python 3.10+ (tested on 3.14) and a Binance Futures Testnet account with API keys.

```powershell
git clone https://github.com/404Piyush/primeTrade-demo-bot.git
cd primeTrade-demo-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # then paste your testnet keys
python cli.py --help
```

Get testnet keys at <https://testnet.binancefuture.com> (Account → API Management). The testnet gives you fake USDT and fake coins; nothing here touches real money.

## Running it

```powershell
# MARKET: hit the book, get filled at whatever the market is doing
python cli.py --symbol BTCUSDT --side BUY  --type MARKET  --quantity 0.001

# LIMIT: rest on the book at your price (here, far above market so it doesn't fill)
python cli.py --symbol BTCUSDT --side SELL --type LIMIT   --quantity 0.001 --price 100000

# STOP_LIMIT: trigger at --stop-price, then become a LIMIT at --price
python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500
```

### Sample run

```
   ____                      _       __        _
  |  _ \ _ __ ___  _ __   ___| |__   / _|_ __ | |
  | |_) | '__/ _ \| '_ \ / __| '_ \ | |_| '__|| |
  |  __/| | | (_) | |_) | (__| | | ||  _| | _ | |
  |_|   |_|  \___/| .__/ \___|_| |_||_| |_|  |_|
                  |_|
        futures testnet  ·  market · limit · stop-limit

──────────────────────────────────────────────────────────
ORDER REQUEST
  symbol      : BTCUSDT
  side        : BUY
  type        : MARKET
  quantity    : 0.001
──────────────────────────────────────────────────────────
ORDER ACCEPTED
  orderId     : 384726391
  status      : FILLED
  executedQty : 0.001
  avgPrice    : 67543.20
──────────────────────────────────────────────────────────
log written to logs/bot.log
```

### Exit codes

| Code | Meaning |
|------|---------|
| `0`  | Order accepted by the testnet (status `NEW`, `FILLED`, or `PARTIALLY_FILLED`). |
| `1`  | Validation error (bad symbol, negative quantity, missing `--price`, …). |
| `2`  | Binance API error (insufficient balance, invalid symbol, leverage, …). |
| `3`  | Network error (DNS, timeout, refused). |
| `130`| Ctrl-C. |

Use them in scripts:

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001 \
  && echo "filled" || echo "see exit code $?"
```

## Order types

| Type | Wire type | Use it when |
|------|-----------|-------------|
| `MARKET` | `MARKET` | You need to be filled now, price is secondary. |
| `LIMIT` | `LIMIT` | You want a specific price; you're willing to wait. |
| `STOP_LIMIT` | `STOP` | You want to enter/exit only if price breaks a level, then get a limit fill, not a slippage surprise. |

The bonus choice for this submission was `STOP_LIMIT` — it's the most useful of the optional types in real trading and exercises a two-field order path in the code.

## Logging

Every order attempt writes to `logs/bot.log` (rotating, 2 MB × 5 backups). The log line for a successful MARKET order looks like:

```
2026-06-08T14:32:11+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T14:32:11+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.001', 'recvWindow': 5000}
2026-06-08T14:32:12+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=384726391 status=FILLED executedQty=0.001 avgPrice=67543.20
```

A redacted copy of two real testnet runs (one MARKET, one LIMIT) is checked in under `logs/sample/`. Your real credentials and signatures never appear in the log — the scrubber rewrites any `signature=`, `apiKey=`, or `apiSecret=` field to `***` before it hits disk.

## Assumptions

- **Testnet only.** No environment switch to production. If you want to, you have to edit the `TESTNET_FUTURES_BASE_URL` constant and accept the consequences.
- **Single order per CLI invocation.** No batching, no OCO, no TWAP. That's a feature of scope, not a missing feature.
- **Quantity and price as decimals.** No rounding rules beyond what Binance enforces.
- **No leverage management.** The bot assumes your testnet account has the default leverage set. Changing leverage is a separate endpoint that's intentionally not exposed here.
- **Clock skew tolerance.** `--recv-window` defaults to 5000 ms. If you see `-1021` (`INVALID_TIMESTAMP`), run `w32tm /resync` on Windows or `sudo ntpdate` on Linux.

## Project layout

```
primeTrade-demo-bot/
├── bot/
│   ├── __init__.py
│   ├── client.py          # testnet wrapper, place_order, domain errors
│   ├── orders.py          # market / limit / stop_limit / dispatcher
│   ├── validators.py      # symbol, side, type, qty, price, stop, tif
│   ├── logging_config.py  # rotating file + console + secret scrub
│   └── pretty.py          # ANSI helper, banner
├── logs/
│   ├── .gitkeep
│   ├── bot.log            # written at runtime (gitignored)
│   └── sample/            # redacted sample logs (committed)
├── cli.py                 # argparse entry point
├── .env.example
├── .env                   # gitignored, never committed
├── .gitignore
├── .editorconfig
├── LICENSE                # MIT
├── README.md
└── requirements.txt
```

## Development

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python cli.py --help
```

No tests, no linter config, no CI. This is a 60-minute task, not a SaaS product. The code is structured to be testable, not pre-tested.

## License

MIT. See `LICENSE`.

## Author

Kshitij — Primetrade.ai Python Developer intern application, June 2026.
