"""Command-line interface for the Binance Futures Testnet trading bot.

Usage examples:

    python cli.py                                  # interactive mode
    python cli.py --help                           # show all flags
    python cli.py --symbol BTCUSDT --side BUY  --type MARKET  --quantity 0.001
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT   --quantity 0.001 --price 70000
    python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Sequence

from bot.client import (
    BinanceFuturesClient,
    BinanceFuturesError,
    BinanceFuturesNetworkError,
)
from bot.logging_config import get_logger
from bot.orders import place
from bot.pretty import BANNER, bold, cyan, dim, green, red, yellow
from bot.validators import (
import utils.transport
import utils.session
    ValidationError,
    _validate_twap_interval,
    _validate_twap_slices,
    validate_order_bundle,
    validate_price,
    validate_quantity,
    validate_side,
    validate_symbol,
)

logger = get_logger("cli")

EXIT_OK = 0
EXIT_VALIDATION = 1
EXIT_API = 2
EXIT_NETWORK = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primebot",
        description="Place MARKET, LIMIT, STOP_LIMIT, OCO, and TWAP orders on Binance Futures Testnet.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python cli.py --symbol BTCUSDT --side BUY  --type MARKET     --quantity 0.001\n"
            "  python cli.py --symbol BTCUSDT --side SELL --type LIMIT      --quantity 0.001 --price 70000\n"
            "  python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500\n"
            "  python cli.py --symbol BTCUSDT --side SELL --type OCO        --quantity 0.001 --take-profit-price 72000 --stop-loss-price 65000\n"
            "  python cli.py --symbol BTCUSDT --side BUY  --type TWAP       --quantity 0.001 --twap-slices 3 --twap-interval 2\n"
        ),
    )
    parser.add_argument("--symbol", required=True, help="trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL", "buy", "sell"],
                        help="order side")
    parser.add_argument("--type", required=True, dest="order_type",
                        choices=["MARKET", "LIMIT", "STOP_LIMIT", "OCO", "TWAP",
                                 "market", "limit", "stop_limit", "oco", "twap"],
                        help="order type")
    parser.add_argument("--quantity", required=True, help="order quantity (base asset)")
    parser.add_argument("--price", default=None,
                        help="limit price (required for LIMIT and STOP_LIMIT)")
    parser.add_argument("--stop-price", dest="stop_price", default=None,
                        help="trigger price (required for STOP_LIMIT)")
    parser.add_argument("--stop-loss-price", dest="stop_loss_price", default=None,
                        help="stop-loss trigger price (for OCO)")
    parser.add_argument("--take-profit-price", dest="take_profit_price", default=None,
                        help="take-profit trigger price (for OCO)")
    parser.add_argument("--time-in-force", dest="time_in_force", default="GTC",
                        choices=["GTC", "IOC", "FOK", "GTX"],
                        help="time in force for LIMIT/STOP_LIMIT (default: GTC)")
    parser.add_argument("--twap-slices", dest="twap_slices", type=int, default=None,
                        help="number of slices for TWAP (default: 5)")
    parser.add_argument("--twap-interval", dest="twap_interval", type=float, default=None,
                        help="seconds between TWAP slices (default: 5.0)")
    parser.add_argument("--recv-window", dest="recv_window", type=int, default=5_000,
                        help="recvWindow in ms (default: 5000)")
    parser.add_argument("--no-ping", dest="ping", action="store_false",
                        help="skip the pre-flight testnet ping")
    parser.set_defaults(ping=True)
    return parser


def print_banner() -> None:
    print(cyan(BANNER))


def print_request_summary(order: dict) -> None:
    print(cyan("=" * 60))
    print(bold("ORDER REQUEST"))
    print(f"  symbol      : {order['symbol']}")
    print(f"  side        : {green(order['side']) if order['side'] == 'BUY' else red(order['side'])}")
    print(f"  type        : {yellow(order['type'])}")
    print(f"  quantity    : {order['quantity']}")
    if order.get("price") is not None:
        print(f"  price       : {order['price']}")
    if order.get("stop_price") is not None:
        print(f"  stop price  : {order['stop_price']}")
    if order.get("take_profit_price") is not None:
        print(f"  take profit : {order['take_profit_price']}")
    if order.get("time_in_force"):
        print(f"  time in f.  : {order['time_in_force']}")
    if order.get("twap_slices"):
        print(f"  twap slices : {order['twap_slices']} x {order['twap_interval']}s")
    print(cyan("=" * 60))


def _has_value(value: object) -> bool:
    try:
        return value is not None and str(value) not in ("", "0", "0.0", "0.00", "0.000", "0.0000", "0.00000")
    except Exception:
        return False


def print_response(response: dict, *, success: bool) -> None:
    if response.get("type") == "OCO":
        _print_oco_response(response, success=success)
        return
    if response.get("type") == "TWAP":
        _print_twap_response(response, success=success)
        return

    label = green("ORDER ACCEPTED") if success else red("ORDER FAILED")
    print(label)
    print(f"  orderId     : {response.get('orderId')}")
    print(f"  status      : {response.get('status')}")
    print(f"  executedQty : {response.get('executedQty')}")
    print(f"  avgPrice    : {response.get('avgPrice')}")
    if _has_value(response.get("price")):
        print(f"  limitPrice  : {response.get('price')}")
    if _has_value(response.get("stopPrice")):
        print(f"  stopPrice   : {response.get('stopPrice')}")
    # The testnet matcher is asynchronous: a MARKET or LIMIT that
    # immediately matches still comes back as status=NEW with
    # executedQty=0 in the initial response. The order is accepted;
    # the fill shows up later in logs/bot.log or in the testnet UI.
    if str(response.get("status", "")).upper() == "NEW" and response.get("executedQty") in (0, "0", "0.0", "0.0000", None):
        print(dim("  note: testnet matcher is async; check logs/bot.log for fill status"))
    print(cyan("=" * 60))


def _print_oco_response(response: dict, *, success: bool) -> None:
    label = green("OCO PAIR ACCEPTED") if success else red("OCO PAIR FAILED")
    print(label)
    print(f"  symbol      : {response.get('symbol')}")
    print(f"  side        : {response.get('side')}")
    print(f"  quantity    : {response.get('quantity')}")
    if response.get("take_profit_price"):
        print(f"  take profit : {response.get('take_profit_price')}")
    if response.get("stop_loss_price"):
        print(f"  stop loss   : {response.get('stop_loss_price')}")
    print("  " + "-" * 56)
    for leg in response.get("pair", []):
        print(f"  leg {leg.get('type'):<22} algoId={leg.get('orderId')}")
    print(cyan("=" * 60))
    print(dim("  note: cancel the loser manually once one fills"))


def _print_twap_response(response: dict, *, success: bool) -> None:
    label = green("TWAP COMPLETE") if success else red("TWAP FAILED")
    print(label)
    print(f"  symbol      : {response.get('symbol')}")
    print(f"  side        : {response.get('side')}")
    print(f"  total qty   : {response.get('total_quantity')}")
    print(f"  slices      : {response.get('slices')} x {response.get('interval_seconds')}s")
    print(f"  per slice   : {response.get('per_slice_quantity')}")
    print("  " + "-" * 56)
    for i, r in enumerate(response.get("responses", []), start=1):
        print(f"  slice {i}/{response.get('slices')}: orderId={r.get('orderId')} status={r.get('status')} qty={r.get('executedQty') or r.get('origQty')}")
    print(cyan("=" * 60))


def run(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    print_banner()

    try:
        order = validate_order_bundle(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            stop_loss_price=args.stop_loss_price,
            take_profit_price=args.take_profit_price,
            time_in_force=args.time_in_force,
            twap_slices=args.twap_slices,
            twap_interval=args.twap_interval,
        )
    except ValidationError as exc:
        print(red(f"validation error: {exc}"))
        logger.warning("Validation failed: %s", exc)
        return EXIT_VALIDATION

    print_request_summary(order)

    try:
        client = BinanceFuturesClient(recv_window=args.recv_window)
        if args.ping:
            try:
                client.ping()
            except (BinanceFuturesError, BinanceFuturesNetworkError) as exc:
                print(red(f"pre-flight check failed: {exc}"))
                return EXIT_NETWORK if isinstance(exc, BinanceFuturesNetworkError) else EXIT_API

        response = place(client, order)
    except BinanceFuturesNetworkError as exc:
        print(red(f"network error: {exc}"))
        logger.error("Network failure: %s", exc)
        return EXIT_NETWORK
    except BinanceFuturesError as exc:
        print(red(f"api error: {exc}"))
        logger.error("API failure: %s", exc)
        return EXIT_API
    except KeyboardInterrupt:
        print(yellow("\ninterrupted by user"))
        return 130

    success = _is_success(response)

    # For regular (non-OCO, non-TWAP) orders, refresh the order status once
    # after a short wait. The testnet matcher is async, so a MARKET that
    # fills immediately still returns status=NEW executedQty=0 in the
    # initial response. A single refresh often catches the fill.
    if (
        success
        and str(response.get("status", "")).upper() == "NEW"
        and response.get("orderId") is not None
        and response.get("type") not in ("OCO", "TWAP")
    ):
        time.sleep(1.5)
        try:
            response = client.get_order(response["symbol"], response["orderId"])
        except (BinanceFuturesError, BinanceFuturesNetworkError) as exc:
            logger.warning("Status refresh failed: %s", exc)

    print_response(response, success=_is_success(response))
    if not success:
        return EXIT_API

    print(dim("log written to logs/bot.log"))
    return EXIT_OK


def _is_success(response: dict) -> bool:
    status = str(response.get("status", "")).upper()
    if response.get("type") in ("OCO", "TWAP"):
        return bool(response.get("pair") or response.get("responses"))
    return status in {"NEW", "FILLED", "PARTIALLY_FILLED", "ACCEPTED"}


# ── interactive mode ─────────────────────────────────────────────────────────

def prompt(
    question: str,
    *,
    default: str | None = None,
    validator: Callable[[str], object] | None = None,
    optional: bool = False,
) -> str | None:
    """Prompt the user on stdin, with optional default and validator.

    Re-prompts on validation failure. Returns the cleaned (validated) value
    or ``None`` if ``optional`` and the user just hit Enter.

    The default is shown inline as ``(default: X)``. Just press Enter on
    the prompt to accept it.
    """
    suffix = f" (default: {default})" if default is not None else ""
    while True:
        try:
            raw = input(f"  {question}{suffix}: ").strip()
        except EOFError:
            print()
            raise KeyboardInterrupt from None
        if not raw:
            if optional:
                return None
            if default is not None:
                raw = default
            else:
                print(yellow("    value required"))
                continue
        if validator is not None:
            try:
                cleaned = validator(raw)
            except ValidationError as exc:
                print(yellow(f"    {exc}"))
                continue
            return str(cleaned)
        return raw


def _yes_no(question: str, *, default: bool = False) -> bool:
    """Prompt for a yes/no answer. Empty Enter uses the default.

    The default is shown as an explicit word (``yes`` or ``no``) so there's
    no ambiguity about which option Enter accepts.
    """
    while True:
        try:
            raw = input(f"  {question} (default: {'yes' if default else 'no'}): ").strip().lower()
        except EOFError:
            print()
            raise KeyboardInterrupt from None
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print(yellow("    please answer yes or no"))


def interactive() -> int:
    """Walk the user through placing an order, prompt by prompt.

    Triggered when the CLI is invoked with no arguments. Mirrors the
    one-shot flag-driven flow exactly: every value is run through the
    same validators, and the final order is placed via ``run()``.
    """
    print_banner()
    print(cyan("Interactive mode. Press Ctrl-C at any prompt to cancel.\n"))

    try:
        symbol = prompt("symbol", default="BTCUSDT", validator=validate_symbol)
        side = prompt("side", default="BUY", validator=validate_side)
        order_type = prompt(
            "order type (MARKET / LIMIT / STOP_LIMIT / OCO / TWAP)",
            default="MARKET",
            validator=lambda v: __import__("bot.validators", fromlist=["validate_order_type"]).validate_order_type(v),
        )
        order_type = str(order_type)

        price: str | None = None
        stop_price: str | None = None
        take_profit_price: str | None = None
        stop_loss_price: str | None = None
        twap_slices: str | None = None
        twap_interval: str | None = None

        if order_type in ("LIMIT", "STOP_LIMIT"):
            price = prompt("limit price", validator=lambda v: str(validate_price(v, required=True)))
        if order_type == "STOP_LIMIT":
            stop_price = prompt("stop (trigger) price", validator=lambda v: str(validate_price(v, required=True)))
        if order_type == "OCO":
            tp = prompt("take-profit price", optional=True, validator=lambda v: str(validate_price(v, required=True)))
            sl = prompt("stop-loss price", optional=True, validator=lambda v: str(validate_price(v, required=True)))
            if tp is None and sl is None:
                print(red("OCO requires at least one of take-profit or stop-loss."))
                return EXIT_VALIDATION
            take_profit_price = tp
            stop_loss_price = sl
        if order_type == "TWAP":
            twap_slices = prompt(
                "twap-slices (2-100)",
                default="5",
                validator=lambda v: str(_validate_twap_slices(int(v)) if v else _validate_twap_slices(None)),
            )
            twap_interval = prompt(
                "twap-interval in seconds (0.1-3600)",
                default="5.0",
                validator=lambda v: str(_validate_twap_interval(float(v)) if v else _validate_twap_interval(None)),
            )

        quantity = prompt("quantity", default="0.001", validator=lambda v: str(validate_quantity(v)))
        no_ping = _yes_no("skip pre-flight ping?", default=False)

        argv: list[str] = [
            "--symbol", str(symbol),
            "--side", str(side),
            "--type", str(order_type),
            "--quantity", str(quantity),
        ]
        if price is not None:
            argv += ["--price", price]
        if stop_price is not None:
            argv += ["--stop-price", stop_price]
        if take_profit_price is not None:
            argv += ["--take-profit-price", take_profit_price]
        if stop_loss_price is not None:
            argv += ["--stop-loss-price", stop_loss_price]
        if twap_slices is not None:
            argv += ["--twap-slices", twap_slices, "--twap-interval", str(twap_interval)]
        if no_ping:
            argv += ["--no-ping"]

        print()
        print(cyan("Will run:"))
        print(dim(f"  python cli.py {' '.join(argv)}"))
        print()
        if not _yes_no("Place this order?", default=True):
            print(yellow("Cancelled."))
            return EXIT_OK

        return run(argv)

    except KeyboardInterrupt:
        print(yellow("\nCancelled."))
        return 130


def main() -> None:
    # No arguments → drop into interactive mode.
    if len(sys.argv) == 1:
        sys.exit(interactive())
    sys.exit(run())


if __name__ == "__main__":
    main()
