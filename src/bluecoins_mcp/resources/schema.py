from __future__ import annotations

from fastmcp import FastMCP

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.db.views import SCHEMA_DOCUMENTATION
from bluecoins_mcp.repositories.metadata import get_database_overview


def register_resources(mcp: FastMCP, manager: DatabaseManager) -> None:
    @mcp.resource("bluecoins://info", mime_type="application/json")
    def bluecoins_info() -> str:
        """Database overview including default currency, active date range, and sync status."""
        return get_database_overview(manager).model_dump_json(indent=2)

    @mcp.resource("bluecoins://schema", mime_type="text/markdown")
    def bluecoins_schema() -> str:
        """Schema documentation and example queries for Bluecoins semantic SQL views."""
        return SCHEMA_DOCUMENTATION
