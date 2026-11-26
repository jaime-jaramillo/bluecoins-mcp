# Bluecoins MCP Server

Strictly read-only [FastMCP](https://gofastmcp.com/) server for querying and analyzing personal finances from a synced **Bluecoins** SQLite database (`bluecoins.fydb`), designed to run in Docker on a local NAS behind an internet-facing reverse proxy.

## Features
- **Live NAS sync without restarts**: Watches the read-only mounted NAS directory (`st_mtime_ns`, `st_size`, `st_ino`), copies changed files to container `/tmp`, verifies integrity with `PRAGMA quick_check`, atomically swaps the active read-only snapshot, and keeps serving the last valid snapshot if a sync write is mid-flight.
- **Accurate Bluecoins accounting**: Micros scaling (`1_000_000`), active posted transaction filtering (`deletedTransaction = 6 AND reminderTransaction IS NULL`), FX-accurate foreign-currency account balances, split resolution, transfer exclusion in analytics, and placeholder account exclusion.
- **13 read-only MCP tools + 2 resources**:
  - Context: `get_database_overview`, `list_categories`, `list_labels`, `bluecoins://info`, `bluecoins://schema`
  - Transactions: `search_transactions`, `get_transaction_details`
  - Analytics: `get_cash_flow`, `get_spending_breakdown`, `get_monthly_trends`, `compare_periods`
  - Accounts & Net Worth: `get_accounts`, `get_net_worth`, `get_credit_card_summary`
  - SQL Escape Hatch: `run_sql_query` (protected by SQLite `set_authorizer`, `PRAGMA query_only = ON`, single-statement enforcement, row cap, and `set_progress_handler` timeout)
- **Fail-closed authentication**: Constant-time Bearer token auth by default (supports comma-separated tokens for zero-downtime key rotation), or optional OAuth 2.1 (`google`, `github`, `oidc`) with a mandatory single-owner identity allowlist.

## Quick Start (Docker on NAS)

1. Copy `.env.example` to `.env` and configure:
   - `HOST_BLUECOINS_DATA_DIR=/path/on/nas/to/bluecoins-folder` (the **parent directory** containing `bluecoins.fydb`, not the file itself, so atomic renames from `rclone` or Synology Cloud Sync are picked up cleanly)
   - `MCP_AUTH_TOKENS=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")`
2. Build and start:
   ```bash
   docker compose up -d --build
   ```
3. Verify health (unauthenticated, returns zero financial data):
   ```bash
   curl http://127.0.0.1:8000/health
   ```

## Reverse Proxy Notes
- **Caddy / Cloudflare Tunnel**: Streamable HTTP works out of the box; proxy `/mcp` and `/health` to `http://127.0.0.1:8000`.
- **Nginx**: Disable response buffering so Streamable HTTP SSE streams flush immediately:
  ```nginx
  location /mcp {
      proxy_pass http://127.0.0.1:8000;
      proxy_http_version 1.1;
      proxy_buffering off;
      proxy_set_header Host $host;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  }
  ```

## Local Development
```bash
uv sync
uv run pytest -v
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
```
