# primebot

[![CI](https://github.com/404Piyush/primeTrade-demo-bot/actions/workflows/test.yml/badge.svg)](https://github.com/404Piyush/primeTrade-demo-bot/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Coverage](https://img.shields.io/badge/coverage-91%25-brightgreen)](tests/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000)](https://docs.astral.sh/ruff/)
[![Type check: mypy](https://img.shields.io/badge/type%20check-mypy-blue)](https://mypy-lang.org)

A small, honest CLI for placing **MARKET**, **LIMIT**, **STOP_LIMIT**, **OCO**, and **TWAP** orders on the **Binance Futures Testnet** (USDT-M). Built as a take-home submission for the Primetrade.ai Python Developer intern application, then kept around because it was the cleanest CLI in my `~/src` folder.

It does five things on purpose. It does them with structure, validation, and a real log file.

```
============================================================
                            p r i m e b o t
        a CLI for the binance futures testnet (usdt-m)
        market · limit · stop-limit · oco · twap
============================================================
```

## What it is, what it isn't

- **Is**: a thin wrapper around `python-binance` that loads testnet creds from `.env`, validates your CLI input, signs and submits an order, prints the response, and writes everything to `logs/bot.log`.
- **Is**: structured code (a `bot/` package with `client`, `orders`, `validators`, `logging_config`, `pretty` modules) and a single `cli.py` entry point.
- **Isn't**: a trading framework. No websockets, no position management, no strategy engine, no backtester. If you want those, you want [ccxt](https://github.com/ccxt/ccxt) or [Hummingbot](https://hummingbot.org/).
- **Isn't**: a production trading system. The testnet only. Don't point it at `https://fapi.binance.com` unless you enjoy donating USDT to the market.
- **Isn't**: an OCO in the spot sense. Binance Futures Testnet doesn't expose `/fapi/v1/orderList/oto`, so an OCO is implemented as a paired take-profit + stop-loss placed as two algo orders with atomic rollback. The "one cancels the other" behavior is your responsibility — cancel the loser with `scripts/cancel_open.py` once one fills.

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

The CLI has two modes.

**Interactive mode** — just run `python cli.py` and it walks you through
each field with sensible defaults, validates input as you type, and
asks for a final confirmation before placing the order:

```powershell
python cli.py
```

```
============================================================
                            p r i m e b o t
        a CLI for the binance futures testnet (usdt-m)
        market · limit · stop-limit · oco · twap
============================================================

Interactive mode. Press Ctrl-C at any prompt to cancel.

  symbol (e.g. BTCUSDT) [BTCUSDT]:
  side [BUY]:
  order type [MARKET]:
  quantity [0.001]:
  ... (extra prompts for LIMIT / STOP_LIMIT / OCO / TWAP)
  skip pre-flight ping? [y/N]:
  Place this order? [y/N]:
```

**One-shot mode** — pass all the flags:

```powershell
# MARKET: hit the book, get filled at whatever the market is doing
python cli.py --symbol BTCUSDT --side BUY  --type MARKET  --quantity 0.001

# LIMIT: rest on the book at your price (here, far above market so it doesn't fill)
python cli.py --symbol BTCUSDT --side SELL --type LIMIT   --quantity 0.001 --price 100000

# STOP_LIMIT: trigger at --stop-price, then become a LIMIT at --price
python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 100000 --stop-price 100500

# OCO: paired take-profit + stop-loss as two algo orders
python cli.py --symbol BTCUSDT --side SELL --type OCO --quantity 0.001 --take-profit-price 72000 --stop-loss-price 80000

# TWAP: slice a MARKET order into N timed pieces (3 x 0.001 over ~2s)
python cli.py --symbol BTCUSDT --side BUY  --type TWAP --quantity 0.003 --twap-slices 3 --twap-interval 1
```

### Sample run

```
============================================================
                            p r i m e b o t
        a CLI for the binance futures testnet (usdt-m)
        market · limit · stop-limit · oco · twap
============================================================

============================================================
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

| Type | Wire type(s) | Use it when |
|------|--------------|-------------|
| `MARKET` | `MARKET` | You need to be filled now, price is secondary. |
| `LIMIT` | `LIMIT` | You want a specific price; you're willing to wait. |
| `STOP_LIMIT` | `STOP` (algo) | You want to enter/exit only if price breaks a level, then get a limit fill, not a slippage surprise. |
| `OCO` | `TAKE_PROFIT_MARKET` + `STOP_MARKET` (algo pair) | You're holding a position and want a protective bracket — one leg takes profit, the other caps loss. |
| `TWAP` | N × `MARKET` | You're moving a large order and don't want to be the entire footprint on the book at one timestamp. |

The first bonus choice was `STOP_LIMIT`; the second pass added `OCO` and `TWAP` because the assignment offered them as a slash-separated list. STOP_LIMIT and OCO both go through `/fapi/v1/algoOrder` because Binance moved conditional orders off the regular `/order` endpoint in 2024. TWAP is a client-side loop — it places N regular `/order` MARKET requests with a sleep between them.

## Logging

Every order attempt writes to `logs/bot.log` (rotating, 2 MB × 5 backups). The log line for a successful MARKET order looks like:

```
2026-06-08T14:32:11+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T14:32:11+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.001', 'recvWindow': 5000}
2026-06-08T14:32:12+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=384726391 status=FILLED executedQty=0.001 avgPrice=67543.20
```

A redacted copy of a clean five-order smoke run (MARKET, LIMIT, STOP_LIMIT, OCO, TWAP) is checked in under `logs/sample/`. Your real credentials and signatures never appear in the log — the scrubber rewrites any `signature=`, `apiKey=`, or `apiSecret=` field to `***` before it hits disk.

## Assumptions

- **Testnet only.** No environment switch to production. If you want to, you have to edit the `TESTNET_FUTURES_BASE_URL` constant and accept the consequences.
- **Single order per CLI invocation.** No batching, no OCO, no TWAP. That's a feature of scope, not a missing feature.
- **Quantity and price as decimals.** No rounding rules beyond what Binance enforces.
- **No leverage management.** The bot assumes your testnet account has the default leverage set. Changing leverage is a separate endpoint that's intentionally not exposed here.
- **Clock skew tolerance.** `--recv-window` defaults to 5000 ms. If you see `-1021` (`INVALID_TIMESTAMP`), run `w32tm /resync` on Windows or `sudo ntpdate` on Linux.

## Development

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python cli.py --help
```

## Testing

Two layers, each runnable on its own.

**Unit tests** (no network, ~7s):
```powershell
pytest --cov=bot --cov-fail-under=85
```

Runs 124 tests with mocked HTTP and 91% coverage on `bot/`. Covers every validator, the orders dispatcher, the client error translation, the OCO atomic-rollback path, secret scrubbing, the CLI's `--help`/error paths, and the banner/ANSI helper.

**Live testnet smoke** (talks to `https://testnet.binancefuture.com`, ~30s):
```powershell
python scripts/smoke_test.py
```

5 live placements (MARKET SELL, LIMIT BUY, STOP_LIMIT BUY, OCO TP-only, TWAP 3×1s) + 4 CLI error-path checks + a `cancel_open.py` cleanup. Exits 0 only if every check passes.

**Optional**: opt-in live testnet assertions from the pytest suite itself:
```powershell
$env:PRIMEBOT_RUN_LIVE_TESTS=1
pytest tests/test_cli.py -k Live
```

**Live trade coverage** — every CI run (push, PR) runs on Python 3.11, 3.12, 3.13:
- `pytest --cov=bot --cov-fail-under=85`
- `mypy bot/ cli.py`
- `ruff check bot/ cli.py tests/`

See `.github/workflows/test.yml` for the full config.

## Project layout

```
primeTrade-demo-bot/
├── bot/                          # the package
│   ├── __init__.py
│   ├── client.py                 # testnet wrapper, error translation, OCO rollback
│   ├── orders.py                 # market / limit / stop_limit / oco / twap / dispatcher
│   ├── validators.py             # input validation
│   ├── logging_config.py         # rotating log + secret scrubber
│   └── pretty.py                 # ANSI helper + banner
├── tests/                        # 124 tests, 91% coverage
│   ├── conftest.py
│   ├── test_validators.py
│   ├── test_orders.py
│   ├── test_client.py
│   ├── test_pretty.py
│   └── test_cli.py
├── scripts/
│   ├── smoke_test.py             # live testnet end-to-end verification
│   ├── cancel_open.py            # cleanup open orders on the testnet
│   └── probe_algo_rules.py       # testnet trigger-rule probe utility
├── logs/                         # runtime logs (gitignored)
│   └── sample/                   # redacted sample log (committed)
├── .github/workflows/test.yml    # CI
├── .pre-commit-config.yaml
├── pyproject.toml                # project metadata + mypy + ruff + pytest
├── cli.py                        # argparse entry point
├── requirements.txt
├── requirements-dev.txt
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Notable: `v0.3.0` added the test suite and CI; `v0.2.0` added OCO and TWAP; `v0.1.0` was the initial MARKET/LIMIT/STOP_LIMIT release.

## License

MIT. See [LICENSE](LICENSE).

## Author

Kshitij — Primetrade.ai Python Developer intern application, June 2026.
