#!/usr/bin/env python3
"""
Binance Futures Testnet Trading Bot — CLI entry point.

Usage examples
--------------
# Market BUY
python cli.py order --symbol BTCUSDT --side BUY --type MARKET --qty 0.001

# Limit SELL
python cli.py order --symbol ETHUSDT --side SELL --type LIMIT --qty 0.01 --price 3500

# Stop-Market (bonus order type)
python cli.py order --symbol BTCUSDT --side SELL --type STOP_MARKET --qty 0.001 --stop-price 60000

# Account info
python cli.py account

# Open orders
python cli.py open-orders --symbol BTCUSDT
"""

from __future__ import annotations

import argparse
import os
import sys
from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.logging_config import setup_logging, get_logger
from bot.orders import place_market_order, place_limit_order, place_stop_market_order
from bot.validators import validate_order_params, ValidationError

# ---------------------------------------------------------------------------
# Bootstrap logging (before anything else)
# ---------------------------------------------------------------------------

setup_logging(level=os.getenv("LOG_LEVEL", "INFO"))
logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# ANSI helpers
# ---------------------------------------------------------------------------

RESET  = "\033[0m"
BOLD   = "\033[1m"
CYAN   = "\033[96m"
RED    = "\033[91m"
DIM    = "\033[2m"


def _banner() -> None:
    print(f"""
{CYAN}{BOLD}╔══════════════════════════════════════════════════════════╗
║       Binance Futures Testnet Trading Bot  v1.0          ║
║       USDT-M Perpetual Futures                           ║
╚══════════════════════════════════════════════════════════╝{RESET}
""")


# ---------------------------------------------------------------------------
# Credential loader
# ---------------------------------------------------------------------------

def _load_credentials() -> tuple[str, str]:
    """
    Load API credentials from environment variables.

    Set them before running:
        export BINANCE_API_KEY="your_key"
        export BINANCE_API_SECRET="your_secret"
    """
    api_key    = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()

    if not api_key or not api_secret:
        print(f"{RED}{BOLD}Error:{RESET} API credentials not found in environment.\n")
        print("Please set the following environment variables:")
        print("  export BINANCE_API_KEY=\"<your testnet api key>\"")
        print("  export BINANCE_API_SECRET=\"<your testnet api secret>\"")
        sys.exit(1)

    return api_key, api_secret


# ---------------------------------------------------------------------------
# Sub-command handlers
# ---------------------------------------------------------------------------

def cmd_order(args: argparse.Namespace, client: BinanceFuturesClient) -> int:
    """Handle the 'order' sub-command."""
    # Validate all inputs together
    try:
        params = validate_order_params(
            symbol=args.symbol,
            side=args.side,
            order_type=args.type,
            quantity=args.qty,
            price=args.price,
            stop_price=getattr(args, "stop_price", None),
        )
    except ValidationError as exc:
        logger.error("Validation failed: %s", exc)
        print(f"\n{RED}{BOLD}Validation Error:{RESET} {exc}\n")
        return 1

    symbol     = params["symbol"]
    side       = params["side"]
    order_type = params["order_type"]
    quantity   = params["quantity"]
    price      = params["price"]
    stop_price = params["stop_price"]

    try:
        if order_type == "MARKET":
            place_market_order(client, symbol=symbol, side=side, quantity=quantity)

        elif order_type == "LIMIT":
            tif = getattr(args, "tif", "GTC") or "GTC"
            place_limit_order(
                client,
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=price,
                time_in_force=tif.upper(),
            )

        elif order_type == "STOP_MARKET":
            place_stop_market_order(
                client,
                symbol=symbol,
                side=side,
                quantity=quantity,
                stop_price=stop_price,
            )

    except (BinanceAPIError, BinanceNetworkError):
        return 1   # already logged and printed inside orders.py

    return 0


def cmd_account(args: argparse.Namespace, client: BinanceFuturesClient) -> int:
    """Print futures account balance summary."""
    print(f"\n{CYAN}{BOLD}  Fetching account information…{RESET}\n")
    try:
        data = client.get_account()
    except (BinanceAPIError, BinanceNetworkError) as exc:
        logger.error("Failed to fetch account: %s", exc)
        print(f"{RED}Error: {exc}{RESET}\n")
        return 1

    assets = [a for a in data.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    if not assets:
        print("  No assets with non-zero balance.\n")
        return 0

    print(f"  {'Asset':<10} {'Wallet Balance':<20} {'Unrealized PnL'}")
    print(f"  {'─'*8:<10} {'─'*18:<20} {'─'*14}")
    for a in assets:
        print(
            f"  {a['asset']:<10} {float(a['walletBalance']):<20.8f} "
            f"{float(a.get('unrealizedProfit', 0)):.8f}"
        )
    print()
    return 0


def _launch_interactive(client: BinanceFuturesClient) -> None:
    """Launch the interactive menu-driven CLI."""
    from bot.interactive_cli import run as interactive_run
    interactive_run(client)


def _launch_ui(args, client: BinanceFuturesClient) -> None:
    """Launch the web UI dashboard."""
    from bot.web_ui import run as web_run
    web_run(client, port=args.port, open_browser=not args.no_browser)


def cmd_open_orders(args: argparse.Namespace, client: BinanceFuturesClient) -> int:
    """List open orders."""
    symbol = args.symbol.strip().upper() if args.symbol else None
    label  = f" for {symbol}" if symbol else ""
    print(f"\n{CYAN}{BOLD}  Fetching open orders{label}…{RESET}\n")

    try:
        orders = client.get_open_orders(symbol=symbol)
    except (BinanceAPIError, BinanceNetworkError) as exc:
        logger.error("Failed to fetch open orders: %s", exc)
        print(f"{RED}Error: {exc}{RESET}\n")
        return 1

    if not orders:
        print("  No open orders found.\n")
        return 0

    header = f"  {'ID':<14} {'Symbol':<12} {'Side':<6} {'Type':<14} {'Qty':<12} {'Price':<14} Status"
    print(header)
    print(f"  {'─'*85}")
    for o in orders:
        print(
            f"  {o['orderId']:<14} {o['symbol']:<12} {o['side']:<6} "
            f"{o['type']:<14} {o['origQty']:<12} {o['price']:<14} {o['status']}"
        )
    print()
    return 0


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log verbosity (default: INFO)",
    )

    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    # ── order ────────────────────────────────────────────────────────────────
    order_p = sub.add_parser("order", help="Place a new futures order")
    order_p.add_argument("--symbol",     required=True, help="Trading pair, e.g. BTCUSDT")
    order_p.add_argument("--side",       required=True, choices=["BUY", "SELL"],
                         type=str.upper, help="Order side")
    order_p.add_argument("--type",       required=True,
                         choices=["MARKET", "LIMIT", "STOP_MARKET"],
                         type=str.upper, dest="type",
                         help="Order type")
    order_p.add_argument("--qty",        required=True, type=str, metavar="QUANTITY",
                         help="Order quantity")
    order_p.add_argument("--price",      default=None, type=str, metavar="PRICE",
                         help="Limit price (required for LIMIT orders)")
    order_p.add_argument("--stop-price", default=None, type=str, dest="stop_price",
                         metavar="STOP_PRICE",
                         help="Stop price (required for STOP_MARKET orders)")
    order_p.add_argument("--tif",        default="GTC",
                         choices=["GTC", "IOC", "FOK", "GTX"],
                         help="Time-in-force for LIMIT orders (default: GTC)")
    order_p.add_argument("--reduce-only", action="store_true", dest="reduce_only",
                         help="Mark order as reduce-only")

    # ── account ──────────────────────────────────────────────────────────────
    sub.add_parser("account", help="Show futures account balances")

    # ── open-orders ──────────────────────────────────────────────────────────
    oo_p = sub.add_parser("open-orders", help="List open orders")
    oo_p.add_argument("--symbol", default=None, help="Filter by symbol (optional)")

    # ── interactive ───────────────────────────────────────────────────────────
    sub.add_parser("interactive", help="Launch the interactive menu-driven interface")

    # ── ui ────────────────────────────────────────────────────────────────────
    ui_p = sub.add_parser("ui", help="Launch the lightweight web UI dashboard")
    ui_p.add_argument("--port", type=int, default=5000, help="Port to serve on (default: 5000)")
    ui_p.add_argument("--no-browser", action="store_true", help="Don't auto-open browser")

    return parser


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    _banner()
    parser  = _build_parser()
    args    = parser.parse_args()

    # Re-configure log level if user overrode via flag
    # (logging was already set up at module load; reconfigure console handler)
    import logging
    for h in logging.getLogger().handlers:
        if isinstance(h, logging.StreamHandler) and not isinstance(
            h, logging.FileHandler
        ):
            h.setLevel(getattr(logging, args.log_level, logging.INFO))

    logger.debug("Parsed arguments: %s", vars(args))

    api_key, api_secret = _load_credentials()

    try:
        client = BinanceFuturesClient(api_key=api_key, api_secret=api_secret)
    except ValueError as exc:
        print(f"{RED}Configuration error: {exc}{RESET}")
        sys.exit(1)

    dispatch = {
        "order":       cmd_order,
        "account":     cmd_account,
        "open-orders": cmd_open_orders,
        "interactive": lambda args, client: (_launch_interactive(client), 0)[1],
        "ui":          lambda args, client: (_launch_ui(args, client), 0)[1],
    }

    handler = dispatch.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    exit_code = handler(args, client)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
