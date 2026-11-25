from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class DatabaseOverview(BaseModel):
    default_currency: str
    schema_version: int
    earliest_date: str | None
    latest_date: str | None
    active_transactions: int
    active_accounts: int
    hidden_accounts: int
    currencies: list[str]
    sync_status: Literal["ok", "degraded"]
    last_sync_utc: str


class ChildCategoryInfo(BaseModel):
    category_id: int
    child_category: str
    transaction_count: int


class ParentCategoryInfo(BaseModel):
    parent_category_id: int
    parent_category: str
    category_group: str
    children: list[ChildCategoryInfo]


class LabelInfo(BaseModel):
    label: str
    transaction_count: int


class TransactionSummary(BaseModel):
    transaction_id: int
    date: str
    transaction_type: str
    amount_base: float
    base_currency: str
    amount_tx: float
    transaction_currency: str
    account_id: int
    account_name: str
    parent_category: str
    child_category: str
    item_name: str
    notes: str
    status: str
    labels: list[str]
    transfer_group_id: int
    split_group_id: int


class TransactionSearchResult(BaseModel):
    total_count: int
    returned_count: int
    offset: int
    sum_base: float
    base_currency: str
    transactions: list[TransactionSummary]


class TransactionDetail(BaseModel):
    transaction: TransactionSummary
    split_siblings: list[TransactionSummary]
    transfer_counterpart: TransactionSummary | None
