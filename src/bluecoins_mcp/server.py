from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

import uvicorn
from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from bluecoins_mcp.auth import build_auth_provider
from bluecoins_mcp.config import Settings
from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.resources.schema import register_resources
from bluecoins_mcp.tools.accounts import register_account_tools
from bluecoins_mcp.tools.analytics import register_analytics_tools
from bluecoins_mcp.tools.metadata import register_metadata_tools
from bluecoins_mcp.tools.sql import register_sql_tools
from bluecoins_mcp.tools.transactions import register_transaction_tools


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        return json.dumps(payload)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonLogFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))


def create_server(settings: Settings | None = None) -> tuple[FastMCP, DatabaseManager]:
    """Build and initialize the FastMCP server and its DatabaseManager."""
    cfg = settings or Settings()
    configure_logging(cfg.log_level)

    auth_provider = build_auth_provider(cfg)
    manager = DatabaseManager(
        source_path=cfg.db_source_path,
        staging_dir=cfg.db_staging_dir,
        check_interval_seconds=cfg.db_sync_check_interval_seconds,
    )
    manager.initialize()

    mcp = FastMCP(
        name="bluecoins-mcp",
        instructions=(
            "Read-only personal finance assistant for Bluecoins SQLite databases. "
            "Start with get_database_overview or list_categories when exploring. "
            "Use run_sql_query against v_transactions, v_accounts, v_categories, and v_transfers "
            "for ad-hoc questions not covered by structured tools."
        ),
        auth=auth_provider,
    )

    @mcp.custom_route("/health", methods=["GET"])
    async def health_check(request: Request) -> JSONResponse:
        h = manager.health()
        status_code = 200 if h.db_loaded else 503
        return JSONResponse(
            {
                "status": "ok" if h.sync_status == "ok" else "degraded",
                "db_loaded": h.db_loaded,
                "sync_status": h.sync_status,
                "last_sync_utc": h.last_sync_utc,
            },
            status_code=status_code,
        )

    register_metadata_tools(mcp, manager)
    register_transaction_tools(mcp, manager)
    register_analytics_tools(mcp, manager)
    register_account_tools(mcp, manager)
    register_sql_tools(mcp, manager, cfg)
    register_resources(mcp, manager)

    return mcp, manager


def create_http_app(settings: Settings | None = None) -> tuple[Any, DatabaseManager]:
    mcp, manager = create_server(settings)
    return mcp.http_app(), manager


def main() -> None:
    cfg = Settings()
    mcp, manager = create_server(cfg)
    try:
        if cfg.mcp_transport == "stdio":
            mcp.run(transport="stdio")
        else:
            app = mcp.http_app()
            uvicorn.run(
                app,
                host=cfg.host,
                port=cfg.port,
                proxy_headers=True,
                forwarded_allow_ips="*",
                log_config=None,
            )
    finally:
        manager.close()


if __name__ == "__main__":
    main()
