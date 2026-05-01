"""
Input validation for the Binance Futures Trading Bot.
All validation is centralised here so both CLI and programmatic callers share
the same rules.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional

from bot.logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}

# Binance symbol format: 2-10 uppercase letters + "USDT" / "BUSD" / "BTC" etc.
SYMBOL_RE = re.compile(r"^[A-Z]{2,12}$")

# Minimum / maximum quantity guards (very loose — real limits differ per symbol)
MIN_QTY = Decimal("0.000001")
MAX_QTY = Decimal("1_000_000")

# Minimum positive price
MIN_PRICE = Decimal("0.000001")


# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------

class ValidationError(ValueError):
    """Raised when user-supplied input fails validation."""


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------

def validate_symbol(symbol: str) -> str:
    """Return the upper-cased symbol or raise ValidationError."""
    if not symbol:
        raise ValidationError("Symbol cannot be empty.")
    symbol = symbol.strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise ValidationError(
            f"Invalid symbol '{symbol}'. "
            "Must be 2-12 uppercase letters, e.g. BTCUSDT."
        )
    logger.debug("Symbol validated: %s", symbol)
    return symbol


def validate_side(side: str) -> str:
    """Return upper-cased side ('BUY' or 'SELL') or raise ValidationError."""
    if not side:
        raise ValidationError("Side cannot be empty.")
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    logger.debug("Side validated: %s", side)
    return side


def validate_order_type(order_type: str) -> str:
    """Return upper-cased order type or raise ValidationError."""
    if not order_type:
        raise ValidationError("Order type cannot be empty.")
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    logger.debug("Order type validated: %s", order_type)
    return order_type


def validate_quantity(quantity: str | float | Decimal) -> Decimal:
    """Return a positive Decimal quantity or raise ValidationError."""
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValidationError(f"Invalid quantity '{quantity}'. Must be a number.")
    if qty <= 0:
        raise ValidationError(f"Quantity must be positive, got {qty}.")
    if qty < MIN_QTY:
        raise ValidationError(
            f"Quantity {qty} is below the minimum allowed ({MIN_QTY})."
        )
    if qty > MAX_QTY:
        raise ValidationError(
            f"Quantity {qty} exceeds the maximum allowed ({MAX_QTY})."
        )
    logger.debug("Quantity validated: %s", qty)
    return qty


def validate_price(price: Optional[str | float | Decimal]) -> Optional[Decimal]:
    """
    Return a positive Decimal price, or None if price is None/empty.
    Raises ValidationError for invalid non-None prices.
    """
    if price is None or str(price).strip() == "":
        return None
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValidationError(f"Invalid price '{price}'. Must be a number.")
    if p <= 0:
        raise ValidationError(f"Price must be positive, got {p}.")
    if p < MIN_PRICE:
        raise ValidationError(
            f"Price {p} is below the minimum allowed ({MIN_PRICE})."
        )
    logger.debug("Price validated: %s", p)
    return p


def validate_stop_price(stop_price: Optional[str | float | Decimal]) -> Optional[Decimal]:
    """Alias of validate_price, used for stop-price fields."""
    result = validate_price(stop_price)
    if result is not None:
        logger.debug("Stop price validated: %s", result)
    return result


# ---------------------------------------------------------------------------
# Composite validator (validates a full order payload)
# ---------------------------------------------------------------------------

def validate_order_params(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float | Decimal,
    price: Optional[str | float | Decimal] = None,
    stop_price: Optional[str | float | Decimal] = None,
) -> dict:
    """
    Validate all order parameters at once.

    Returns a cleaned dict ready for the API layer.
    Raises ValidationError describing the first problem found.
    """
    errors = []

    def _try(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValidationError as exc:
            errors.append(str(exc))
            return None

    clean_symbol    = _try(validate_symbol, symbol)
    clean_side      = _try(validate_side, side)
    clean_type      = _try(validate_order_type, order_type)
    clean_qty       = _try(validate_quantity, quantity)
    clean_price     = _try(validate_price, price)
    clean_stop      = _try(validate_stop_price, stop_price)

    # Cross-field rules
    if clean_type == "LIMIT" and clean_price is None and not errors:
        errors.append("Price is required for LIMIT orders.")
    if clean_type == "STOP_MARKET" and clean_stop is None and not errors:
        errors.append("Stop price is required for STOP_MARKET orders.")
    if clean_type == "MARKET" and clean_price is not None and not errors:
        logger.warning(
            "Price supplied for a MARKET order — it will be ignored by the exchange."
        )

    if errors:
        raise ValidationError(" | ".join(errors))

    return {
        "symbol":     clean_symbol,
        "side":       clean_side,
        "order_type": clean_type,
        "quantity":   clean_qty,
        "price":      clean_price,
        "stop_price": clean_stop,
    }
