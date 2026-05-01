"""
Order placement and display logic for the Binance Futures Trading Bot.

This module sits between the CLI layer (cli.py) and the raw API client
(client.py).  It:
  - accepts validated parameters
  - calls the client
  - pretty-prints request summaries and response details
  - re-raises errors with user-friendly messages
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# ANSI colour helpers (gracefully degraded when terminal lacks support)
# ---------------------------------------------------------------------------

RESET  = "\033[0m"
BOLD   = "\033[1m"
GREEN  = "\033[92m"
RED    = "\033[91m"
CYAN   = "\033[96m"
YELLOW = "\033[93m"
DIM    = "\033[2m"


def _c(text: str, color: str) -> str:
    return f"{color}{text}{RESET}"


# ---------------------------------------------------------------------------
# Pretty-print helpers
# ---------------------------------------------------------------------------

def _print_separator(char: str = "─", width: int = 60) -> None:
    print(_c(char * width, DIM))


def _print_header(title: str) -> None:
    _print_separator()
    print(_c(f"  {title}", BOLD + CYAN))
    _print_separator()


def _print_request_summary(
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Optional[Decimal],
    stop_price: Optional[Decimal],
) -> None:
    _print_header("ORDER REQUEST SUMMARY")
    side_color = GREEN if side == "BUY" else RED
    print(f"  Symbol     : {_c(symbol, BOLD)}")
    print(f"  Side       : {_c(side, side_color + BOLD)}")
    print(f"  Type       : {_c(order_type, YELLOW)}")
    print(f"  Quantity   : {quantity}")
    if price is not None:
        print(f"  Price      : {price}")
    if stop_price is not None:
        print(f"  Stop Price : {stop_price}")
    _print_separator()
    print()


def _print_order_response(response: dict) -> None:
    _print_header("ORDER RESPONSE")

    order_id     = response.get("orderId", "N/A")
    status       = response.get("status", "N/A")
    executed_qty = response.get("executedQty", "0")
    avg_price    = response.get("avgPrice", "N/A")
    orig_qty     = response.get("origQty", "N/A")
    symbol       = response.get("symbol", "N/A")
    side         = response.get("side", "N/A")
    order_type   = response.get("type", "N/A")
    time_ms      = response.get("updateTime", response.get("time", "N/A"))

    status_color = GREEN if status in ("FILLED", "NEW") else YELLOW

    print(f"  Order ID     : {_c(str(order_id), BOLD)}")
    print(f"  Symbol       : {symbol}")
    print(f"  Side         : {side}")
    print(f"  Type         : {order_type}")
    print(f"  Status       : {_c(status, status_color + BOLD)}")
    print(f"  Orig Qty     : {orig_qty}")
    print(f"  Executed Qty : {executed_qty}")
    print(f"  Avg Price    : {avg_price}")
    print(f"  Update Time  : {time_ms} ms")
    _print_separator()

    # Full JSON dump at debug level (logged, not printed)
    logger.debug("Full order response: %s", json.dumps(response, indent=2))


# ---------------------------------------------------------------------------
# Public order functions
# ---------------------------------------------------------------------------

def place_market_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: Decimal,
) -> dict:
    """
    Place a MARKET order and print a summary.

    Parameters
    ----------
    client   : authenticated BinanceFuturesClient
    symbol   : e.g. "BTCUSDT"
    side     : "BUY" or "SELL"
    quantity : positive Decimal

    Returns
    -------
    The raw API response dict.
    """
    _print_request_summary(symbol, side, "MARKET", quantity, None, None)

    try:
        response = client.place_order(
            symbol=symbol,
            side=side,
            order_type="MARKET",
            quantity=str(quantity),
        )
    except BinanceAPIError as exc:
        logger.error("API error placing MARKET order: %s", exc)
        print(_c(f"\n  ✗ Order FAILED: {exc}\n", RED + BOLD))
        raise
    except BinanceNetworkError as exc:
        logger.error("Network error placing MARKET order: %s", exc)
        print(_c(f"\n  ✗ Network error: {exc}\n", RED + BOLD))
        raise

    _print_order_response(response)
    print(_c("  ✓ MARKET order placed successfully!\n", GREEN + BOLD))
    logger.info(
        "MARKET order success | orderId=%s status=%s executedQty=%s avgPrice=%s",
        response.get("orderId"),
        response.get("status"),
        response.get("executedQty"),
        response.get("avgPrice"),
    )
    return response


def place_limit_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    time_in_force: str = "GTC",
) -> dict:
    """
    Place a LIMIT order and print a summary.
    """
    _print_request_summary(symbol, side, "LIMIT", quantity, price, None)

    try:
        response = client.place_order(
            symbol=symbol,
            side=side,
            order_type="LIMIT",
            quantity=str(quantity),
            price=str(price),
            time_in_force=time_in_force,
        )
    except BinanceAPIError as exc:
        logger.error("API error placing LIMIT order: %s", exc)
        print(_c(f"\n  ✗ Order FAILED: {exc}\n", RED + BOLD))
        raise
    except BinanceNetworkError as exc:
        logger.error("Network error placing LIMIT order: %s", exc)
        print(_c(f"\n  ✗ Network error: {exc}\n", RED + BOLD))
        raise

    _print_order_response(response)
    print(_c("  ✓ LIMIT order placed successfully!\n", GREEN + BOLD))
    logger.info(
        "LIMIT order success | orderId=%s status=%s price=%s qty=%s",
        response.get("orderId"),
        response.get("status"),
        price,
        quantity,
    )
    return response


def place_stop_market_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    quantity: Decimal,
    stop_price: Decimal,
) -> dict:
    """
    Place a STOP_MARKET order (bonus order type).

    A stop-market order becomes a market order once the stop price is touched.
    Useful for stop-loss placement.
    """
    _print_request_summary(symbol, side, "STOP_MARKET", quantity, None, stop_price)

    try:
        response = client.place_order(
            symbol=symbol,
            side=side,
            order_type="STOP_MARKET",
            quantity=str(quantity),
            stop_price=str(stop_price),
        )
    except BinanceAPIError as exc:
        logger.error("API error placing STOP_MARKET order: %s", exc)
        print(_c(f"\n  ✗ Order FAILED: {exc}\n", RED + BOLD))
        raise
    except BinanceNetworkError as exc:
        logger.error("Network error placing STOP_MARKET order: %s", exc)
        print(_c(f"\n  ✗ Network error: {exc}\n", RED + BOLD))
        raise

    _print_order_response(response)
    print(_c("  ✓ STOP_MARKET order placed successfully!\n", GREEN + BOLD))
    logger.info(
        "STOP_MARKET order success | orderId=%s stopPrice=%s qty=%s",
        response.get("orderId"),
        stop_price,
        quantity,
    )
    return response
