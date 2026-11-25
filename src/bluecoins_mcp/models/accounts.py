from __future__ import annotations

from pydantic import BaseModel


class AccountInfo(BaseModel):
    account_id: int
    account_name: str
    account_type: str
    accounting_group: str
    currency: str
    base_currency: str
    balance_native: float
    balance_base: float
    conversion_rate: float
    is_hidden: bool
    transaction_count: int
    last_transaction_date: str | None
    credit_limit_base: float | None = None
    cutoff_day: int | None = None
    due_day: int | None = None


class AccountListResult(BaseModel):
    base_currency: str
    account_count: int
    accounts: list[AccountInfo]


class NetWorthBucket(BaseModel):
    name: str
    total_base: float
    account_count: int


class NetWorthResult(BaseModel):
    as_of_date: str | None
    base_currency: str
    total_assets: float
    total_liabilities: float
    net_worth: float
    by_account_type: list[NetWorthBucket]
    by_currency: list[NetWorthBucket]
    notes: str | None = None


class CreditCardInfo(BaseModel):
    account_id: int
    account_name: str
    currency: str
    base_currency: str
    is_hidden: bool
    balance_owed: float
    credit_limit_base: float
    available_credit_base: float
    utilization_pct: float | None
    cutoff_day: int
    due_day: int
    cycle_start_date: str | None
    current_cycle_spend_base: float | None


class CreditCardSummaryResult(BaseModel):
    base_currency: str
    total_balance_owed: float
    total_credit_limit_base: float
    total_available_credit_base: float
    overall_utilization_pct: float | None
    cards: list[CreditCardInfo]
