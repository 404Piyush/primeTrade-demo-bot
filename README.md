# primebot

[![CI](https://github.com/404Piyush/primeTrade-demo-bot/actions/workflows/test.yml/badge.svg)](https://github.com/404Piyush/primeTrade-demo-bot/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Coverage](https://img.shields.io/badge/coverage-92%25-brightgreen)](tests/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000)](https://docs.astral.sh/ruff/)
[![Type check: mypy](https://img.shields.io/badge/type%20check-mypy-blue)](https://mypy-lang.org)

A small, honest CLI for placing **MARKET**, **LIMIT**, **STOP_LIMIT**, **OCO**, and **TWAP** orders on the **Binance Futures Testnet** (USDT-M). Five order types, one `cli.py`, a real log file. Built for the Primetrade.ai Python Developer intern take-home; kept around because it ended up being the cleanest CLI in my `~/src`.

```
============================================================
                            p r i m e b o t
        a CLI for the binance futures testnet (usdt-m)
        market · limit · stop-limit · oco · twap
============================================================
```

## Quick start

You need Python 3.10+ and a Binance Futures Testnet account. Get API keys at <https://testnet.binancefuture.com> (Account → API Management). The testnet gives you fake USDT — nothing here touches real money.

```powershell
git clone https://github.com/404Piyush/primeTrade-demo-bot.git
cd primeTrade-demo-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # paste your testnet keys
python cli.py                    # drops into interactive mode (see below)
```

## Running it

The CLI has two modes.

### Interactive mode

Just run `python cli.py`. It walks you through every field with a clear default, validates input as you type (bad input re-prompts, no crash), and asks for a final `y/n` confirmation before submitting. Ctrl-C at any prompt → clean cancel.

```
  symbol (default: BTCUSDT):
  side (default: BUY):
  order type (MARKET / LIMIT / STOP_LIMIT / OCO / TWAP) (default: MARKET):
  quantity (default: 0.001):
  ... (extra prompts for LIMIT / STOP_LIMIT / OCO / TWAP)
  skip pre-flight ping? (default: y/N):
  Place this order? (default: y/N):
```

Press Enter to accept a default, or type to override. If you close stdin (EOF), the CLI exits cleanly with code 130.

### One-shot mode

Pass all the flags on the command line. Identical order goes through the exact same code path as interactive mode.

```powershell
python cli.py --symbol BTCUSDT --side BUY  --type MARKET     --quantity 0.001
python cli.py --symbol BTCUSDT --side SELL --type LIMIT      --quantity 0.001 --price 100000
python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 100000 --stop-price 100500
python cli.py --symbol BTCUSDT --side SELL --type OCO        --quantity 0.001 --take-profit-price 72000
python cli.py --symbol BTCUSDT --side BUY  --type TWAP       --quantity 0.003 --twap-slices 3 --twap-interval 1
```

`--help` lists every flag. All are optional in interactive mode and required (where applicable) in one-shot mode.

### Sample output

```
============================================================
ORDER REQUEST
  symbol      : BTCUSDT
  side        : BUY
  type        : MARKET
  quantity    : 0.001
============================================================
ORDER ACCEPTED
  orderId     : 14488890860
  status      : NEW
  executedQty : 0.0000
  avgPrice    : 0
============================================================
log written to logs/bot.log
```

### Exit codes

| Code | Meaning |
|------|---------|
| `0`  | Order accepted by the testnet (status `NEW`, `FILLED`, or `PARTIALLY_FILLED`). |
| `1`  | Validation error (bad symbol, negative quantity, missing `--price`, …). |
| `2`  | Binance API error (insufficient balance, invalid symbol, leverage, …). |
| `3`  | Network error (DNS, timeout, refused). |
| `130`| Ctrl-C or EOF on stdin. |

Use them in scripts:

```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001 \
  && echo "filled" || echo "see exit code $?"
```

After any testnet run, clean up leftover orders:

```powershell
python scripts/cancel_open.py
```

## Order types

| Type | Wire type(s) | Use it when |
|------|--------------|-------------|
| `MARKET` | `MARKET` | You need to be filled now, price is secondary. |
| `LIMIT` | `LIMIT` | You want a specific price; you're willing to wait. |
| `STOP_LIMIT` | `STOP` (algo) | You want to enter/exit only if price breaks a level, then get a limit fill, not a slippage surprise. |
| `OCO` | `TAKE_PROFIT_MARKET` + `STOP_MARKET` (algo pair) | You're holding a position and want a protective bracket — one leg takes profit, the other caps loss. Implemented as two algo orders with atomic rollback; the "one cancels the other" behavior is on you (cancel the loser with `scripts/cancel_open.py` once one fills). |
| `TWAP` | N × `MARKET` | You're moving a large order and don't want to be the entire footprint on the book at one timestamp. |

STOP_LIMIT and OCO go through `/fapi/v1/algoOrder` because Binance moved conditional orders off the regular `/order` endpoint in 2024. TWAP is a client-side loop that places N regular `/order` MARKET requests with a sleep between them.

## What it isn't

- **Not a trading framework.** No websockets, no position management, no strategy engine, no backtester. If you want those, look at [ccxt](https://github.com/ccxt/ccxt) or [Hummingbot](https://hummingbot.org/).
- **Not a production system.** Testnet only. The base URL is hard-coded to `https://testnet.binancefuture.com`; see `SECURITY.md`.
- **Not a native OCO.** Binance Futures Testnet does not expose `/fapi/v1/orderList/oto`, so OCO is the algo-pair implementation noted in the table above.
- **Not auto-trading.** One CLI invocation = one order. No loop, no scheduler, no signal engine.

## Architecture

```
   ┌──────────┐  argparse or stdin    ┌───────────┐   validated    ┌──────────┐
   │  cli.py  │ ────────────────────▶ │ validators│ ─────────────▶ │  orders  │
   └────┬─────┘                       └───────────┘                └────┬─────┘
        │ banner, summary, response                                   │
        │                                                              ▼
        │                                                       ┌──────────┐
        │                                                       │  client  │
        │                                                       └────┬─────┘
        │                                                            │ HMAC-signed
        ▼                                                            │ REST
   ┌──────────┐                                                ┌──────▼───────┐
   │  stdout  │ ◀── pretty-printed summary ─────────────────── │  testnet     │
   └──────────┘                                                │  binance     │
   ┌──────────┐                                                └──────────────┘
   │ bot.log  │ ◀── full request/response/error stream (rotating, secret-scrubbed)
   └──────────┘
```

The five `bot/` modules are deliberately narrow:

| Module | Responsibility |
|---|---|
| `bot/client.py` | Build the testnet client, sign and submit orders, translate exceptions into domain errors, atomic OCO rollback. |
| `bot/orders.py` | The only callers of `client.place_order`. One function per order type, plus a dispatcher. |
| `bot/validators.py` | Pure validation functions that raise `ValidationError` with friendly messages. |
| `bot/logging_config.py` | Rotating file + console handlers with a secret-scrubbing filter that rewrites `signature=`, `apiKey=`, and `apiSecret=` to `***` before disk write. |
| `bot/pretty.py` | Tiny ANSI color helper. No log noise, no marketing. |
| `cli.py` | Interactive + one-shot CLI, banner, request/response rendering, exit codes. |

## Logging

Every order attempt writes to `logs/bot.log` (rotating, 2 MB × 5 backups). The file handler attaches a secret-scrubbing filter, so any `signature=`, `apiKey=`, or `apiSecret=` field is rewritten to `***` before it hits disk. The console handler scrubs too, in case logs end up in a CI terminal or issue tracker.

```
2026-06-08T14:32:11+0530 | INFO    | primebot.orders | Placing MARKET BUY BTCUSDT qty=0.001
2026-06-08T14:32:11+0530 | INFO    | primebot.client | ORDER REQUEST  {'symbol': 'BTCUSDT', 'side': 'BUY', 'type': 'MARKET', 'quantity': '0.001', 'recvWindow': 5000}
2026-06-08T14:32:12+0530 | INFO    | primebot.client | ORDER RESPONSE  orderId=14488890860 status=NEW executedQty=0.0000 avgPrice=None
```

A redacted excerpt of a clean five-order smoke run (MARKET, LIMIT, STOP_LIMIT, OCO, TWAP) is checked in under `logs/sample/`.

## Testing

Two layers, each runnable on its own.

**Unit tests** (no network, ~7s):

```powershell
pytest --cov=bot --cov-fail-under=85
```

155 tests with mocked HTTP and 92% coverage on `bot/`. Covers every validator, the orders dispatcher, the client error translation, the OCO atomic-rollback path, secret scrubbing at emit time, the CLI's `--help`/validation/argparse error paths, the interactive-mode prompt helpers, the `get_order` status refresh, and the banner/ANSI helper.

**Live testnet smoke** (talks to `https://testnet.binancefuture.com`, ~30s):

```powershell
python scripts/smoke_test.py
```

5 live placements (MARKET SELL, LIMIT BUY, STOP_LIMIT BUY, OCO TP-only, TWAP 3×1s) + 4 CLI error-path checks + a `cancel_open.py` cleanup. Exits 0 only if every check passes.

**Opt-in live pytest assertions:**

```powershell
$env:PRIMEBOT_RUN_LIVE_TESTS=1
pytest tests/test_cli.py -k Live
```

**CI on every push and PR** runs on Python 3.11, 3.12, 3.13:

- `pytest --cov=bot --cov-fail-under=85`
- `mypy bot/ cli.py`
- `ruff check bot/ cli.py tests/`

See `.github/workflows/test.yml` for the full config. Live CI status: ![CI](https://github.com/404Piyush/primeTrade-demo-bot/actions/workflows/test.yml/badge.svg).

## Assumptions

- **Testnet only.** No environment switch to production. If you want to, you have to edit the `TESTNET_FUTURES_BASE_URL` constant in `bot/client.py` and accept the consequences — see `SECURITY.md`.
- **No leverage management.** The bot assumes your testnet account has the default leverage set.
- **Clock skew tolerance.** `--recv-window` defaults to 5000 ms; the client probes `/fapi/v1/time` at init and applies the offset automatically. If you see `-1021` (`INVALID_TIMESTAMP`) anyway, run `w32tm /resync` on Windows or `sudo ntpdate` on Linux.

## Project layout

```
primeTrade-demo-bot/
├── bot/                                # the package
│   ├── __init__.py
│   ├── client.py                       # testnet wrapper, error translation, OCO rollback
│   ├── orders.py                       # market / limit / stop_limit / oco / twap / dispatcher
│   ├── validators.py                   # input validation
│   ├── logging_config.py               # rotating log + secret scrubber
│   └── pretty.py                       # ANSI helper + banner
├── cli.py                              # interactive + one-shot CLI
├── tests/                              # 155 tests, 92% coverage
│   ├── conftest.py
│   ├── test_validators.py              # 47 tests, every validator branch
│   ├── test_orders.py                  # dispatcher + TWAP loop
│   ├── test_client.py                  # init, ping, routing, rollback, errors, scrubbing
│   ├── test_logging.py                 # scrub-on-emit (real bug fixed)
│   ├── test_pretty.py                  # banner + ANSI helpers
│   ├── test_cli.py                     # subprocess --help/validation/argparse
│   └── test_interactive.py             # prompt() and _yes_no() helpers
├── scripts/
│   ├── smoke_test.py                   # live testnet end-to-end verification
│   ├── cancel_open.py                  # cleanup open orders on the testnet
│   └── probe_algo_rules.py             # testnet trigger-rule probe utility
├── logs/                               # runtime logs (gitignored)
│   └── sample/                         # redacted sample log (committed)
├── .github/workflows/test.yml          # CI
├── .pre-commit-config.yaml
├── pyproject.toml                      # project metadata + mypy + ruff + pytest
├── Makefile                            # install / test / lint / typecheck / smoke
├── requirements.txt
├── requirements-dev.txt
├── CHANGELOG.md
├── LICENSE
├── SECURITY.md
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
└── README.md
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Notable: `v0.3.0` added the test suite, CI, interactive mode, and a real secret-scrubbing fix; `v0.2.0` added OCO and TWAP; `v0.1.0` was the initial MARKET/LIMIT/STOP_LIMIT release.

## License

MIT. See [LICENSE](LICENSE).
