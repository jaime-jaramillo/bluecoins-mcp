from __future__ import annotations

from typing import Literal

from fastmcp import FastMCP

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.accounts import (
    AccountListResult,
    CreditCardSummaryResult,
    NetWorthResult,
)
from bluecoins_mcp.models.common import READ_ONLY_ANNOTATIONS
from bluecoins_mcp.repositories import accounts as repo


def register_account_tools(mcp: FastMCP, manager: DatabaseManager) -> None:
    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_accounts(
        include_hidden: bool = False,
        accounting_group: Literal["asset", "liability"] | None = None,
        account_type: str | None = None,
        currency: str | None = None,
    ) -> AccountListResult:
        """List accounts with FX-accurate native and base-currency balances."""
        return repo.get_accounts(
            manager,
            include_hidden=include_hidden,
            accounting_group=accounting_group,
            account_type=account_type,
            currency=currency,
        )

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_net_worth(
        as_of_date: str | None = None,
        include_hidden: bool = True,
    ) -> NetWorthResult:
        """Compute total assets, total liabilities (positive debt), and net worth."""
        return repo.get_net_worth(manager, as_of_date=as_of_date, include_hidden=include_hidden)

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_credit_card_summary(include_hidden: bool = False) -> CreditCardSummaryResult:
        """Summarize credit cards with balance owed, limit, utilization %, and cycle spend."""
        return repo.get_credit_card_summary(manager, include_hidden=include_hidden)
