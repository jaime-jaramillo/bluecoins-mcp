from __future__ import annotations

from typing import Literal

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.analytics import (
    BreakdownGroup,
    CashFlowSummary,
    MonthlyTrendPoint,
    MonthlyTrendsResult,
    PeriodComparisonGroup,
    PeriodComparisonResult,
    SpendingBreakdown,
)
from bluecoins_mcp.models.common import date_range_bounds, round_money

GroupByField = Literal["parent_category", "child_category", "item", "account", "label"]


def _add_common_filters(
    conditions: list[str],
    params: list[object],
    *,
    account: str | None = None,
    parent_category: str | None = None,
    child_category: str | None = None,
    label: str | None = None,
) -> None:
    if account:
        if account.isdigit():
            conditions.append("t.account_id = ?")
            params.append(int(account))
        else:
            conditions.append("LOWER(t.account_name) LIKE LOWER(?)")
            params.append(f"%{account}%")
    if parent_category:
        conditions.append("LOWER(t.parent_category) LIKE LOWER(?)")
        params.append(f"%{parent_category}%")
    if child_category:
        conditions.append("LOWER(t.child_category) LIKE LOWER(?)")
        params.append(f"%{child_category}%")
    if label:
        conditions.append(
            "EXISTS (SELECT 1 FROM LABELSTABLE lf "
            "WHERE lf.transactionIDLabels = t.transaction_id "
            "AND LOWER(lf.labelName) LIKE LOWER(?))"
        )
        params.append(f"%{label}%")


def get_cash_flow(
    manager: DatabaseManager,
    start_date: str,
    end_date: str,
    account: str | None = None,
    label: str | None = None,
) -> CashFlowSummary:
    start_ts, end_excl = date_range_bounds(start_date, end_date)
    conditions = [
        "t.transaction_type IN ('expense', 'income')",
        "t.date >= ?",
        "t.date < ?",
    ]
    params: list[object] = [start_ts, end_excl]
    _add_common_filters(conditions, params, account=account, label=label)
    where_sql = "WHERE " + " AND ".join(conditions)

    sql = f"""
        SELECT
            COALESCE(
                SUM(CASE WHEN t.transaction_type = 'income' THEN t.amount_base ELSE 0 END), 0.0
            ) AS inc,
            COALESCE(
                SUM(CASE WHEN t.transaction_type = 'expense' THEN ABS(t.amount_base) ELSE 0 END),
                0.0
            ) AS exp,
            SUM(CASE WHEN t.transaction_type = 'income' THEN 1 ELSE 0 END) AS inc_cnt,
            SUM(CASE WHEN t.transaction_type = 'expense' THEN 1 ELSE 0 END) AS exp_cnt
        FROM v_transactions t
        {where_sql}
    """
    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        row = conn.execute(sql, params).fetchone()

    total_income = round_money(row["inc"])
    total_expenses = round_money(row["exp"])
    net = round_money(total_income - total_expenses)
    savings_rate = round((net / total_income) * 100.0, 2) if total_income > 0 else None

    return CashFlowSummary(
        start_date=start_date,
        end_date=end_date,
        base_currency=base_currency,
        total_income=total_income,
        total_expenses=total_expenses,
        net_cash_flow=net,
        savings_rate_pct=savings_rate,
        income_count=int(row["inc_cnt"] or 0),
        expense_count=int(row["exp_cnt"] or 0),
    )


def get_spending_breakdown(
    manager: DatabaseManager,
    start_date: str,
    end_date: str,
    group_by: GroupByField = "parent_category",
    transaction_type: Literal["expense", "income"] = "expense",
    account: str | None = None,
    parent_category: str | None = None,
    label: str | None = None,
    limit: int = 20,
) -> SpendingBreakdown:
    if limit < 1 or limit > 200:
        raise ValueError("limit must be between 1 and 200.")

    start_ts, end_excl = date_range_bounds(start_date, end_date)
    conditions = [
        "t.transaction_type = ?",
        "t.date >= ?",
        "t.date < ?",
    ]
    params: list[object] = [transaction_type, start_ts, end_excl]
    _add_common_filters(
        conditions, params, account=account, parent_category=parent_category, label=label
    )
    where_sql = "WHERE " + " AND ".join(conditions)

    notes: str | None = None
    if group_by == "parent_category":
        select_expr = "COALESCE(t.parent_category, '(Uncategorized)') AS grp_name, NULL AS p_name"
        from_clause = "FROM v_transactions t"
        group_clause = "GROUP BY grp_name"
    elif group_by == "child_category":
        select_expr = (
            "COALESCE(t.child_category, '(Uncategorized)') AS grp_name, t.parent_category AS p_name"
        )
        from_clause = "FROM v_transactions t"
        group_clause = "GROUP BY grp_name, p_name"
    elif group_by == "item":
        select_expr = (
            "CASE WHEN t.item_name = '' THEN '(No Item)' ELSE t.item_name END AS grp_name, "
            "NULL AS p_name"
        )
        from_clause = "FROM v_transactions t"
        group_clause = "GROUP BY grp_name"
    elif group_by == "account":
        select_expr = "t.account_name AS grp_name, NULL AS p_name"
        from_clause = "FROM v_transactions t"
        group_clause = "GROUP BY grp_name"
    elif group_by == "label":
        select_expr = "COALESCE(lb.labelName, '(Unlabeled)') AS grp_name, NULL AS p_name"
        from_clause = (
            "FROM v_transactions t "
            "LEFT JOIN LABELSTABLE lb ON lb.transactionIDLabels = t.transaction_id"
        )
        group_clause = "GROUP BY grp_name"
        notes = (
            "Transactions with multiple labels are counted under each label; "
            "grand_total_base is deduplicated across transactions."
        )
    else:  # pragma: no cover
        raise ValueError(f"Unsupported group_by: {group_by}")

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        totals = conn.execute(
            f"SELECT COALESCE(SUM(ABS(t.amount_base)), 0.0) AS grand_total, COUNT(*) AS cnt "
            f"FROM v_transactions t {where_sql}",
            params,
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT
                {select_expr},
                COALESCE(SUM(ABS(t.amount_base)), 0.0) AS total_base,
                COUNT(*) AS tx_cnt,
                COALESCE(AVG(ABS(t.amount_base)), 0.0) AS avg_base
            {from_clause}
            {where_sql}
            {group_clause}
            ORDER BY total_base DESC, grp_name ASC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

    grand_total = round_money(totals["grand_total"])
    groups = [
        BreakdownGroup(
            name=row["grp_name"],
            parent_name=row["p_name"],
            total_base=round_money(row["total_base"]),
            share_pct=round((float(row["total_base"]) / grand_total) * 100.0, 2)
            if grand_total > 0
            else 0.0,
            transaction_count=int(row["tx_cnt"]),
            avg_amount_base=round_money(row["avg_base"]),
        )
        for row in rows
    ]

    return SpendingBreakdown(
        start_date=start_date,
        end_date=end_date,
        transaction_type=transaction_type,
        group_by=group_by,
        base_currency=base_currency,
        grand_total_base=grand_total,
        total_transactions=int(totals["cnt"] or 0),
        groups=groups,
        notes=notes,
    )


def get_monthly_trends(
    manager: DatabaseManager,
    months: int = 12,
    start_date: str | None = None,
    end_date: str | None = None,
    transaction_type: Literal["all", "expense", "income"] = "all",
    parent_category: str | None = None,
    child_category: str | None = None,
    account: str | None = None,
    label: str | None = None,
) -> MonthlyTrendsResult:
    if months < 1 or months > 120:
        raise ValueError("months must be between 1 and 120.")

    conditions = ["t.transaction_type IN ('expense', 'income')"]
    params: list[object] = []
    if transaction_type != "all":
        conditions = ["t.transaction_type = ?"]
        params.append(transaction_type)

    if start_date and end_date:
        start_ts, end_excl = date_range_bounds(start_date, end_date)
        conditions.extend(["t.date >= ?", "t.date < ?"])
        params.extend([start_ts, end_excl])
    elif start_date:
        start_ts, _ = date_range_bounds(start_date, "9999-12-30")
        conditions.append("t.date >= ?")
        params.append(start_ts)
    elif end_date:
        _, end_excl = date_range_bounds("1900-01-01", end_date)
        conditions.append("t.date < ?")
        params.append(end_excl)

    _add_common_filters(
        conditions,
        params,
        account=account,
        parent_category=parent_category,
        child_category=child_category,
        label=label,
    )
    where_sql = "WHERE " + " AND ".join(conditions)

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT
                t.year_month,
                COALESCE(
                    SUM(CASE WHEN t.transaction_type = 'income' THEN t.amount_base ELSE 0 END),
                    0.0
                ) AS inc,
                COALESCE(
                    SUM(
                        CASE WHEN t.transaction_type = 'expense' THEN ABS(t.amount_base) ELSE 0 END
                    ),
                    0.0
                ) AS exp,
                COUNT(*) AS cnt
            FROM v_transactions t
            {where_sql}
            GROUP BY t.year_month
            ORDER BY t.year_month DESC
            LIMIT ?
            """,
            [*params, months if not (start_date and end_date) else 120],
        ).fetchall()

    ordered = list(reversed(rows))
    points = [
        MonthlyTrendPoint(
            year_month=row["year_month"],
            income_base=round_money(row["inc"]),
            expenses_base=round_money(row["exp"]),
            net_base=round_money(float(row["inc"]) - float(row["exp"])),
            transaction_count=int(row["cnt"]),
        )
        for row in ordered
    ]

    if points:
        avg_inc = round_money(sum(p.income_base for p in points) / len(points))
        avg_exp = round_money(sum(p.expenses_base for p in points) / len(points))
        min_exp_m: str | None = min(points, key=lambda p: p.expenses_base).year_month
        max_exp_m: str | None = max(points, key=lambda p: p.expenses_base).year_month
    else:
        avg_inc = 0.0
        avg_exp = 0.0
        min_exp_m = None
        max_exp_m = None

    return MonthlyTrendsResult(
        base_currency=base_currency,
        transaction_type=transaction_type,
        months=points,
        avg_monthly_income=avg_inc,
        avg_monthly_expenses=avg_exp,
        min_expense_month=min_exp_m,
        max_expense_month=max_exp_m,
    )


def compare_periods(
    manager: DatabaseManager,
    period_a_start: str,
    period_a_end: str,
    period_b_start: str,
    period_b_end: str,
    group_by: GroupByField = "parent_category",
    transaction_type: Literal["expense", "income"] = "expense",
) -> PeriodComparisonResult:
    a = get_spending_breakdown(
        manager,
        period_a_start,
        period_a_end,
        group_by=group_by,
        transaction_type=transaction_type,
        limit=200,
    )
    b = get_spending_breakdown(
        manager,
        period_b_start,
        period_b_end,
        group_by=group_by,
        transaction_type=transaction_type,
        limit=200,
    )

    map_a = {(g.name, g.parent_name): g.total_base for g in a.groups}
    map_b = {(g.name, g.parent_name): g.total_base for g in b.groups}
    all_keys = set(map_a.keys()) | set(map_b.keys())

    diffs: list[PeriodComparisonGroup] = []
    for name, parent_name in all_keys:
        val_a = map_a.get((name, parent_name), 0.0)
        val_b = map_b.get((name, parent_name), 0.0)
        diff = round_money(val_b - val_a)
        pct = round((diff / val_a) * 100.0, 2) if val_a > 0 else None
        diffs.append(
            PeriodComparisonGroup(
                name=name,
                parent_name=parent_name,
                period_a_base=val_a,
                period_b_base=val_b,
                amount_diff=diff,
                pct_change=pct,
            )
        )
    diffs.sort(key=lambda g: abs(g.amount_diff), reverse=True)

    overall_diff = round_money(b.grand_total_base - a.grand_total_base)
    overall_pct = (
        round((overall_diff / a.grand_total_base) * 100.0, 2) if a.grand_total_base > 0 else None
    )

    return PeriodComparisonResult(
        period_a=f"{period_a_start}..{period_a_end}",
        period_b=f"{period_b_start}..{period_b_end}",
        group_by=group_by,
        transaction_type=transaction_type,
        base_currency=a.base_currency,
        period_a_total_base=a.grand_total_base,
        period_b_total_base=b.grand_total_base,
        amount_diff=overall_diff,
        pct_change=overall_pct,
        groups=diffs,
    )
