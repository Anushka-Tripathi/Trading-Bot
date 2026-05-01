#!/usr/bin/env python3
"""
Lightweight web UI for the Binance Futures Trading Bot.
Serves a single-page dashboard on http://localhost:5000

Usage:  python -m bot.web_ui
    or: python cli.py ui
"""

from __future__ import annotations

import json
import os
import threading
import time
import webbrowser
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.orders import place_market_order, place_limit_order, place_stop_market_order
from bot.validators import validate_order_params, ValidationError
from bot.logging_config import get_logger

logger = get_logger(__name__)

PORT = 5000
_client: BinanceFuturesClient = None  # set by run()

# ---------------------------------------------------------------------------
# HTML — single-file dashboard
# ---------------------------------------------------------------------------

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Binance Futures Bot</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@400;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --bg:      #0a0d14;
    --surface: #111520;
    --card:    #161b28;
    --border:  #1e2535;
    --accent:  #f0b90b;
    --buy:     #0ecb81;
    --sell:    #f6465d;
    --text:    #e8eaf0;
    --muted:   #5a6180;
    --font-display: 'Syne', sans-serif;
    --font-mono:    'Space Mono', monospace;
  }
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: var(--font-mono);
    font-size: 13px;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }

  /* ── Header ── */
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 18px 32px;
    border-bottom: 1px solid var(--border);
    background: var(--surface);
    position: sticky; top: 0; z-index: 100;
  }
  .logo {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: var(--accent);
  }
  .logo span { color: var(--text); }
  .status-dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--buy);
    box-shadow: 0 0 8px var(--buy);
    animation: pulse 2s infinite;
    display: inline-block;
    margin-right: 8px;
  }
  @keyframes pulse {
    0%,100% { opacity:1; } 50% { opacity:.4; }
  }
  .status-label { color: var(--muted); font-size: 11px; }

  /* ── Layout ── */
  .main { display: grid; grid-template-columns: 380px 1fr; gap: 0; flex: 1; }

  /* ── Panel ── */
  .panel {
    background: var(--surface);
    border-right: 1px solid var(--border);
    padding: 28px 24px;
    display: flex;
    flex-direction: column;
    gap: 24px;
  }
  .panel-title {
    font-family: var(--font-display);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 4px;
  }

  /* ── Form elements ── */
  .field { display: flex; flex-direction: column; gap: 6px; }
  label { font-size: 11px; color: var(--muted); letter-spacing: 1px; text-transform: uppercase; }
  input, select {
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--text);
    font-family: var(--font-mono);
    font-size: 13px;
    padding: 10px 14px;
    border-radius: 6px;
    outline: none;
    transition: border-color .2s, box-shadow .2s;
    width: 100%;
  }
  input:focus, select:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(240,185,11,.12);
  }
  select option { background: var(--card); }

  /* ── Side toggle ── */
  .side-toggle { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .side-btn {
    padding: 12px;
    border: 1px solid var(--border);
    border-radius: 6px;
    cursor: pointer;
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1px;
    transition: all .2s;
    background: var(--card);
    color: var(--muted);
  }
  .side-btn.buy.active  { background: rgba(14,203,129,.15); border-color: var(--buy);  color: var(--buy); }
  .side-btn.sell.active { background: rgba(246,70,93,.15);  border-color: var(--sell); color: var(--sell); }
  .side-btn:hover { border-color: var(--muted); }

  /* ── Submit button ── */
  .submit-btn {
    padding: 14px;
    border: none;
    border-radius: 6px;
    cursor: pointer;
    font-family: var(--font-display);
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 1px;
    transition: all .2s;
    width: 100%;
    margin-top: 4px;
  }
  .submit-btn.buy  { background: var(--buy);  color: #000; }
  .submit-btn.sell { background: var(--sell); color: #fff; }
  .submit-btn:hover { filter: brightness(1.1); transform: translateY(-1px); }
  .submit-btn:active { transform: translateY(0); }
  .submit-btn:disabled { opacity: .5; cursor: not-allowed; transform: none; }

  /* ── Right panel ── */
  .right { padding: 28px 32px; display: flex; flex-direction: column; gap: 28px; overflow-y: auto; }

  /* ── Stat cards ── */
  .stats-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
  .stat-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 18px 20px;
  }
  .stat-label { font-size: 10px; color: var(--muted); letter-spacing: 1.5px; text-transform: uppercase; margin-bottom: 8px; }
  .stat-value { font-family: var(--font-display); font-size: 22px; font-weight: 800; color: var(--accent); }
  .stat-sub   { font-size: 10px; color: var(--muted); margin-top: 4px; }

  /* ── Order log ── */
  .log-header {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 12px;
  }
  .log-title { font-family: var(--font-display); font-size: 13px; font-weight: 700; }
  .clear-btn {
    font-family: var(--font-mono); font-size: 10px; color: var(--muted);
    background: none; border: 1px solid var(--border); border-radius: 4px;
    padding: 4px 10px; cursor: pointer; transition: .2s;
  }
  .clear-btn:hover { border-color: var(--muted); color: var(--text); }
  .log-container {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .log-empty {
    padding: 40px; text-align: center; color: var(--muted);
    font-size: 12px; line-height: 2;
  }
  .log-entry {
    padding: 14px 18px;
    border-bottom: 1px solid var(--border);
    display: grid;
    grid-template-columns: auto 1fr auto auto;
    align-items: center;
    gap: 16px;
    animation: slideIn .3s ease;
  }
  .log-entry:last-child { border-bottom: none; }
  @keyframes slideIn { from { opacity:0; transform:translateY(-6px); } to { opacity:1; transform:none; } }
  .log-badge {
    font-family: var(--font-display);
    font-size: 10px; font-weight: 700;
    padding: 3px 8px; border-radius: 4px;
    letter-spacing: .5px;
  }
  .badge-buy  { background: rgba(14,203,129,.2); color: var(--buy);  }
  .badge-sell { background: rgba(246,70,93,.2);  color: var(--sell); }
  .log-details { line-height: 1.7; }
  .log-symbol { font-weight: 700; color: var(--text); font-size: 13px; }
  .log-meta   { color: var(--muted); font-size: 11px; }
  .log-status-filled { color: var(--buy); font-size: 11px; font-weight: 700; }
  .log-status-new    { color: var(--accent); font-size: 11px; font-weight: 700; }
  .log-status-other  { color: var(--muted); font-size: 11px; }
  .log-price { text-align: right; }
  .log-price-val { font-family: var(--font-display); font-size: 14px; font-weight: 700; }
  .log-price-sub { font-size: 10px; color: var(--muted); }

  /* ── Toast ── */
  #toast {
    position: fixed; bottom: 24px; right: 24px;
    background: var(--card); border: 1px solid var(--border);
    border-radius: 8px; padding: 14px 20px;
    font-size: 13px; max-width: 320px;
    box-shadow: 0 8px 32px rgba(0,0,0,.4);
    transform: translateY(80px); opacity: 0;
    transition: all .3s cubic-bezier(.34,1.56,.64,1);
    z-index: 999;
  }
  #toast.show { transform: translateY(0); opacity: 1; }
  #toast.success { border-color: var(--buy);  color: var(--buy);  }
  #toast.error   { border-color: var(--sell); color: var(--sell); }
  #toast.info    { border-color: var(--accent); color: var(--accent); }

  /* ── Validation error ── */
  .field-error { font-size: 11px; color: var(--sell); margin-top: 2px; display: none; }
  .field-error.show { display: block; }

  /* ── Spinner overlay ── */
  .spinner-overlay {
    display: none; position: fixed; inset: 0;
    background: rgba(10,13,20,.7);
    align-items: center; justify-content: center;
    z-index: 500; backdrop-filter: blur(2px);
  }
  .spinner-overlay.show { display: flex; }
  .spinner {
    width: 40px; height: 40px;
    border: 3px solid var(--border);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin .7s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* ── Mock badge ── */
  .mock-badge {
    background: rgba(240,185,11,.15);
    border: 1px solid rgba(240,185,11,.3);
    color: var(--accent);
    font-size: 10px; font-weight: 700;
    padding: 4px 10px; border-radius: 4px;
    letter-spacing: 1px;
  }
</style>
</head>
<body>

<header>
  <div class="logo">₿ FUTURES<span> BOT</span></div>
  <div style="display:flex;align-items:center;gap:16px">
    <span id="mock-badge" class="mock-badge" style="display:none">MOCK MODE</span>
    <span><span class="status-dot"></span><span class="status-label">TESTNET CONNECTED</span></span>
  </div>
</header>

<div class="main">

  <!-- Left: Order Form -->
  <div class="panel">
    <div>
      <div class="panel-title">New Order</div>
    </div>

    <div class="field">
      <label>Symbol</label>
      <select id="symbol">
        <option>BTCUSDT</option>
        <option>ETHUSDT</option>
        <option>BNBUSDT</option>
        <option>SOLUSDT</option>
        <option>XRPUSDT</option>
      </select>
    </div>

    <div class="field">
      <label>Side</label>
      <div class="side-toggle">
        <button class="side-btn buy active" onclick="setSide('BUY')">▲ BUY</button>
        <button class="side-btn sell" onclick="setSide('SELL')">▼ SELL</button>
      </div>
    </div>

    <div class="field">
      <label>Order Type</label>
      <select id="order-type" onchange="onTypeChange()">
        <option value="MARKET">MARKET</option>
        <option value="LIMIT">LIMIT</option>
        <option value="STOP_MARKET">STOP MARKET</option>
      </select>
    </div>

    <div class="field">
      <label>Quantity</label>
      <input type="number" id="quantity" placeholder="0.001" step="0.001" min="0.000001">
      <div class="field-error" id="qty-error"></div>
    </div>

    <div class="field" id="price-field" style="display:none">
      <label>Limit Price (USDT)</label>
      <input type="number" id="price" placeholder="60000" step="0.01" min="0">
      <div class="field-error" id="price-error"></div>
    </div>

    <div class="field" id="stop-field" style="display:none">
      <label>Stop Price (USDT)</label>
      <input type="number" id="stop-price" placeholder="58000" step="0.01" min="0">
      <div class="field-error" id="stop-error"></div>
    </div>

    <button class="submit-btn buy" id="submit-btn" onclick="placeOrder()">
      PLACE BUY ORDER
    </button>
  </div>

  <!-- Right: Dashboard -->
  <div class="right">

    <!-- Stats -->
    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-label">Wallet Balance</div>
        <div class="stat-value" id="balance">—</div>
        <div class="stat-sub">USDT</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Orders Placed</div>
        <div class="stat-value" id="order-count">0</div>
        <div class="stat-sub">this session</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Open Orders</div>
        <div class="stat-value" id="open-count">—</div>
        <div class="stat-sub">active</div>
      </div>
    </div>

    <!-- Order Log -->
    <div>
      <div class="log-header">
        <div class="log-title">Order History</div>
        <button class="clear-btn" onclick="clearLog()">CLEAR</button>
      </div>
      <div class="log-container" id="log-container">
        <div class="log-empty" id="log-empty">
          No orders yet.<br>Place your first order using the form.
        </div>
      </div>
    </div>

  </div>
</div>

<!-- Spinner -->
<div class="spinner-overlay" id="spinner">
  <div class="spinner"></div>
</div>

<!-- Toast -->
<div id="toast"></div>

<script>
let side = 'BUY';
let orderCount = 0;
let toastTimer;

// ── Init ──────────────────────────────────────────────────────────────────
window.addEventListener('load', () => {
  fetchAccount();
  // Check mock mode
  fetch('/api/status').then(r=>r.json()).then(d=>{
    if (d.mock) document.getElementById('mock-badge').style.display='inline-block';
  }).catch(()=>{});
});

// ── Side ──────────────────────────────────────────────────────────────────
function setSide(s) {
  side = s;
  document.querySelectorAll('.side-btn').forEach(b => b.classList.remove('active'));
  document.querySelector('.side-btn.' + s.toLowerCase()).classList.add('active');
  const btn = document.getElementById('submit-btn');
  btn.textContent = `PLACE ${s} ORDER`;
  btn.className = `submit-btn ${s.toLowerCase()}`;
}

// ── Type change ───────────────────────────────────────────────────────────
function onTypeChange() {
  const t = document.getElementById('order-type').value;
  document.getElementById('price-field').style.display = t === 'LIMIT' ? 'flex' : 'none';
  document.getElementById('stop-field').style.display  = t === 'STOP_MARKET' ? 'flex' : 'none';
}

// ── Validation ────────────────────────────────────────────────────────────
function showError(id, msg) {
  const el = document.getElementById(id);
  el.textContent = msg; el.classList.add('show');
}
function clearErrors() {
  document.querySelectorAll('.field-error').forEach(e => {
    e.textContent = ''; e.classList.remove('show');
  });
}
function validateForm() {
  clearErrors();
  let ok = true;
  const qty = parseFloat(document.getElementById('quantity').value);
  if (!qty || qty <= 0) { showError('qty-error', 'Quantity must be a positive number.'); ok = false; }
  const type = document.getElementById('order-type').value;
  if (type === 'LIMIT') {
    const p = parseFloat(document.getElementById('price').value);
    if (!p || p <= 0) { showError('price-error', 'Limit price is required and must be positive.'); ok = false; }
  }
  if (type === 'STOP_MARKET') {
    const sp = parseFloat(document.getElementById('stop-price').value);
    if (!sp || sp <= 0) { showError('stop-error', 'Stop price is required and must be positive.'); ok = false; }
  }
  return ok;
}

// ── Place order ───────────────────────────────────────────────────────────
async function placeOrder() {
  if (!validateForm()) return;
  const payload = {
    symbol:     document.getElementById('symbol').value,
    side:       side,
    order_type: document.getElementById('order-type').value,
    quantity:   document.getElementById('quantity').value,
    price:      document.getElementById('price').value || null,
    stop_price: document.getElementById('stop-price').value || null,
  };
  document.getElementById('submit-btn').disabled = true;
  document.getElementById('spinner').classList.add('show');
  try {
    const res = await fetch('/api/order', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      orderCount++;
      document.getElementById('order-count').textContent = orderCount;
      appendLog(data.order);
      toast('✓ Order placed — ID ' + data.order.orderId, 'success');
      fetchAccount();
    } else {
      toast('✗ ' + data.error, 'error');
    }
  } catch(e) {
    toast('✗ Network error: ' + e.message, 'error');
  } finally {
    document.getElementById('submit-btn').disabled = false;
    document.getElementById('spinner').classList.remove('show');
  }
}

// ── Log ───────────────────────────────────────────────────────────────────
function appendLog(order) {
  document.getElementById('log-empty').style.display = 'none';
  const container = document.getElementById('log-container');
  const statusClass = order.status === 'FILLED' ? 'log-status-filled'
                    : order.status === 'NEW'    ? 'log-status-new'
                    : 'log-status-other';
  const priceLabel = order.avgPrice && parseFloat(order.avgPrice) > 0
    ? parseFloat(order.avgPrice).toLocaleString('en-US', {minimumFractionDigits:2})
    : order.price && parseFloat(order.price) > 0
      ? parseFloat(order.price).toLocaleString('en-US', {minimumFractionDigits:2})
      : order.stopPrice && parseFloat(order.stopPrice) > 0
        ? parseFloat(order.stopPrice).toLocaleString('en-US', {minimumFractionDigits:2})
        : '—';
  const entry = document.createElement('div');
  entry.className = 'log-entry';
  entry.innerHTML = `
    <span class="log-badge badge-${order.side.toLowerCase()}">${order.side}</span>
    <div class="log-details">
      <div class="log-symbol">${order.symbol} <span style="color:var(--muted);font-size:11px">${order.type}</span></div>
      <div class="log-meta">Qty: ${order.origQty} &nbsp;|&nbsp; ID: ${order.orderId}</div>
    </div>
    <div><span class="${statusClass}">${order.status}</span></div>
    <div class="log-price">
      <div class="log-price-val">${priceLabel}</div>
      <div class="log-price-sub">USDT</div>
    </div>`;
  container.insertBefore(entry, container.firstChild);
}

function clearLog() {
  const c = document.getElementById('log-container');
  c.innerHTML = '<div class="log-empty" id="log-empty">No orders yet.<br>Place your first order using the form.</div>';
  orderCount = 0;
  document.getElementById('order-count').textContent = '0';
}

// ── Account ───────────────────────────────────────────────────────────────
async function fetchAccount() {
  try {
    const res  = await fetch('/api/account');
    const data = await res.json();
    if (data.success) {
      const bal = parseFloat(data.balance);
      document.getElementById('balance').textContent =
        isNaN(bal) ? '—' : bal.toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2});
      document.getElementById('open-count').textContent = data.open_orders ?? '—';
    }
  } catch(e) { /* silent */ }
}

// ── Toast ─────────────────────────────────────────────────────────────────
function toast(msg, type='info') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'show ' + type;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = ''; }, 3500);
}
</script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        logger.debug("HTTP %s", fmt % args)

    def _json(self, data: dict, status: int = 200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/" or path == "/index.html":
            body = HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        elif path == "/api/status":
            mock = os.getenv("TRADING_BOT_MOCK", "0") == "1"
            self._json({"status": "ok", "mock": mock})

        elif path == "/api/account":
            try:
                data   = _client.get_account()
                orders = _client.get_open_orders()
                self._json({
                    "success":     True,
                    "balance":     data.get("totalWalletBalance", "0"),
                    "open_orders": len(orders),
                })
            except (BinanceAPIError, BinanceNetworkError) as exc:
                self._json({"success": False, "error": str(exc)})
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/order":
            self.send_response(404); self.end_headers(); return

        length  = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length))

        try:
            params = validate_order_params(
                symbol     = payload.get("symbol", ""),
                side       = payload.get("side", ""),
                order_type = payload.get("order_type", ""),
                quantity   = payload.get("quantity", ""),
                price      = payload.get("price"),
                stop_price = payload.get("stop_price"),
            )
        except ValidationError as exc:
            self._json({"success": False, "error": str(exc)})
            return

        try:
            if params["order_type"] == "MARKET":
                order = place_market_order(
                    _client, symbol=params["symbol"],
                    side=params["side"], quantity=params["quantity"])
            elif params["order_type"] == "LIMIT":
                order = place_limit_order(
                    _client, symbol=params["symbol"], side=params["side"],
                    quantity=params["quantity"], price=params["price"])
            else:
                order = place_stop_market_order(
                    _client, symbol=params["symbol"], side=params["side"],
                    quantity=params["quantity"], stop_price=params["stop_price"])
            self._json({"success": True, "order": order})
        except (BinanceAPIError, BinanceNetworkError) as exc:
            self._json({"success": False, "error": str(exc)})


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run(client: BinanceFuturesClient, port: int = PORT, open_browser: bool = True):
    global _client
    _client = client

    server = HTTPServer(("127.0.0.1", port), Handler)
    url    = f"http://localhost:{port}"
    logger.info("Web UI running at %s", url)

    print(f"\n  \033[96m\033[1m₿ Trading Bot Web UI\033[0m")
    print(f"  \033[2mOpen in your browser →\033[0m \033[93m{url}\033[0m")
    print(f"  Press \033[1mCtrl+C\033[0m to stop.\n")

    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  \033[96mWeb UI stopped.\033[0m\n")
        server.server_close()


if __name__ == "__main__":
    from bot.logging_config import setup_logging
    setup_logging()
    api_key    = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()
    client = BinanceFuturesClient(api_key=api_key or "mock", api_secret=api_secret or "mock")
    run(client)
