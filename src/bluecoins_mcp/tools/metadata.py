from __future__ import annotations

from typing import Literal

from fastmcp import FastMCP

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.common import READ_ONLY_ANNOTATIONS
from bluecoins_mcp.models.transactions import DatabaseOverview, LabelInfo, ParentCategoryInfo
from bluecoins_mcp.repositories import metadata as repo


def register_metadata_tools(mcp: FastMCP, manager: DatabaseManager) -> None:
    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_database_overview() -> DatabaseOverview:
        """Return default currency, date range, counts, currencies, and NAS sync status."""
        return repo.get_database_overview(manager)

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def list_categories(
        category_group: Literal["expense", "income", "transfer"] | None = None,
    ) -> list[ParentCategoryInfo]:
        """List parent and child categories, optionally filtered by expense, income, or transfer."""
        return repo.list_categories(manager, category_group=category_group)

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def list_labels() -> list[LabelInfo]:
        """List all distinct labels with active posted transaction counts."""
        return repo.list_labels(manager)
