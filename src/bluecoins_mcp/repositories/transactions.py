from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import Literal

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.common import parse_iso_date, round_money
from bluecoins_mcp.models.transactions import (
    TransactionDetail,
    TransactionSearchResult,
    TransactionSummary,
)

SORT_CLAUSES: dict[str, str] = {
    "date_desc": "date DESC, transaction_id DESC",
    "date_asc": "date ASC, transaction_id ASC",
    "amount_desc": "ABS(amount_base) DESC, date DESC",
    "amount_asc": "ABS(amount_base) ASC, date DESC",
}


def _row_to_summary(row: sqlite3.Row) -> TransactionSummary:
    raw_labels = row["labels"] or ""
    labels = [lb for lb in raw_labels.split(", ") if lb]
    return TransactionSummary(
        transaction_id=int(row["transaction_id"]),
        date=row["date"],
        transaction_type=row["transaction_type"],
        amount_base=round_money(row["amount_base"]),
        base_currency=row["base_currency"],
        amount_tx=round_money(row["amount_tx"]),
        transaction_currency=row["transaction_currency"],
        account_id=int(row["account_id"]),
        account_name=row["account_name"],
        parent_category=row["parent_category"] or "",
        child_category=row["child_category"] or "",
        item_name=row["item_name"] or "",
        notes=row["notes"] or "",
        status=row["status"],
        labels=labels,
        transfer_group_id=int(row["transfer_group_id"] or 0),
        split_group_id=int(row["split_group_id"] or 0),
    )


def search_transactions(
    manager: DatabaseManager,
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
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200.")
    if offset < 0:
        raise ValueError("offset must be >= 0.")

    conditions: list[str] = ["transaction_type != 'new_account'"]
    params: list[object] = []

    start_d = parse_iso_date(start_date, "start_date") if start_date else None
    end_d = parse_iso_date(end_date, "end_date") if end_date else None
    if start_d and end_d and start_d > end_d:
        raise ValueError(f"start_date must be on or before end_date ({start_date} > {end_date}).")
    if start_d:
        conditions.append("date >= ?")
        params.append(f"{start_d.isoformat()} 00:00:00")
    if end_d:
        conditions.append("date < ?")
        params.append(f"{(end_d + timedelta(days=1)).isoformat()} 00:00:00")

    if transaction_type:
        conditions.append("transaction_type = ?")
        params.append(transaction_type)
    if account:
        if account.isdigit():
            conditions.append("account_id = ?")
            params.append(int(account))
        else:
            conditions.append("LOWER(account_name) LIKE LOWER(?)")
            params.append(f"%{account}%")
    if category:
        if category.isdigit():
            conditions.append("(category_id = ? OR parent_category_id = ?)")
            params.extend([int(category), int(category)])
        else:
            conditions.append(
                "(LOWER(child_category) LIKE LOWER(?) OR LOWER(parent_category) LIKE LOWER(?))"
            )
            params.extend([f"%{category}%", f"%{category}%"])
    if item:
        conditions.append("LOWER(item_name) LIKE LOWER(?)")
        params.append(f"%{item}%")
    if label:
        conditions.append(
            "EXISTS (SELECT 1 FROM LABELSTABLE l "
            "WHERE l.transactionIDLabels = v_transactions.transaction_id "
            "AND LOWER(l.labelName) LIKE LOWER(?))"
        )
        params.append(f"%{label}%")
    if query:
        like_q = f"%{query}%"
        conditions.append(
            "(LOWER(item_name) LIKE LOWER(?) OR LOWER(notes) LIKE LOWER(?) "
            "OR LOWER(child_category) LIKE LOWER(?) OR LOWER(parent_category) LIKE LOWER(?) "
            "OR LOWER(labels) LIKE LOWER(?))"
        )
        params.extend([like_q, like_q, like_q, like_q, like_q])
    if min_amount is not None:
        conditions.append("ABS(amount_base) >= ?")
        params.append(abs(min_amount))
    if max_amount is not None:
        conditions.append("ABS(amount_base) <= ?")
        params.append(abs(max_amount))
    if currency:
        conditions.append("UPPER(transaction_currency) = UPPER(?)")
        params.append(currency)

    where_sql = "WHERE " + " AND ".join(conditions)
    order_sql = SORT_CLAUSES[sort_by]

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        agg = conn.execute(
            f"SELECT COUNT(*) AS cnt, COALESCE(SUM(amount_base), 0.0) AS total "
            f"FROM v_transactions {where_sql}",
            params,
        ).fetchone()
        rows = conn.execute(
            f"SELECT * FROM v_transactions {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    txs = [_row_to_summary(row) for row in rows]
    return TransactionSearchResult(
        total_count=int(agg["cnt"]),
        returned_count=len(txs),
        offset=offset,
        sum_base=round_money(agg["total"]),
        base_currency=base_currency,
        transactions=txs,
    )


def get_transaction_details(manager: DatabaseManager, transaction_id: int) -> TransactionDetail:
    with manager.connection() as conn:
        row = conn.execute(
            "SELECT * FROM v_transactions WHERE transaction_id = ?",
            (transaction_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Active transaction {transaction_id} not found.")
        tx = _row_to_summary(row)

        siblings: list[TransactionSummary] = []
        if tx.split_group_id > 0:
            sib_rows = conn.execute(
                "SELECT * FROM v_transactions "
                "WHERE split_group_id = ? AND transaction_id != ? "
                "ORDER BY transaction_id",
                (tx.split_group_id, transaction_id),
            ).fetchall()
            siblings = [_row_to_summary(r) for r in sib_rows]

        counterpart: TransactionSummary | None = None
        if tx.transfer_group_id > 0:
            cp_row = conn.execute(
                "SELECT * FROM v_transactions "
                "WHERE transfer_group_id = ? AND transaction_id != ? LIMIT 1",
                (tx.transfer_group_id, transaction_id),
            ).fetchone()
            if cp_row is not None:
                counterpart = _row_to_summary(cp_row)

    return TransactionDetail(
        transaction=tx,
        split_siblings=siblings,
        transfer_counterpart=counterpart,
    )
