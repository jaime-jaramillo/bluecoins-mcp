from __future__ import annotations

from typing import Literal

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.transactions import (
    ChildCategoryInfo,
    DatabaseOverview,
    LabelInfo,
    ParentCategoryInfo,
)


def get_database_overview(manager: DatabaseManager) -> DatabaseOverview:
    health = manager.health()
    with manager.connection() as conn:
        default_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        tx_stats = conn.execute(
            "SELECT COUNT(*), MIN(substr(date, 1, 10)), MAX(substr(date, 1, 10)) "
            "FROM v_transactions"
        ).fetchone()
        acc_stats = conn.execute(
            """
            SELECT
                SUM(CASE WHEN is_hidden = 0 THEN 1 ELSE 0 END) AS active_cnt,
                SUM(CASE WHEN is_hidden != 0 THEN 1 ELSE 0 END) AS hidden_cnt
            FROM v_accounts
            """
        ).fetchone()
        currencies = [
            row[0]
            for row in conn.execute(
                "SELECT DISTINCT currency FROM v_accounts ORDER BY currency"
            ).fetchall()
        ]
    return DatabaseOverview(
        default_currency=default_currency,
        schema_version=schema_version,
        earliest_date=tx_stats[1],
        latest_date=tx_stats[2],
        active_transactions=int(tx_stats[0] or 0),
        active_accounts=int(acc_stats["active_cnt"] or 0),
        hidden_accounts=int(acc_stats["hidden_cnt"] or 0),
        currencies=currencies,
        sync_status=health.sync_status,
        last_sync_utc=health.last_sync_utc,
    )


def list_categories(
    manager: DatabaseManager,
    category_group: Literal["expense", "income", "transfer"] | None = None,
) -> list[ParentCategoryInfo]:
    params: list[object] = []
    where = "WHERE c.category_group != 'none'"
    if category_group is not None:
        where = "WHERE c.category_group = ?"
        params.append(category_group)

    sql = f"""
        SELECT
            c.parent_category_id,
            c.parent_category,
            c.category_group,
            c.category_id,
            c.child_category,
            COUNT(t.transaction_id) AS tx_count
        FROM v_categories c
        LEFT JOIN v_transactions t ON t.category_id = c.category_id
        {where}
        GROUP BY c.parent_category_id, c.parent_category, c.category_group,
                 c.category_id, c.child_category
        ORDER BY c.category_group, c.parent_category, c.child_category
    """
    grouped: dict[int, ParentCategoryInfo] = {}
    with manager.connection() as conn:
        for row in conn.execute(sql, params).fetchall():
            pid = int(row["parent_category_id"])
            if pid not in grouped:
                grouped[pid] = ParentCategoryInfo(
                    parent_category_id=pid,
                    parent_category=row["parent_category"],
                    category_group=row["category_group"],
                    children=[],
                )
            grouped[pid].children.append(
                ChildCategoryInfo(
                    category_id=int(row["category_id"]),
                    child_category=row["child_category"],
                    transaction_count=int(row["tx_count"]),
                )
            )
    return list(grouped.values())


def list_labels(manager: DatabaseManager) -> list[LabelInfo]:
    sql = """
        SELECT l.labelName AS label, COUNT(DISTINCT l.transactionIDLabels) AS tx_count
        FROM LABELSTABLE l
        JOIN v_transactions t ON t.transaction_id = l.transactionIDLabels
        GROUP BY l.labelName
        ORDER BY tx_count DESC, l.labelName ASC
    """
    with manager.connection() as conn:
        rows = conn.execute(sql).fetchall()
    return [LabelInfo(label=row["label"], transaction_count=int(row["tx_count"])) for row in rows]
