from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Literal

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.accounts import (
    AccountInfo,
    AccountListResult,
    CreditCardInfo,
    CreditCardSummaryResult,
    NetWorthBucket,
    NetWorthResult,
)
from bluecoins_mcp.models.common import parse_iso_date, round_money


def _clamped_date(year: int, month: int, day: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


def compute_cycle_start_date(cutoff_day: int, today: date) -> date | None:
    """Return the start date (day after the most recent cutoff) for a credit card cycle."""
    if cutoff_day < 1 or cutoff_day > 31:
        return None
    this_month_cutoff = _clamped_date(today.year, today.month, cutoff_day)
    if today > this_month_cutoff:
        last_cutoff = this_month_cutoff
    else:
        prev_year = today.year - 1 if today.month == 1 else today.year
        prev_month = 12 if today.month == 1 else today.month - 1
        last_cutoff = _clamped_date(prev_year, prev_month, cutoff_day)
    return last_cutoff + timedelta(days=1)


def get_accounts(
    manager: DatabaseManager,
    include_hidden: bool = False,
    accounting_group: Literal["asset", "liability"] | None = None,
    account_type: str | None = None,
    currency: str | None = None,
) -> AccountListResult:
    conditions: list[str] = []
    params: list[object] = []

    if not include_hidden:
        conditions.append("is_hidden = 0")
    if accounting_group:
        conditions.append("accounting_group = ?")
        params.append(accounting_group)
    if account_type:
        conditions.append("LOWER(account_type) LIKE LOWER(?)")
        params.append(f"%{account_type}%")
    if currency:
        conditions.append("UPPER(currency) = UPPER(?)")
        params.append(currency)

    where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM v_accounts {where_sql} "
            "ORDER BY accounting_group, account_type, account_name",
            params,
        ).fetchall()

    accounts: list[AccountInfo] = []
    for row in rows:
        is_cc = int(row["account_type_id"]) == 8 or float(row["credit_limit_base"] or 0.0) > 0.0
        accounts.append(
            AccountInfo(
                account_id=int(row["account_id"]),
                account_name=row["account_name"],
                account_type=row["account_type"],
                accounting_group=row["accounting_group"],
                currency=row["currency"],
                base_currency=row["base_currency"],
                balance_native=round_money(row["balance_native"]),
                balance_base=round_money(row["balance_base"]),
                conversion_rate=float(row["conversion_rate"] or 1.0),
                is_hidden=bool(row["is_hidden"]),
                transaction_count=int(row["transaction_count"]),
                last_transaction_date=row["last_transaction_date"],
                credit_limit_base=round_money(row["credit_limit_base"]) if is_cc else None,
                cutoff_day=int(row["cutoff_day"] or 0) if is_cc else None,
                due_day=int(row["due_day"] or 0) if is_cc else None,
            )
        )

    return AccountListResult(
        base_currency=base_currency,
        account_count=len(accounts),
        accounts=accounts,
    )


def get_net_worth(
    manager: DatabaseManager,
    as_of_date: str | None = None,
    include_hidden: bool = True,
) -> NetWorthResult:
    params: list[object] = []
    date_filter = ""
    notes: str | None = None
    if as_of_date is not None:
        parsed = parse_iso_date(as_of_date, "as_of_date")
        date_filter = "AND t.date < ?"
        params.append(f"{(parsed + timedelta(days=1)).isoformat()} 00:00:00")
        notes = (
            "Historical as_of_date balances value foreign-currency accounts using each account's "
            "current accountConversionRateNew."
        )

    hidden_filter = "" if include_hidden else "AND a.accountHidden = 0"

    sql = f"""
        WITH base_curr AS (
            SELECT defaultSettings AS currency
            FROM SETTINGSTABLE
            WHERE settingsTableID = 1
        ),
        tx_agg AS (
            SELECT
                t.accountID AS account_id,
                SUM(
                    CASE
                        WHEN a.accountCurrency = (SELECT currency FROM base_curr)
                            THEN t.amount / 1000000.0
                        ELSE (t.amount / 1000000.0) * t.conversionRateNew
                    END
                ) AS balance_native
            FROM TRANSACTIONSTABLE t
            JOIN ACCOUNTSTABLE a ON a.accountsTableID = t.accountID
            WHERE t.deletedTransaction = 6
              AND t.reminderTransaction IS NULL
              {date_filter}
            GROUP BY t.accountID
        )
        SELECT
            a.accountsTableID AS account_id,
            at.accountTypeName AS account_type,
            CASE ag.accountingGroupTableID
                WHEN 1 THEN 'asset'
                WHEN 2 THEN 'liability'
                ELSE 'none'
            END AS accounting_group,
            a.accountCurrency AS currency,
            CASE
                WHEN a.accountCurrency = (SELECT currency FROM base_curr)
                    THEN COALESCE(agg.balance_native, 0.0)
                WHEN a.accountConversionRateNew IS NULL OR a.accountConversionRateNew = 0
                    THEN 0.0
                ELSE COALESCE(agg.balance_native, 0.0) / a.accountConversionRateNew
            END AS balance_base
        FROM ACCOUNTSTABLE a
        JOIN ACCOUNTTYPETABLE at ON at.accountTypeTableID = a.accountTypeID
        JOIN ACCOUNTINGGROUPTABLE ag ON ag.accountingGroupTableID = at.accountingGroupID
        LEFT JOIN tx_agg agg ON agg.account_id = a.accountsTableID
        WHERE ag.accountingGroupTableID != 0
          {hidden_filter}
    """

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        rows = conn.execute(sql, params).fetchall()

    assets = 0.0
    liabilities_signed = 0.0
    by_type: dict[str, tuple[float, int]] = {}
    by_curr: dict[str, tuple[float, int]] = {}

    for row in rows:
        bal = float(row["balance_base"] or 0.0)
        if row["accounting_group"] == "asset":
            assets += bal
        elif row["accounting_group"] == "liability":
            liabilities_signed += bal

        t_name = row["account_type"]
        prev_t = by_type.get(t_name, (0.0, 0))
        by_type[t_name] = (prev_t[0] + bal, prev_t[1] + 1)

        c_name = row["currency"]
        prev_c = by_curr.get(c_name, (0.0, 0))
        by_curr[c_name] = (prev_c[0] + bal, prev_c[1] + 1)

    total_assets = round_money(assets)
    total_liabilities = round_money(-liabilities_signed)
    net_worth = round_money(total_assets - total_liabilities)

    type_buckets = sorted(
        [
            NetWorthBucket(name=k, total_base=round_money(v[0]), account_count=v[1])
            for k, v in by_type.items()
        ],
        key=lambda b: abs(b.total_base),
        reverse=True,
    )
    curr_buckets = sorted(
        [
            NetWorthBucket(name=k, total_base=round_money(v[0]), account_count=v[1])
            for k, v in by_curr.items()
        ],
        key=lambda b: abs(b.total_base),
        reverse=True,
    )

    return NetWorthResult(
        as_of_date=as_of_date,
        base_currency=base_currency,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        net_worth=net_worth,
        by_account_type=type_buckets,
        by_currency=curr_buckets,
        notes=notes,
    )


def get_credit_card_summary(
    manager: DatabaseManager,
    include_hidden: bool = False,
    reference_date: date | None = None,
) -> CreditCardSummaryResult:
    today = reference_date or date.today()
    hidden_filter = "" if include_hidden else "AND is_hidden = 0"

    with manager.connection() as conn:
        base_currency = conn.execute(
            "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT * FROM v_accounts
            WHERE (account_type_id = 8 OR credit_limit_base > 0)
              {hidden_filter}
            ORDER BY is_hidden ASC, account_name ASC
            """
        ).fetchall()

        cards: list[CreditCardInfo] = []
        end_excl = f"{(today + timedelta(days=1)).isoformat()} 00:00:00"
        for row in rows:
            bal_base = float(row["balance_base"] or 0.0)
            limit_base = round_money(row["credit_limit_base"])
            owed = round_money(max(0.0, -bal_base))
            available = round_money(max(0.0, limit_base + bal_base)) if limit_base > 0 else 0.0
            util = round((owed / limit_base) * 100.0, 2) if limit_base > 0 else None
            cutoff_day = int(row["cutoff_day"] or 0)
            due_day = int(row["due_day"] or 0)

            cycle_start = compute_cycle_start_date(cutoff_day, today)
            cycle_spend: float | None = None
            if cycle_start is not None:
                spend_row = conn.execute(
                    """
                    SELECT COALESCE(SUM(ABS(amount_base)), 0.0) AS spend
                    FROM v_transactions
                    WHERE account_id = ?
                      AND transaction_type = 'expense'
                      AND date >= ?
                      AND date < ?
                    """,
                    (int(row["account_id"]), f"{cycle_start.isoformat()} 00:00:00", end_excl),
                ).fetchone()
                cycle_spend = round_money(spend_row["spend"])

            cards.append(
                CreditCardInfo(
                    account_id=int(row["account_id"]),
                    account_name=row["account_name"],
                    currency=row["currency"],
                    base_currency=base_currency,
                    is_hidden=bool(row["is_hidden"]),
                    balance_owed=owed,
                    credit_limit_base=limit_base,
                    available_credit_base=available,
                    utilization_pct=util,
                    cutoff_day=cutoff_day,
                    due_day=due_day,
                    cycle_start_date=cycle_start.isoformat() if cycle_start else None,
                    current_cycle_spend_base=cycle_spend,
                )
            )

    total_owed = round_money(sum(c.balance_owed for c in cards))
    total_limit = round_money(sum(c.credit_limit_base for c in cards))
    total_available = round_money(sum(c.available_credit_base for c in cards))
    overall_util = round((total_owed / total_limit) * 100.0, 2) if total_limit > 0 else None

    return CreditCardSummaryResult(
        base_currency=base_currency,
        total_balance_owed=total_owed,
        total_credit_limit_base=total_limit,
        total_available_credit_base=total_available,
        overall_utilization_pct=overall_util,
        cards=cards,
    )
