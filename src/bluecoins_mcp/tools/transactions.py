from __future__ import annotations

from typing import Literal

from fastmcp import FastMCP

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.common import READ_ONLY_ANNOTATIONS
from bluecoins_mcp.models.transactions import TransactionDetail, TransactionSearchResult
from bluecoins_mcp.repositories import transactions as repo


def register_transaction_tools(mcp: FastMCP, manager: DatabaseManager) -> None:
    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def search_transactions(
        start_date: str | None = None,
        end_date: str | None = None,
        transaction_type: Literal["expense", "income", "transfer"] | None = None,
        account: str | None = None,
        category: str | None = None,
        item: str | None = None,
        label: str | None = None,
        query: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        currency: str | None = None,
        sort_by: Literal["date_desc", "date_asc", "amount_desc", "amount_asc"] = "date_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> TransactionSearchResult:
        """Search posted transactions with filters, pagination, and exact total sum."""
        return repo.search_transactions(
            manager,
            start_date=start_date,
            end_date=end_date,
            transaction_type=transaction_type,
            account=account,
            category=category,
            item=item,
            label=label,
            query=query,
            min_amount=min_amount,
            max_amount=max_amount,
            currency=currency,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
        )

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_transaction_details(transaction_id: int) -> TransactionDetail:
        """Fetch full details for one transaction, including splits or transfer counterpart."""
        return repo.get_transaction_details(manager, transaction_id)
