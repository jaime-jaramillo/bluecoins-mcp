from __future__ import annotations

from fastmcp import FastMCP

from bluecoins_mcp.config import Settings
from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.db.sql_guard import execute_readonly_sql
from bluecoins_mcp.models.common import READ_ONLY_ANNOTATIONS
from bluecoins_mcp.models.sql import SqlQueryResult


def register_sql_tools(mcp: FastMCP, manager: DatabaseManager, settings: Settings) -> None:
    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def run_sql_query(sql: str, max_rows: int = 100) -> SqlQueryResult:
        """Run a single read-only SQL SELECT/WITH query over semantic views or raw tables.

        Prefer v_transactions, v_accounts, v_categories, and v_transfers (see bluecoins://schema).
        """
        return execute_readonly_sql(
            manager,
            sql=sql,
            max_rows=max_rows,
            max_rows_cap=settings.sql_max_rows_limit,
            timeout_seconds=settings.sql_query_timeout_seconds,
        )
