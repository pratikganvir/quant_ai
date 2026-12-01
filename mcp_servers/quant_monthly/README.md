# Quant OHLCV cache — MCP + REST

Serves **local** Upstox **monthly** (`nse_month/`), **daily** (`nse/`), **1-minute** (`nse_1minute/`), **NSE F&O options** (`nse_fo_opt/`) OHLCV, and **fundamentals** (`fundamentals/{SYMBOL}/`) JSON. One process, one port.

Bar and fundamentals reads **fetch from Upstox when that symbol/period is not already cached** (`fetch=0` skips the network). `sync_market_data` / `GET /api/sync` do the same for any equity, index, option contract, or raw instrument key.

## Install

```bash
pip install -r requirements-mcp.txt
```

## Run

```bash
# MCP for Cursor (stdio)
PYTHONPATH=src python -m mcp_servers.quant_monthly --stdio

# HTTP: MCP at http://127.0.0.1:8765/mcp + REST below
# Requires QUANT_MCP_TOKEN in the environment or .env
PYTHONPATH=src python -m mcp_servers.quant_monthly --http 8765 --host 127.0.0.1
```

### Authentication

HTTP and SSE require a shared bearer token. Generate one and put it in `.env` (never commit it):

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
# .env
# QUANT_MCP_TOKEN=...
```

Send it on every request except `GET /health`:

```bash
curl -s -H "Authorization: Bearer $QUANT_MCP_TOKEN" \
  "http://127.0.0.1:8765/api/ohlcv?symbol=RELIANCE&period=day&start=2024-01-01&end=2024-06-01"
```

`X-API-Key: $QUANT_MCP_TOKEN` is accepted as well. Stdio (`--stdio`) is local-only and does not check the token. `--insecure` turns the check off; use that only on localhost.

### Always running (VM)

```bash
sudo ./scripts/install_quant_monthly_mcp_service.sh
sudo systemctl status quant-monthly-mcp
sudo journalctl -u quant-monthly-mcp -f
```

Overrides: `QUANT_USER`, `QUANT_DATA_DIR`, `QUANT_PORT`, `QUANT_BIND` (see script header).

## REST endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness. Public; every other route needs the bearer token |
| GET | `/api/sync` | Sync one symbol/period if missing (`symbol`, `period`, `start`, `end`, `instrument`, `instrument_key`) |
| GET | `/api/ohlcv` | Same sync, plus candles (`limit` defaults to 500) |
| GET | `/api/stocks` | Inventory (`?prefix=REL`, `?interval=daily|minute` default monthly) |
| GET | `/api/monthly/{symbol}` | Monthly bars (`?start=&end=&limit=120`). Fetches when missing (`fetch=0` to skip) |
| GET | `/api/daily/{symbol}` | Daily bars (`?start=&end=&limit=500`). Fetches when missing |
| GET | `/api/minute/{symbol}` | 1-minute bars (`?start=&end=&limit=5000`). Fetches when missing |
| GET | `/api/option-underlyings` | Underlyings with option cache (`?interval=day` or `1minute`) |
| GET | `/api/options` | Option contracts (`?underlying=NIFTY&expiry=&option_type=CE&prefix=&limit=`) |
| GET | `/api/options/{symbol}` | Option bars + OI (`?start=&end=&limit=&interval=day`). Fetches when missing |
| GET | `/api/fundamentals/stocks` | Symbols with fundamentals cache (`?prefix=REL`) |
| GET | `/api/fundamentals/{symbol}/{resource}` | Fundamentals (`profile`, `key-ratios`, …). Fetches that resource when the file is missing |
| GET | `/api/key-ratios/stocks` | Symbols with key-ratios cache (`?prefix=REL`) |
| GET | `/api/key-ratios/{symbol}` | Key ratios. Fetches when the file is missing |
| GET | `/api/share-holdings/stocks` | Symbols with share-holdings cache |
| GET | `/api/share-holdings/{symbol}` | Share-holdings. Fetches when the file is missing |

## MCP tools

- `sync_market_data` / `get_ohlcv` — any stock, index (`NIFTY`, `BANKNIFTY`, …), option (`…CE`/`…PE`), or `instrument_key`. Periods: `day`, `week`, `month`, `1minute`–`300minute`, `1hour`–`5hour`. `api_version=auto` uses Upstox **v2** for `1minute`, `30minute`, `day`, `week`, and `month` (same cache files as before) and **v3** for every other candle. Pass `api_version=v3` to force the v3 URL. A passed `start`/`end` fetches only dates missing inside that window. Bars already in the parquet stay, including dates outside the window and dates inside it that are already present. One call requests at most 120 missing days for 1–15 minute candles and 400 for longer intraday candles; the response still includes the cached bars, and `pending_from`/`pending_to` mark anything not fetched yet.
- `list_available_stocks` / `get_monthly_ohlcv` — monthly (fetches when the cache does not cover the request)
- `list_daily_stocks` / `get_daily_ohlcv` — daily
- `list_minute_stocks` / `get_minute_ohlcv` — 1-minute (`scripts/sync_upstox_nse_minute.py` still works for bulk sync)
- `list_option_underlyings` / `list_options` / `get_option_ohlcv` — NSE F&O options (`scripts/sync_upstox_nse_options.py`)
- `list_fundamentals_stocks` / `get_fundamentals` — fundamentals (populate via `scripts/sync_upstox_fundamentals.py`)
- `list_key_ratios_stocks` / `get_key_ratios` — key-ratios only (`scripts/sync_upstox_key_ratios.sh`)
- `list_share_holdings_stocks` / `get_share_holdings` — share-holdings (`scripts/sync_upstox_share_holdings.sh`)

### Sync fundamentals (Upstox API)

```bash
PYTHONPATH=src python scripts/sync_upstox_fundamentals.py --symbol RELIANCE
PYTHONPATH=src python scripts/sync_upstox_fundamentals.py --max-symbols 50
./scripts/sync_upstox_fundamentals_all.sh
./scripts/sync_upstox_key_ratios.sh
./scripts/sync_upstox_share_holdings.sh
PYTHONPATH=src python scripts/sync_upstox_fundamentals.py --resources profile,key-ratios
```

### Sync options (Upstox API)

```bash
PYTHONPATH=src python scripts/sync_upstox_nse_options.py --underlying RELIANCE --start 2025-06-01
PYTHONPATH=src python scripts/sync_upstox_nse_options.py --symbol RELIANCE24DEC2500CE --start 2025-06-01
PYTHONPATH=src python scripts/sync_upstox_nse_options.py --underlying NIFTY --expired --plan-only
```

REST: `GET /api/options?underlying=RELIANCE`, `GET /api/options/{symbol}`. Expired history needs Upstox Plus.

## Cursor MCP config

This repo includes **`.cursor/mcp.json`**:

| Name | Use when |
|------|----------|
| `quant-monthly` | Remote VM (`https://mcp.marketsenseanalytics.com/mcp`) — default |
| `quant-monthly-local` | Same machine as data cache; set `QUANT_DATA_DIR` in your shell/env |

After editing: **Cursor Settings → MCP** → enable the server → **reload window**.

Remote entry (Streamable HTTP). Set `QUANT_MCP_TOKEN` in the environment Cursor launches with:

```json
{
  "mcpServers": {
    "quant-monthly": {
      "url": "https://mcp.marketsenseanalytics.com/mcp",
      "headers": {
        "Authorization": "Bearer ${env:QUANT_MCP_TOKEN}"
      }
    }
  }
}
```

Local stdio (Mac with VM data path or synced cache):

```json
{
  "mcpServers": {
    "quant-monthly-local": {
      "command": "${workspaceFolder}/.venv/bin/python",
      "args": ["-m", "mcp_servers.quant_monthly", "--stdio"],
      "env": {
        "PYTHONPATH": "${workspaceFolder}/src",
        "QUANT_DATA_DIR": "${env:QUANT_DATA_DIR}"
      }
    }
  }
}
```

Set `QUANT_DATA_DIR` to the folder that contains `raw/upstox/` (same as the institutional notebook).

## ChatGPT (requires HTTPS)

ChatGPT does **not** accept `http://IP:8765/mcp`. Use:

- **`deploy-https.md`** — Caddy + domain, Cloudflare Tunnel, or OpenAI Secure MCP Tunnel
- Plugin URL: `https://<your-hostname>/mcp` (not the root `/`)