# Changelog

All notable changes to `primebot` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-06-08

### Added
- `scripts/smoke_test.py` — reproducible end-to-end verification of all 5
  order types against the live Binance Futures Testnet, plus 4 CLI
  error-path checks
- `tests/` directory with 155 tests and 92% coverage on `bot/`
  - `test_validators.py` — every validator and `validate_order_bundle` branch
  - `test_orders.py` — dispatcher and TWAP loop with `time.sleep` patched
  - `test_client.py` — init, ping, order routing, OCO atomic rollback, error
    translation, secret scrubbing
  - `test_pretty.py` — banner contents and ANSI behavior
  - `test_cli.py` — subprocess-driven `--help`, missing-args, and validation
    error paths; 2 opt-in live testnet tests
- `pyproject.toml` with `[project]` metadata, optional `dev` extras,
  mypy config, ruff config, and pytest config
- `.github/workflows/test.yml` — CI runs `pytest --cov-fail-under=85`,
  `mypy`, and `ruff` on Python 3.11 / 3.12 / 3.13 for every push and PR
- `.pre-commit-config.yaml` with ruff and standard hygiene hooks
- `CHANGELOG.md` (this file)

### Changed
- `pretty.py` — replaced the unreadable ASCII art with a clean `===`
  banner that renders in every terminal
- `smoke_test.py` auto-detects the `.venv` Python so subprocess calls
  don't silently fall back to system Python

### Known limitations
- The Binance Futures Testnet currently rejects every `SELL STOP` and
  `SELL STOP_MARKET` with `-2021 "Order would immediately trigger"`
  regardless of trigger price. The same code path is exercised in
  `BUY` direction in the smoke test; production Binance accepts both.

## [0.2.0] - 2026-06-08

### Added
- `OCO` order type — paired take-profit + stop-loss as two algo orders
  with atomic rollback (a failed SL leg auto-cancels the TP leg)
- `TWAP` order type — client-side slicing of a MARKET order into N
  timed pieces, with precision-aware per-slice quantity
- `--take-profit-price`, `--stop-loss-price`, `--twap-slices`,
  `--twap-interval` CLI flags
- `scripts/probe_algo_rules.py` — utility to figure out the testnet's
  conditional-order trigger rules

### Fixed
- OCO validation no longer requires `--price` (it never did, but a
  bug made it look that way)
- Per-slice TWAP quantity no longer collapses to zero for small
  total quantities divided by large slice counts

## [0.1.0] - 2026-06-08

### Added
- Initial release
- `MARKET`, `LIMIT`, and `STOP_LIMIT` orders on Binance Futures Testnet
- Structured `bot/` package: `client`, `orders`, `validators`,
  `logging_config`, `pretty`
- `argparse` CLI with banner, colorized output, exit codes
- Clock-skew probe (`-1021` workaround)
- Secret-scrubbing rotating log file (`logs/bot.log`)
- `scripts/cancel_open.py` cleanup utility
- `LICENSE` (MIT), `README.md`, `requirements.txt`, `.gitignore`,
  `.editorconfig`
- Redacted sample log under `logs/sample/`

[Unreleased]: https://github.com/404Piyush/primeTrade-demo-bot/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/404Piyush/primeTrade-demo-bot/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/404Piyush/primeTrade-demo-bot/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/404Piyush/primeTrade-demo-bot/releases/tag/v0.1.0
