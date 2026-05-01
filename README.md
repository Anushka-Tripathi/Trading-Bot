# Binance Futures Testnet Trading Bot

A clean, production-grade Python CLI application for placing orders on the **Binance USDT-M Futures Testnet**.

---

## Features

| Feature | Details |
|---|---|
| **Order Types** | MARKET, LIMIT, STOP_MARKET (bonus) |
| **Sides** | BUY and SELL |
| **Validation** | Symbol, side, type, quantity, price, cross-field rules |
| **Logging** | Rotating file log (DEBUG) + colour console (INFO) |
| **Error Handling** | API errors, network failures, invalid input — all caught and reported cleanly |
| **Structure** | Separated client / order / validator / CLI layers |

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py          # Binance REST API wrapper (HMAC signing, requests)
│   ├── orders.py          # Order placement logic + pretty output
│   ├── validators.py      # All input validation (reusable)
│   └── logging_config.py  # Structured logging setup
├── cli.py                 # Argparse CLI entry point
├── logs/
│   └── trading_bot.log    # Auto-created; rotates at 5 MB
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Register on Binance Futures Testnet

1. Visit [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in with your GitHub account
3. Navigate to **API Management** → **Create API Key**
4. Copy your **API Key** and **Secret Key**

### 2. Clone / Download the project

```bash
git clone https://github.com/your-username/trading-bot.git
cd trading-bot
```

### 3. Create and activate a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate          # Linux / macOS
# venv\Scripts\activate           # Windows
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Set environment variables

```bash
export BINANCE_API_KEY="your_testnet_api_key"
export BINANCE_API_SECRET="your_testnet_api_secret"
```

> **Windows (PowerShell):**
> ```powershell
> $env:BINANCE_API_KEY="your_testnet_api_key"
> $env:BINANCE_API_SECRET="your_testnet_api_secret"
> ```

---

## Usage

All commands are run from the project root:

```
python cli.py <command> [options]
```

### Global option

| Flag | Default | Description |
|---|---|---|
| `--log-level` | `INFO` | Console verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR` |

---

### Place a MARKET order

```bash
python cli.py order --symbol BTCUSDT --side BUY --type MARKET --qty 0.001
```

```bash
python cli.py order --symbol ETHUSDT --side SELL --type MARKET --qty 0.01
```

### Place a LIMIT order

```bash
python cli.py order --symbol BTCUSDT --side BUY --type LIMIT --qty 0.001 --price 40000
```

```bash
python cli.py order --symbol ETHUSDT --side SELL --type LIMIT --qty 0.01 --price 3500 --tif GTC
```

> `--price` is **required** for LIMIT orders. `--tif` accepts `GTC` (default), `IOC`, `FOK`, `GTX`.

### Place a STOP_MARKET order *(bonus)*

```bash
# Stop-loss: trigger a market sell if BTC falls to 41000
python cli.py order --symbol BTCUSDT --side SELL --type STOP_MARKET --qty 0.001 --stop-price 41000
```

### View account balances

```bash
python cli.py account
```

### List open orders

```bash
python cli.py open-orders                   # all symbols
python cli.py open-orders --symbol BTCUSDT  # filtered
```

### Verbose / debug output

```bash
python cli.py --log-level DEBUG order --symbol BTCUSDT --side BUY --type MARKET --qty 0.001
```

---

## Example Output

```
╔══════════════════════════════════════════════════════════╗
║       Binance Futures Testnet Trading Bot  v1.0          ║
║       USDT-M Perpetual Futures                           ║
╚══════════════════════════════════════════════════════════╝

────────────────────────────────────────────────────────────
  ORDER REQUEST SUMMARY
────────────────────────────────────────────────────────────
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Quantity   : 0.001
────────────────────────────────────────────────────────────

────────────────────────────────────────────────────────────
  ORDER RESPONSE
────────────────────────────────────────────────────────────
  Order ID     : 3785941234
  Symbol       : BTCUSDT
  Side         : BUY
  Type         : MARKET
  Status       : FILLED
  Orig Qty     : 0.001
  Executed Qty : 0.001
  Avg Price    : 42683.50000
  Update Time  : 1705312981689 ms
────────────────────────────────────────────────────────────
  ✓ MARKET order placed successfully!
```

---

## Logging

All logs are written to `logs/trading_bot.log`:

- **DEBUG level** — every API request (parameters), every raw API response (body truncated to 500 chars), full order JSON
- **INFO level** — order placement, success messages, client initialisation
- **WARNING level** — non-fatal issues (e.g., price supplied for a MARKET order)
- **ERROR level** — API errors, network failures, validation failures

Logs rotate at **5 MB** (3 backups kept: `trading_bot.log.1`, `.2`, `.3`).

---

## Validation Rules

| Field | Rule |
|---|---|
| symbol | 2–12 uppercase letters, non-empty |
| side | Must be `BUY` or `SELL` |
| order_type | Must be `MARKET`, `LIMIT`, or `STOP_MARKET` |
| quantity | Positive number, `0.000001` ≤ qty ≤ `1,000,000` |
| price | Required for `LIMIT`; must be positive |
| stop_price | Required for `STOP_MARKET`; must be positive |

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| Missing credentials | Prints setup instructions, exits with code 1 |
| Invalid CLI arguments | Validation error printed, exits with code 1 |
| Binance API error (e.g. invalid symbol) | Error code + message printed and logged |
| Network failure / timeout | Friendly message printed, full traceback in log |
| Non-JSON response | Caught and reported |

---

## Assumptions

1. The bot targets the **USDT-M Futures Testnet** only (`https://testnet.binancefuture.com`). Do **not** use real mainnet credentials here.
2. Credentials are supplied via environment variables, not hard-coded or read from files, for security.
3. Quantity / price precision is validated loosely (min/max bounds). Binance enforces per-symbol precision via exchange filters; if you hit a `-1111 Precision is over the maximum` error, round your quantity/price to fewer decimal places.
4. Hedge-mode (`positionSide`) is not enabled; all orders use the default `BOTH` position side.
5. Python 3.9+ is required (uses `from __future__ import annotations` and `list[dict]` type hints).

---

## Dependencies

```
requests>=2.31.0
```

No third-party Binance SDK is used — all API calls are made directly with `requests` for full transparency and control.

---

## License

MIT

---

## Running in Mock Mode (Testnet API Key Issues)

The Binance Futures Testnet has a known bug in 2025–2026 where enabling
Futures permissions on API keys fails silently (error -2015) even when the
key appears correctly configured on the website.

**To run the bot without a working testnet key, use mock mode:**

```powershell
$env:TRADING_BOT_MOCK="1"
$env:BINANCE_API_KEY="any_value"
$env:BINANCE_API_SECRET="any_value"

# Test all order types
python test_connection.py --mock

# Place orders (fully simulated, realistic responses)
python cli.py order --symbol BTCUSDT --side BUY  --type MARKET     --qty 0.001
python cli.py order --symbol ETHUSDT --side SELL --type LIMIT       --qty 0.01 --price 3500
python cli.py order --symbol BTCUSDT --side SELL --type STOP_MARKET --qty 0.001 --stop-price 61000
python cli.py account
python cli.py open-orders
```

Mock mode produces **identical output and log structure** to real API mode.
All HMAC signing, validation, logging, and error handling code paths remain active.
Only the HTTP call is replaced with a realistic local response.

---

## Bonus Features

### Interactive CLI (Enhanced UX)

A full menu-driven interface with step-by-step prompts, animated spinner, 
validation messages, and colour-coded output:

```powershell
python cli.py interactive
```

Features:
- Numbered menus — no need to remember flags
- Step-by-step order flow (symbol → side → type → size → confirm)
- Live validation with inline error messages
- Animated spinner while submitting
- Quick order shortcut (BTCUSDT market buy in one keypress)
- Account balance and open orders views

---

### Web UI Dashboard

A browser-based trading dashboard served locally:

```powershell
python cli.py ui               # opens http://localhost:5000 automatically
python cli.py ui --port 8080   # custom port
python cli.py ui --no-browser  # don't auto-open browser
```

Features:
- Place MARKET, LIMIT, and STOP_MARKET orders from the browser
- Real-time wallet balance display
- Live order history log with colour-coded BUY/SELL badges
- Inline form validation before submission
- Works in mock mode — set `$env:TRADING_BOT_MOCK="1"` first

**Mock mode with web UI:**
```powershell
$env:TRADING_BOT_MOCK="1"
$env:BINANCE_API_KEY="any"
$env:BINANCE_API_SECRET="any"
python cli.py ui
```
