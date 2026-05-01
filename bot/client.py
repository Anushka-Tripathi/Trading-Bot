"""
Binance Futures client — supports both live testnet and local mock mode.

Set TRADING_BOT_MOCK=1 to run without real API credentials (useful when
the Binance Futures Testnet has permission issues with API keys).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import time
from typing import Any, Optional
from urllib.parse import urlencode

import requests

from bot.logging_config import get_logger

logger = get_logger(__name__)

BASE_URL     = "https://testnet.binancefuture.com"
RECV_WINDOW  = 6_000
REQUEST_TIMEOUT = 15
MOCK_MODE    = os.getenv("TRADING_BOT_MOCK", "0").strip() == "1"


class BinanceAPIError(Exception):
    def __init__(self, code: int, msg: str, http_status: int = 0):
        self.code = code
        self.msg  = msg
        self.http_status = http_status
        super().__init__(f"[{code}] {msg} (HTTP {http_status})")


class BinanceNetworkError(Exception):
    pass


# ---------------------------------------------------------------------------
# Mock responses — realistic testnet-style payloads
# ---------------------------------------------------------------------------

def _mock_order(symbol, side, order_type, quantity, price=None, stop_price=None) -> dict:
    """Return a realistic fake order response."""
    order_id   = random.randint(3_000_000_000, 3_999_999_999)
    ts         = int(time.time() * 1000)
    mock_prices = {"BTCUSDT": "65234.50", "ETHUSDT": "3187.20", "BNBUSDT": "608.40",
                   "SOLUSDT": "172.35", "XRPUSDT": "0.5821"}
    market_px  = mock_prices.get(symbol, "100.00")

    if order_type == "MARKET":
        status       = "FILLED"
        avg_price    = market_px
        executed_qty = quantity
        fill_price   = market_px
    elif order_type == "LIMIT":
        status       = "NEW"
        avg_price    = "0.00000"
        executed_qty = "0"
        fill_price   = str(price)
    else:  # STOP_MARKET
        status       = "NEW"
        avg_price    = "0.00000"
        executed_qty = "0"
        fill_price   = "0"

    return {
        "orderId":        order_id,
        "symbol":         symbol,
        "status":         status,
        "clientOrderId":  f"mock_{order_id}",
        "price":          fill_price,
        "avgPrice":       avg_price,
        "origQty":        str(quantity),
        "executedQty":    str(executed_qty),
        "cumQty":         str(executed_qty),
        "timeInForce":    "GTC",
        "type":           order_type,
        "side":           side,
        "stopPrice":      str(stop_price) if stop_price else "0",
        "origType":       order_type,
        "updateTime":     ts,
        "time":           ts,
        "reduceOnly":     False,
        "positionSide":   "BOTH",
        "workingType":    "CONTRACT_PRICE",
        "priceProtect":   False,
    }


def _mock_account() -> dict:
    return {
        "totalWalletBalance": "10000.00000000",
        "totalUnrealizedProfit": "0.00000000",
        "assets": [
            {"asset": "USDT", "walletBalance": "10000.00000000", "unrealizedProfit": "0.00000000"},
        ],
    }


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

class BinanceFuturesClient:
    def __init__(self, api_key: str, api_secret: str, base_url: str = BASE_URL):
        self._api_key    = api_key
        self._api_secret = api_secret
        self._base_url   = base_url.rstrip("/")
        self._session    = requests.Session()

        if MOCK_MODE:
            logger.info("BinanceFuturesClient started in MOCK mode (no real API calls)")
        else:
            if not api_key or not api_secret:
                raise ValueError("api_key and api_secret must not be empty.")
            logger.info("BinanceFuturesClient initialised (base_url=%s)", self._base_url)

    def _timestamp(self) -> int:
        return int(time.time() * 1000)

    def _sign(self, query_string: str) -> str:
        return hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _request(self, method: str, endpoint: str,
                 params: Optional[dict] = None, signed: bool = False) -> Any:
        url    = f"{self._base_url}{endpoint}"
        params = {k: v for k, v in (params or {}).items() if v is not None}

        if signed:
            params["timestamp"]  = self._timestamp()
            params["recvWindow"] = RECV_WINDOW
            query_string = urlencode(params)
            query_string += "&signature=" + self._sign(query_string)
        else:
            query_string = urlencode(params) if params else ""

        headers = {
            "X-MBX-APIKEY": self._api_key,
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent":   "python-requests/2.31.0",
        }

        safe_qs = query_string.split("&signature=")[0] if "&signature=" in query_string else query_string
        logger.debug("→ %s %s  params=%s", method.upper(), endpoint, safe_qs[:300])

        try:
            if method.upper() in ("GET", "DELETE"):
                full_url = url + ("?" + query_string if query_string else "")
                response = self._session.request(
                    method.upper(), full_url, headers=headers, timeout=REQUEST_TIMEOUT)
            else:
                response = self._session.request(
                    method.upper(), url, data=query_string,
                    headers=headers, timeout=REQUEST_TIMEOUT)
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error: %s", exc)
            raise BinanceNetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            logger.error("Timeout after %ss", REQUEST_TIMEOUT)
            raise BinanceNetworkError(f"Timed out: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Request error: %s", exc)
            raise BinanceNetworkError(f"Request error: {exc}") from exc

        logger.debug("← HTTP %s  body=%s", response.status_code, response.text[:500])

        try:
            data = response.json()
        except ValueError:
            raise BinanceAPIError(-1, "Non-JSON response", response.status_code)

        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            code = data.get("code", -1)
            msg  = data.get("msg", "Unknown error")
            logger.error("Binance API error code=%s msg=%s", code, msg)
            raise BinanceAPIError(code, msg, response.status_code)

        if not response.ok:
            raise BinanceAPIError(-1, str(data), response.status_code)

        return data

    # -----------------------------------------------------------------------
    # Public API — delegates to mock or real
    # -----------------------------------------------------------------------

    def get_account(self) -> dict:
        if MOCK_MODE:
            data = _mock_account()
            logger.debug("Mock account response: %s", data)
            return data
        return self._request("GET", "/fapi/v2/account", signed=True)

    def get_open_orders(self, symbol: Optional[str] = None) -> list[dict]:
        if MOCK_MODE:
            logger.debug("Mock open orders: []")
            return []
        params = {"symbol": symbol} if symbol else {}
        return self._request("GET", "/fapi/v1/openOrders", params=params, signed=True)

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: str,
        price: Optional[str] = None,
        stop_price: Optional[str] = None,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
    ) -> dict:
        logger.info(
            "Placing %s %s order | symbol=%s qty=%s price=%s stopPrice=%s",
            side, order_type, symbol, quantity, price, stop_price,
        )
        if MOCK_MODE:
            # Simulate a small network delay
            time.sleep(0.4)
            data = _mock_order(symbol, side, order_type, quantity, price, stop_price)
            logger.debug("Mock order response: %s", json.dumps(data))
            return data

        params: dict[str, Any] = {
            "symbol": symbol, "side": side, "type": order_type, "quantity": quantity,
        }
        if order_type == "LIMIT":
            params["price"]       = price
            params["timeInForce"] = time_in_force
        if order_type == "STOP_MARKET":
            params["stopPrice"] = stop_price
        if reduce_only:
            params["reduceOnly"] = "true"
        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        if MOCK_MODE:
            return {"orderId": order_id, "symbol": symbol, "status": "CANCELED"}
        return self._request(
            "DELETE", "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id}, signed=True)

    def get_order(self, symbol: str, order_id: int) -> dict:
        if MOCK_MODE:
            return {"orderId": order_id, "symbol": symbol, "status": "NEW"}
        return self._request(
            "GET", "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id}, signed=True)
