#!/usr/bin/env python3
"""
Enhanced interactive CLI for the Binance Futures Trading Bot.
Provides a menu-driven interface with prompts, validation messages,
and a rich terminal experience.

Usage:  python -m bot.interactive_cli
    or: python cli.py interactive
"""

from __future__ import annotations

import os
import sys
import time
from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.orders import place_market_order, place_limit_order, place_stop_market_order
from bot.validators import validate_symbol, validate_side, validate_order_type, \
    validate_quantity, validate_price, ValidationError
from bot.logging_config import get_logger

logger = get_logger(__name__)

# ── ANSI ────────────────────────────────────────────────────────────────────
R  = "\033[0m"
BOLD = "\033[1m"
DIM  = "\033[2m"
CYN  = "\033[96m"
GRN  = "\033[92m"
RED  = "\033[91m"
YLW  = "\033[93m"
MAG  = "\033[95m"
WHT  = "\033[97m"

def c(text, *codes): return "".join(codes) + str(text) + R
def sep(char="─", w=62): print(c(char * w, DIM))
def blank(): print()


# ── Prompt helpers ───────────────────────────────────────────────────────────

def prompt(label: str, hint: str = "", default: str = "") -> str:
    """Show a styled prompt and return stripped input."""
    hint_str  = f" {c('('+hint+')', DIM)}" if hint else ""
    dflt_str  = f" {c('['+default+']', YLW)}" if default else ""
    sys.stdout.write(f"  {c('▸', CYN)} {c(label, BOLD)}{hint_str}{dflt_str}: ")
    sys.stdout.flush()
    try:
        value = input().strip()
    except (EOFError, KeyboardInterrupt):
        blank()
        raise KeyboardInterrupt
    return value if value else default


def prompt_choice(label: str, choices: list[str], default: str = "") -> str:
    """Show numbered choices and return the selected value."""
    blank()
    print(f"  {c(label, BOLD + CYN)}")
    for i, ch in enumerate(choices, 1):
        marker = c("●", GRN) if ch == default else c("○", DIM)
        print(f"    {marker} {c(str(i), YLW)}. {ch}")
    blank()

    while True:
        raw = prompt("Enter number", hint=f"1-{len(choices)}", default=str(choices.index(default)+1) if default in choices else "1")
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        # Also accept direct text input
        upper = raw.upper()
        if upper in [c.upper() for c in choices]:
            return upper
        print(f"  {c('✗', RED)} Please enter a number between 1 and {len(choices)}.")


def prompt_validated(label: str, validator, hint: str = "", default: str = ""):
    """Prompt repeatedly until validator passes."""
    while True:
        raw = prompt(label, hint=hint, default=default)
        if not raw:
            print(f"  {c('✗', RED)} This field is required.")
            continue
        try:
            return validator(raw)
        except (ValidationError, ValueError) as exc:
            print(f"  {c('✗ Invalid:', RED)} {exc}")


def confirm(question: str) -> bool:
    """Ask a yes/no question."""
    raw = prompt(question, hint="y/n", default="y")
    return raw.lower() in ("y", "yes", "")


# ── Screens ──────────────────────────────────────────────────────────────────

def clear():
    os.system("cls" if os.name == "nt" else "clear")


def banner():
    print(c("""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║        ₿  BINANCE FUTURES TRADING BOT  ₿                    ║
║           Interactive Console  v1.0                          ║
║           USDT-M Perpetual Futures Testnet                   ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
""", CYN + BOLD))


def main_menu() -> str:
    sep()
    print(c("  MAIN MENU", BOLD + WHT))
    sep()
    options = [
        ("1", "Place a New Order",        "📋"),
        ("2", "View Account Balance",     "💰"),
        ("3", "View Open Orders",         "📂"),
        ("4", "Quick Order (BTC Market)", "⚡"),
        ("5", "Exit",                     "🚪"),
    ]
    for key, label, icon in options:
        print(f"    {c(key, YLW + BOLD)}.  {icon}  {label}")
    sep()
    blank()
    choice = prompt("Select option", hint="1-5")
    return choice.strip()


def spinner(msg: str, duration: float = 0.8):
    """Brief animated spinner."""
    frames = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    end = time.time() + duration
    i = 0
    while time.time() < end:
        sys.stdout.write(f"\r  {c(frames[i % len(frames)], CYN)} {msg} ")
        sys.stdout.flush()
        time.sleep(0.08)
        i += 1
    sys.stdout.write("\r" + " " * (len(msg) + 10) + "\r")
    sys.stdout.flush()


# ── Order placement flow ──────────────────────────────────────────────────────

def flow_place_order(client: BinanceFuturesClient):
    """Interactive multi-step order placement."""
    clear()
    banner()
    sep()
    print(c("  PLACE NEW ORDER", BOLD + CYN))
    sep()
    blank()

    # Step 1 — Symbol
    print(c("  STEP 1 of 4  —  Symbol", DIM))
    symbol = prompt_validated(
        "Trading pair", validate_symbol,
        hint="e.g. BTCUSDT, ETHUSDT, SOLUSDT", default="BTCUSDT"
    )
    blank()

    # Step 2 — Side
    print(c("  STEP 2 of 4  —  Side", DIM))
    side_raw = prompt_choice("Order side", ["BUY", "SELL"], default="BUY")
    side = side_raw.upper()
    blank()

    # Step 3 — Order type
    print(c("  STEP 3 of 4  —  Order Type", DIM))
    order_type = prompt_choice(
        "Order type",
        ["MARKET", "LIMIT", "STOP_MARKET"],
        default="MARKET"
    )
    blank()

    # Step 4 — Quantity & price
    print(c("  STEP 4 of 4  —  Size & Price", DIM))
    quantity = prompt_validated(
        "Quantity", validate_quantity,
        hint="e.g. 0.001 for BTC"
    )

    price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None

    if order_type == "LIMIT":
        price = prompt_validated(
            "Limit price (USDT)", validate_price,
            hint="e.g. 60000"
        )
    elif order_type == "STOP_MARKET":
        stop_price = prompt_validated(
            "Stop price (USDT)", validate_price,
            hint="triggers market order at this price"
        )

    # Confirm
    blank()
    sep()
    print(c("  ORDER PREVIEW", BOLD + WHT))
    sep()
    side_color = GRN if side == "BUY" else RED
    print(f"  Symbol     : {c(symbol, BOLD)}")
    print(f"  Side       : {c(side, side_color + BOLD)}")
    print(f"  Type       : {c(order_type, YLW)}")
    print(f"  Quantity   : {quantity}")
    if price:      print(f"  Price      : {price} USDT")
    if stop_price: print(f"  Stop Price : {stop_price} USDT")
    sep()
    blank()

    if not confirm("Confirm and submit order?"):
        print(c("\n  ✗ Order cancelled.\n", YLW))
        return

    blank()
    spinner("Submitting order to Binance Futures Testnet…", 1.0)

    try:
        if order_type == "MARKET":
            place_market_order(client, symbol=symbol, side=side, quantity=quantity)
        elif order_type == "LIMIT":
            place_limit_order(client, symbol=symbol, side=side, quantity=quantity, price=price)
        elif order_type == "STOP_MARKET":
            place_stop_market_order(client, symbol=symbol, side=side, quantity=quantity, stop_price=stop_price)
    except (BinanceAPIError, BinanceNetworkError):
        pass  # already printed inside orders.py

    blank()
    prompt("Press Enter to continue…")


def flow_account(client: BinanceFuturesClient):
    clear()
    banner()
    sep()
    print(c("  ACCOUNT BALANCE", BOLD + CYN))
    sep()
    blank()
    spinner("Fetching account info…", 0.6)
    try:
        data   = client.get_account()
        assets = [a for a in data.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
        blank()
        if not assets:
            print(c("  No assets with non-zero balance.", DIM))
        else:
            print(f"  {c('Asset',-10):<22} {c('Wallet Balance',-20):<30} {c('Unrealised PnL', DIM)}")
            sep()
            for a in assets:
                bal  = float(a["walletBalance"])
                pnl  = float(a.get("unrealizedProfit", 0))
                pnl_c = GRN if pnl >= 0 else RED
                print(f"  {c(a['asset'], BOLD):<22} {bal:<30.8f} {c(f'{pnl:+.8f}', pnl_c)}")
        blank()
        total = data.get("totalWalletBalance", "?")
        print(f"  {c('Total Wallet Balance:', BOLD)} {c(total + ' USDT', GRN + BOLD)}")
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(c(f"  ✗ Error: {exc}", RED))
    blank()
    prompt("Press Enter to continue…")


def flow_open_orders(client: BinanceFuturesClient):
    clear()
    banner()
    sep()
    print(c("  OPEN ORDERS", BOLD + CYN))
    sep()
    blank()
    raw = prompt("Filter by symbol?", hint="leave blank for all", default="")
    symbol = raw.strip().upper() or None
    blank()
    spinner("Fetching open orders…", 0.5)
    try:
        orders = client.get_open_orders(symbol=symbol)
        blank()
        if not orders:
            print(c("  No open orders found.", DIM))
        else:
            print(f"  {c('ID',-14):<20} {c('Symbol',-10):<16} {c('Side',-6):<12} "
                  f"{c('Type',-12):<18} {c('Qty',-10):<16} {c('Price',-12):<18} Status")
            sep()
            for o in orders:
                side_c = GRN if o["side"] == "BUY" else RED
                print(
                    f"  {str(o['orderId']):<20} {o['symbol']:<16} "
                    f"{c(o['side'], side_c):<12} {o['type']:<18} "
                    f"{o['origQty']:<16} {o['price']:<18} {o['status']}"
                )
    except (BinanceAPIError, BinanceNetworkError) as exc:
        print(c(f"  ✗ Error: {exc}", RED))
    blank()
    prompt("Press Enter to continue…")


def flow_quick_order(client: BinanceFuturesClient):
    """One-click BTCUSDT market buy of 0.001."""
    clear()
    banner()
    sep()
    print(c("  ⚡ QUICK ORDER — BTCUSDT MARKET BUY 0.001", BOLD + CYN))
    sep()
    blank()
    if not confirm("Place BTCUSDT MARKET BUY 0.001 now?"):
        return
    blank()
    spinner("Executing quick order…", 0.8)
    try:
        place_market_order(client, symbol="BTCUSDT", side="BUY", quantity=Decimal("0.001"))
    except (BinanceAPIError, BinanceNetworkError):
        pass
    blank()
    prompt("Press Enter to continue…")


# ── Entry point ───────────────────────────────────────────────────────────────

def run(client: BinanceFuturesClient):
    """Main interactive loop."""
    while True:
        clear()
        banner()
        try:
            choice = main_menu()
        except KeyboardInterrupt:
            break

        if choice == "1":
            flow_place_order(client)
        elif choice == "2":
            flow_account(client)
        elif choice == "3":
            flow_open_orders(client)
        elif choice == "4":
            flow_quick_order(client)
        elif choice == "5":
            break
        else:
            print(c("\n  ✗ Invalid option. Please choose 1-5.\n", RED))
            time.sleep(1)

    clear()
    print(c("\n  Goodbye! Happy trading. 👋\n", CYN + BOLD))


if __name__ == "__main__":
    from bot.logging_config import setup_logging
    setup_logging()
    api_key    = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()
    if not api_key:
        print(c("ERROR: Set BINANCE_API_KEY and BINANCE_API_SECRET first.", RED))
        sys.exit(1)
    client = BinanceFuturesClient(api_key=api_key, api_secret=api_secret)
    run(client)
