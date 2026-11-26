from __future__ import annotations

from typing import Literal

from fastmcp import FastMCP

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.analytics import (
    CashFlowSummary,
    MonthlyTrendsResult,
    PeriodComparisonResult,
    SpendingBreakdown,
)
from bluecoins_mcp.models.common import READ_ONLY_ANNOTATIONS
from bluecoins_mcp.repositories import analytics as repo
from bluecoins_mcp.repositories.analytics import GroupByField


def register_analytics_tools(mcp: FastMCP, manager: DatabaseManager) -> None:
    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_cash_flow(
        start_date: str,
        end_date: str,
        account: str | None = None,
        label: str | None = None,
    ) -> CashFlowSummary:
        """Summarize income, expenses, net cash flow, and savings rate (excludes transfers)."""
        return repo.get_cash_flow(manager, start_date, end_date, account=account, label=label)

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_spending_breakdown(
        start_date: str,
        end_date: str,
        group_by: GroupByField = "parent_category",
        transaction_type: Literal["expense", "income"] = "expense",
        account: str | None = None,
        parent_category: str | None = None,
        label: str | None = None,
        limit: int = 20,
    ) -> SpendingBreakdown:
        """Break down expenses or income by category, item, account, or label."""
        return repo.get_spending_breakdown(
            manager,
            start_date,
            end_date,
            group_by=group_by,
            transaction_type=transaction_type,
            account=account,
            parent_category=parent_category,
            label=label,
            limit=limit,
        )

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def get_monthly_trends(
        months: int = 12,
        start_date: str | None = None,
        end_date: str | None = None,
        transaction_type: Literal["all", "expense", "income"] = "all",
        parent_category: str | None = None,
        child_category: str | None = None,
        account: str | None = None,
        label: str | None = None,
    ) -> MonthlyTrendsResult:
        """Return chronological YYYY-MM income, expense, and net cash flow series."""
        return repo.get_monthly_trends(
            manager,
            months=months,
            start_date=start_date,
            end_date=end_date,
            transaction_type=transaction_type,
            parent_category=parent_category,
            child_category=child_category,
            account=account,
            label=label,
        )

    @mcp.tool(annotations=READ_ONLY_ANNOTATIONS)
    def compare_periods(
        period_a_start: str,
        period_a_end: str,
        period_b_start: str,
        period_b_end: str,
        group_by: GroupByField = "parent_category",
        transaction_type: Literal["expense", "income"] = "expense",
    ) -> PeriodComparisonResult:
        """Compare spending or income between two date ranges with overall and per-group deltas."""
        return repo.compare_periods(
            manager,
            period_a_start,
            period_a_end,
            period_b_start,
            period_b_end,
            group_by=group_by,
            transaction_type=transaction_type,
        )
