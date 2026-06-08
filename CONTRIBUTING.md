# Contributing

Thanks for taking a look. A few ground rules so your PR doesn't bounce.

## Local setup

```powershell
git clone https://github.com/404Piyush/primeTrade-demo-bot.git
cd primeTrade-demo-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install mypy ruff pre-commit
pre-commit install
```

## Workflow

1. Branch off `main`: `git switch -c feat/short-description`
2. Make focused commits; one logical change per commit
3. Run the gates locally before pushing:
   ```powershell
   make test        # pytest with coverage
   make lint        # ruff
   make typecheck   # mypy
   ```
4. Push and open a PR; CI will run the same gates on Python 3.11/3.12/3.13

## Code style

- Type hints on every public function (`mypy --strict-ish`)
- No `# type: ignore` without a comment explaining why
- Imports sorted by ruff (it'll fix them on commit)
- Prefer small, pure functions over inheritance
- Docstrings on every public function (`Args` / `Returns` / `Raises`)

## Adding a new order type

The OCO + TWAP pair is the worked example. The shape is:

1. **`bot/validators.py`**: add the new type to `VALID_TYPES`, extend
   `validate_order_bundle` with the new required/optional fields
2. **`bot/orders.py`**: add a `place_<type>_order(...)` function with
   full type hints, plus a branch in `place()` to dispatch to it
3. **`bot/client.py`**: extend `place_order` if the new type needs a
   different endpoint (e.g. algo orders, OCO list). Wrap the new
   endpoint call in the same error translation pattern
4. **`cli.py`**: add argparse flags, extend `print_request_summary`,
   and add a specialized response renderer if the shape differs
5. **`tests/`**: add a test for the new validator branch, the
   dispatcher route, the client routing (mocked), and the CLI flag
6. **`README.md`**: add a row to the order-types table and a
   working run example
7. **`CHANGELOG.md`**: add an entry under `[Unreleased]`

## Pull request checklist

- [ ] `make test` passes locally (155 tests, ≥ 85% coverage on `bot/`)
- [ ] `make lint` and `make typecheck` are clean
- [ ] `CHANGELOG.md` updated
- [ ] `README.md` run examples still work (`python scripts/smoke_test.py`)
- [ ] No real testnet API keys in the diff (the CI runner uses its own)

## Reporting issues

Use GitHub issues. Bug reports should include:
- Python version (`python --version`)
- OS
- The exact `python cli.py …` command you ran
- The relevant lines from `logs/bot.log` (with keys already redacted)

## Code of Conduct

By participating, you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).
