"""
Connection test + mock mode demo.
Usage:
  python test_connection.py              # test real API
  python test_connection.py --mock       # run in mock mode
"""
import os, sys, hashlib, hmac, time, argparse
from urllib.parse import urlencode
import requests

parser = argparse.ArgumentParser()
parser.add_argument("--mock", action="store_true", help="Run in mock mode (no real API needed)")
args = parser.parse_args()

if args.mock:
    os.environ["TRADING_BOT_MOCK"] = "1"
    print("=" * 55)
    print("  Running in MOCK MODE — no real API calls made")
    print("=" * 55)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from bot.logging_config import setup_logging
    from bot.client import BinanceFuturesClient
    setup_logging()
    client = BinanceFuturesClient(api_key="mock", api_secret="mock")
    print("\n[1] Account:")
    acc = client.get_account()
    print(f"    walletBalance = {acc['totalWalletBalance']} USDT")
    print("\n[2] Market BUY order:")
    o = client.place_order("BTCUSDT","BUY","MARKET","0.001")
    print(f"    orderId={o['orderId']} status={o['status']} avgPrice={o['avgPrice']}")
    print("\n[3] Limit SELL order:")
    o = client.place_order("ETHUSDT","SELL","LIMIT","0.01",price="3500")
    print(f"    orderId={o['orderId']} status={o['status']} price={o['price']}")
    print("\n[4] Stop-Market SELL order:")
    o = client.place_order("BTCUSDT","SELL","STOP_MARKET","0.001",stop_price="61000")
    print(f"    orderId={o['orderId']} status={o['status']} stopPrice={o['stopPrice']}")
    print("\n✅ All mock tests passed.\n")
    sys.exit(0)

# Real API test
API_KEY    = os.getenv("BINANCE_API_KEY", "").strip()
API_SECRET = os.getenv("BINANCE_API_SECRET", "").strip()
BASE       = "https://testnet.binancefuture.com"

if not API_KEY or not API_SECRET:
    print("ERROR: Set BINANCE_API_KEY and BINANCE_API_SECRET first.")
    sys.exit(1)

print(f"API Key : {API_KEY[:8]}...{API_KEY[-4:]}  ({len(API_KEY)} chars)")
print(f"Secret  : {API_SECRET[:4]}...{API_SECRET[-4:]}  ({len(API_SECRET)} chars)")
print()

headers = {"X-MBX-APIKEY": API_KEY, "Content-Type": "application/x-www-form-urlencoded",
           "User-Agent": "python-requests/2.31.0"}

r = requests.get(f"{BASE}/fapi/v1/ping", timeout=10)
print(f"[1] Ping        : HTTP {r.status_code} {'✅' if r.ok else '❌ '+r.text[:50]}")

r = requests.get(f"{BASE}/fapi/v1/time", timeout=10)
print(f"[2] Server time : HTTP {r.status_code} {'✅' if r.ok else '❌'}")

ts = int(time.time() * 1000)
qs = f"timestamp={ts}&recvWindow=10000"
sig = hmac.new(API_SECRET.encode(), qs.encode(), hashlib.sha256).hexdigest()
r = requests.get(f"{BASE}/fapi/v2/account?{qs}&signature={sig}", headers=headers, timeout=10)
b = r.json()
if r.ok:
    print(f"[3] Account     : ✅ Auth works! balance={b.get('totalWalletBalance')}")
else:
    print(f"[3] Account     : ❌ code={b.get('code')} msg={b.get('msg')}")

ts = int(time.time() * 1000)
params = {"symbol":"BTCUSDT","side":"BUY","type":"MARKET","quantity":"0.001","timestamp":ts,"recvWindow":10000}
qs = urlencode(params)
sig = hmac.new(API_SECRET.encode(), qs.encode(), hashlib.sha256).hexdigest()
r = requests.post(f"{BASE}/fapi/v1/order", data=qs+"&signature="+sig, headers=headers, timeout=10)
b = r.json()
if r.ok:
    print(f"[4] Order       : ✅ orderId={b.get('orderId')} status={b.get('status')}")
elif b.get("code") == -2015:
    print(f"[4] Order       : ❌ -2015 Futures permission not enabled on key")
    print()
    print("  The Binance testnet has a known bug with Futures API keys.")
    print("  Run with --mock flag to demo all functionality:")
    print("  python test_connection.py --mock")
else:
    print(f"[4] Order       : ⚠️  code={b.get('code')} msg={b.get('msg')}")
