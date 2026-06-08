# Security Policy

## Scope

`primebot` is a CLI wrapper around the **Binance Futures Testnet** API.
It is an intern take-home project, not a production trading system.

## Testnet only

The base URL is hard-coded to `https://testnet.binancefuture.com` in
`bot/client.py`. **Do not change it to the production endpoint.**
Production credentials, even read-only, are out of scope for this project.

If you fork this and want to point it at production, you take on the
full responsibility: key custody, IP whitelisting, withdrawal
permissions, audit logging, and the rest of the production trading
posture. Don't.

## Reporting a vulnerability

This project is not accepting vulnerability reports. There is no
production deployment, no production credentials, and no user data
at risk. If you find a real bug, open a normal GitHub issue and
it will be triaged like any other bug.

## Secrets in this repo

The `.env` file containing testnet API keys is **gitignored** and
**never committed**. The logging layer scrubs any `signature=`,
`apiKey=`, or `apiSecret=` field before writing to `logs/bot.log`.
A redacted log excerpt lives under `logs/sample/` so reviewers can
see the format without seeing real keys.

## CI / supply chain

- Every push and pull request runs the test suite, mypy, and ruff on
  Python 3.11, 3.12, 3.13 (see `.github/workflows/test.yml`).
- Dependencies are pinned in `requirements.txt` and
  `requirements-dev.txt`; review them before bumping.
- Pre-commit hooks run ruff and standard hygiene checks; install with
  `pip install pre-commit && pre-commit install`.

## What this CLI does NOT do

- No position management
- No websocket streaming
- No strategy engine
- No leverage / margin management
- No production endpoint
- No key storage beyond `.env`

If you want any of those, you want a different project.
