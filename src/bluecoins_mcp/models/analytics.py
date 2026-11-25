from __future__ import annotations

from pydantic import BaseModel


class CashFlowSummary(BaseModel):
    start_date: str
    end_date: str
    base_currency: str
    total_income: float
    total_expenses: float
    net_cash_flow: float
    savings_rate_pct: float | None
    income_count: int
    expense_count: int


class BreakdownGroup(BaseModel):
    name: str
    parent_name: str | None = None
    total_base: float
    share_pct: float
    transaction_count: int
    avg_amount_base: float


class SpendingBreakdown(BaseModel):
    start_date: str
    end_date: str
    transaction_type: str
    group_by: str
    base_currency: str
    grand_total_base: float
    total_transactions: int
    groups: list[BreakdownGroup]
    notes: str | None = None


class MonthlyTrendPoint(BaseModel):
    year_month: str
    income_base: float
    expenses_base: float
    net_base: float
    transaction_count: int


class MonthlyTrendsResult(BaseModel):
    base_currency: str
    transaction_type: str
    months: list[MonthlyTrendPoint]
    avg_monthly_income: float
    avg_monthly_expenses: float
    min_expense_month: str | None
    max_expense_month: str | None


class PeriodComparisonGroup(BaseModel):
    name: str
    parent_name: str | None = None
    period_a_base: float
    period_b_base: float
    amount_diff: float
    pct_change: float | None


class PeriodComparisonResult(BaseModel):
    period_a: str
    period_b: str
    group_by: str
    transaction_type: str
    base_currency: str
    period_a_total_base: float
    period_b_total_base: float
    amount_diff: float
    pct_change: float | None
    groups: list[PeriodComparisonGroup]
