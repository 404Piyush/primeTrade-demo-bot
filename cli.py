"""Command-line interface for the Binance Futures Testnet trading bot.

Usage examples:

    python cli.py --symbol BTCUSDT --side BUY  --type MARKET  --quantity 0.001
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT   --quantity 0.001 --price 70000
    python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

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
        description="Place MARKET, LIMIT, and STOP_LIMIT orders on Binance Futures Testnet.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python cli.py --symbol BTCUSDT --side BUY  --type MARKET     --quantity 0.001\n"
            "  python cli.py --symbol BTCUSDT --side SELL --type LIMIT      --quantity 0.001 --price 70000\n"
            "  python cli.py --symbol BTCUSDT --side BUY  --type STOP_LIMIT --quantity 0.001 --price 49000 --stop-price 49500\n"
        ),
    )
    parser.add_argument("--symbol", required=True, help="trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL", "buy", "sell"],
                        help="order side")
    parser.add_argument("--type", required=True, dest="order_type",
                        choices=["MARKET", "LIMIT", "STOP_LIMIT", "market", "limit", "stop_limit"],
                        help="order type")
    parser.add_argument("--quantity", required=True, help="order quantity (base asset)")
    parser.add_argument("--price", default=None,
                        help="limit price (required for LIMIT and STOP_LIMIT)")
    parser.add_argument("--stop-price", dest="stop_price", default=None,
                        help="trigger price (required for STOP_LIMIT)")
    parser.add_argument("--time-in-force", dest="time_in_force", default="GTC",
                        choices=["GTC", "IOC", "FOK", "GTX"],
                        help="time in force for LIMIT/STOP_LIMIT (default: GTC)")
    parser.add_argument("--recv-window", dest="recv_window", type=int, default=5_000,
                        help="recvWindow in ms (default: 5000)")
    parser.add_argument("--no-ping", dest="ping", action="store_false",
                        help="skip the pre-flight testnet ping")
    parser.set_defaults(ping=True)
    return parser


def print_banner() -> None:
    print(cyan(BANNER))


def print_request_summary(order: dict) -> None:
    print(cyan("─" * 60))
    print(bold("ORDER REQUEST"))
    print(f"  symbol      : {order['symbol']}")
    print(f"  side        : {green(order['side']) if order['side'] == 'BUY' else red(order['side'])}")
    print(f"  type        : {yellow(order['type'])}")
    print(f"  quantity    : {order['quantity']}")
    if order.get("price") is not None:
        print(f"  price       : {order['price']}")
    if order.get("stop_price") is not None:
        print(f"  stop price  : {order['stop_price']}")
    if order.get("time_in_force"):
        print(f"  time in f.  : {order['time_in_force']}")
    print(cyan("─" * 60))


def _has_value(value) -> bool:
    try:
        return value is not None and str(value) not in ("", "0", "0.0", "0.00", "0.000", "0.0000", "0.00000")
    except Exception:
        return False


def print_response(response: dict, *, success: bool) -> None:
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
    print(cyan("─" * 60))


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
            time_in_force=args.time_in_force,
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

    success = str(response.get("status", "")).upper() in {"NEW", "FILLED", "PARTIALLY_FILLED", "ACCEPTED"}
    print_response(response, success=success)
    if not success:
        return EXIT_API

    print(dim(f"log written to logs/bot.log"))
    return EXIT_OK


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
