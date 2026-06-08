"""Command-line interface for the Binance Futures Testnet trading bot.

Usage examples:

    python cli.py --symbol BTCUSDT --side BUY  --type MARKET  --quantity 0.001
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT   --quantity 0.001 --price 70000
    python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from bot.client import (
    BinanceFuturesClient,
    BinanceFuturesError,
    BinanceFuturesNetworkError,
)
from bot.logging_config import get_logger
from bot.orders import place
from bot.pretty import BANNER, bold, cyan, dim, green, red, yellow
from bot.validators import ValidationError, validate_order_bundle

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
    print_response(response, success=success)
    if not success:
        return EXIT_API

    print(dim("log written to logs/bot.log"))
    return EXIT_OK


def _is_success(response: dict) -> bool:
    status = str(response.get("status", "")).upper()
    if response.get("type") in ("OCO", "TWAP"):
        return bool(response.get("pair") or response.get("responses"))
    return status in {"NEW", "FILLED", "PARTIALLY_FILLED", "ACCEPTED"}


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
