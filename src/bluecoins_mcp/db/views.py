from __future__ import annotations

import sqlite3

SEMANTIC_VIEWS_SQL = """
CREATE TEMP VIEW IF NOT EXISTS v_categories AS
SELECT
    c.categoryTableID AS category_id,
    c.childCategoryName AS child_category,
    p.parentCategoryTableID AS parent_category_id,
    p.parentCategoryName AS parent_category,
    cg.categoryGroupTableID AS category_group_id,
    CASE cg.categoryGroupTableID
        WHEN 1 THEN 'transfer'
        WHEN 2 THEN 'income'
        WHEN 3 THEN 'expense'
        ELSE 'none'
    END AS category_group
FROM CHILDCATEGORYTABLE c
JOIN PARENTCATEGORYTABLE p ON p.parentCategoryTableID = c.parentCategoryID
JOIN CATEGORYGROUPTABLE cg ON cg.categoryGroupTableID = p.categoryGroupID;

CREATE TEMP VIEW IF NOT EXISTS v_transactions AS
WITH base_curr AS (
    SELECT defaultSettings AS currency
    FROM SETTINGSTABLE
    WHERE settingsTableID = 1
),
tx_labels AS (
    SELECT
        transactionIDLabels AS transaction_id,
        GROUP_CONCAT(labelName, ', ') AS labels
    FROM (
        SELECT DISTINCT transactionIDLabels, labelName
        FROM LABELSTABLE
        ORDER BY labelName
    )
    GROUP BY transactionIDLabels
)
SELECT
    t.transactionsTableID AS transaction_id,
    t.date AS date,
    substr(t.date, 1, 7) AS year_month,
    t.transactionTypeID AS transaction_type_id,
    CASE t.transactionTypeID
        WHEN 2 THEN 'new_account'
        WHEN 3 THEN 'expense'
        WHEN 4 THEN 'income'
        WHEN 5 THEN 'transfer'
        ELSE 'other'
    END AS transaction_type,
    t.amount / 1000000.0 AS amount_base,
    (SELECT currency FROM base_curr) AS base_currency,
    (t.amount / 1000000.0) * t.conversionRateNew AS amount_tx,
    t.transactionCurrency AS transaction_currency,
    t.conversionRateNew AS conversion_rate,
    t.accountID AS account_id,
    a.accountName AS account_name,
    at.accountTypeName AS account_type,
    CASE ag.accountingGroupTableID
        WHEN 1 THEN 'asset'
        WHEN 2 THEN 'liability'
        ELSE 'none'
    END AS accounting_group,
    a.accountCurrency AS account_currency,
    a.accountHidden AS account_hidden,
    t.categoryID AS category_id,
    c.childCategoryName AS child_category,
    p.parentCategoryTableID AS parent_category_id,
    p.parentCategoryName AS parent_category,
    CASE cg.categoryGroupTableID
        WHEN 1 THEN 'transfer'
        WHEN 2 THEN 'income'
        WHEN 3 THEN 'expense'
        ELSE 'none'
    END AS category_group,
    t.itemID AS item_id,
    COALESCE(i.itemName, '') AS item_name,
    COALESCE(t.notes, '') AS notes,
    t.status AS status_code,
    CASE t.status
        WHEN 0 THEN 'unreconciled'
        WHEN 2 THEN 'cleared'
        ELSE 'status_' || CAST(t.status AS TEXT)
    END AS status,
    t.accountReference AS account_reference,
    t.transferGroupID AS transfer_group_id,
    t.accountPairID AS account_pair_id,
    t.newSplitTransactionID AS split_group_id,
    COALESCE(tl.labels, '') AS labels
FROM TRANSACTIONSTABLE t
JOIN ACCOUNTSTABLE a ON a.accountsTableID = t.accountID
JOIN ACCOUNTTYPETABLE at ON at.accountTypeTableID = a.accountTypeID
JOIN ACCOUNTINGGROUPTABLE ag ON ag.accountingGroupTableID = at.accountingGroupID
LEFT JOIN CHILDCATEGORYTABLE c ON c.categoryTableID = t.categoryID
LEFT JOIN PARENTCATEGORYTABLE p ON p.parentCategoryTableID = c.parentCategoryID
LEFT JOIN CATEGORYGROUPTABLE cg ON cg.categoryGroupTableID = p.categoryGroupID
LEFT JOIN ITEMTABLE i ON i.itemTableID = t.itemID
LEFT JOIN tx_labels tl ON tl.transaction_id = t.transactionsTableID
WHERE t.deletedTransaction = 6
  AND t.reminderTransaction IS NULL;

CREATE TEMP VIEW IF NOT EXISTS v_accounts AS
WITH base_curr AS (
    SELECT defaultSettings AS currency
    FROM SETTINGSTABLE
    WHERE settingsTableID = 1
),
tx_agg AS (
    SELECT
        t.accountID AS account_id,
        COUNT(*) AS transaction_count,
        MAX(t.date) AS last_transaction_date,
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
    GROUP BY t.accountID
)
SELECT
    a.accountsTableID AS account_id,
    a.accountName AS account_name,
    a.accountTypeID AS account_type_id,
    at.accountTypeName AS account_type,
    CASE ag.accountingGroupTableID
        WHEN 1 THEN 'asset'
        WHEN 2 THEN 'liability'
        ELSE 'none'
    END AS accounting_group,
    a.accountHidden AS is_hidden,
    a.accountCurrency AS currency,
    (SELECT currency FROM base_curr) AS base_currency,
    a.accountConversionRateNew AS conversion_rate,
    a.creditLimit / 1000000.0 AS credit_limit_base,
    a.cutOffDa AS cutoff_day,
    a.creditCardDueDate AS due_day,
    COALESCE(agg.balance_native, 0.0) AS balance_native,
    CASE
        WHEN a.accountCurrency = (SELECT currency FROM base_curr)
            THEN COALESCE(agg.balance_native, 0.0)
        WHEN a.accountConversionRateNew IS NULL OR a.accountConversionRateNew = 0
            THEN 0.0
        ELSE COALESCE(agg.balance_native, 0.0) / a.accountConversionRateNew
    END AS balance_base,
    COALESCE(agg.transaction_count, 0) AS transaction_count,
    agg.last_transaction_date AS last_transaction_date
FROM ACCOUNTSTABLE a
JOIN ACCOUNTTYPETABLE at ON at.accountTypeTableID = a.accountTypeID
JOIN ACCOUNTINGGROUPTABLE ag ON ag.accountingGroupTableID = at.accountingGroupID
LEFT JOIN tx_agg agg ON agg.account_id = a.accountsTableID
WHERE ag.accountingGroupTableID != 0;

CREATE TEMP VIEW IF NOT EXISTS v_transfers AS
SELECT
    out_tx.transfer_group_id AS transfer_group_id,
    out_tx.date AS date,
    out_tx.account_id AS from_account_id,
    out_tx.account_name AS from_account,
    in_tx.account_id AS to_account_id,
    in_tx.account_name AS to_account,
    ABS(out_tx.amount_base) AS amount_base,
    out_tx.base_currency AS base_currency,
    ABS(out_tx.amount_tx) AS from_amount_tx,
    out_tx.transaction_currency AS from_currency,
    ABS(in_tx.amount_tx) AS to_amount_tx,
    in_tx.transaction_currency AS to_currency,
    out_tx.notes AS notes
FROM v_transactions out_tx
JOIN v_transactions in_tx
  ON in_tx.transfer_group_id = out_tx.transfer_group_id
 AND out_tx.account_reference = 1
 AND in_tx.account_reference = 2
WHERE out_tx.transaction_type = 'transfer'
  AND out_tx.transfer_group_id > 0;
"""

SCHEMA_DOCUMENTATION = """# Bluecoins Semantic Views & Schema Guide

Prefer querying the pre-built semantic TEMP views (`v_transactions`, `v_accounts`,
`v_categories`, `v_transfers`) rather than raw Bluecoins tables. They automatically:
- Scale Bluecoins micro-integer amounts by `1,000,000`
- Exclude soft-deleted rows (`deletedTransaction = 5`) and future reminders
  (`reminderTransaction = 9`)
- Compute FX-accurate balances for foreign-currency accounts (`USD`, `EUR`, etc.)
- Exclude system `(Sin cuenta)` placeholder accounts

## Semantic Views

### `v_transactions`
Active posted transactions.
- Columns: `transaction_id`, `date` (`YYYY-MM-DD HH:MM:SS`), `year_month` (`YYYY-MM`),
  `transaction_type_id`, `transaction_type` (`expense`|`income`|`transfer`|`new_account`),
  `amount_base` (negative for expenses, positive for income), `base_currency`, `amount_tx`,
  `transaction_currency`, `conversion_rate`, `account_id`, `account_name`, `account_type`,
  `accounting_group` (`asset`|`liability`), `account_currency`, `account_hidden`,
  `category_id`, `child_category`, `parent_category_id`, `parent_category`, `category_group`,
  `item_id`, `item_name`, `notes`, `status_code`, `status`, `account_reference`,
  `transfer_group_id`, `account_pair_id`, `split_group_id`, `labels`.

### `v_accounts`
User accounts with live balances.
- Columns: `account_id`, `account_name`, `account_type_id`, `account_type`,
  `accounting_group` (`asset`|`liability`), `is_hidden` (0/1), `currency`, `base_currency`,
  `conversion_rate`, `credit_limit_base`, `cutoff_day`, `due_day`, `balance_native`,
  `balance_base` (negative on liabilities when owed), `transaction_count`,
  `last_transaction_date`.

### `v_categories`
- Columns: `category_id`, `child_category`, `parent_category_id`, `parent_category`,
  `category_group_id`, `category_group`.

### `v_transfers`
- Columns: `transfer_group_id`, `date`, `from_account_id`, `from_account`, `to_account_id`,
  `to_account`, `amount_base`, `base_currency`, `from_amount_tx`, `from_currency`,
  `to_amount_tx`, `to_currency`, `notes`.

## Example Queries
```sql
-- Top 10 payees by expense in 2026
SELECT item_name, ROUND(SUM(ABS(amount_base)), 2) AS total_spent, COUNT(*) AS tx_count
FROM v_transactions
WHERE transaction_type = 'expense' AND date >= '2026-01-01 00:00:00'
GROUP BY item_name
ORDER BY total_spent DESC
LIMIT 10;
```
"""


def register_semantic_views(conn: sqlite3.Connection) -> None:
    """Register read-only semantic TEMP VIEWs on a connection."""
    conn.executescript(SEMANTIC_VIEWS_SQL)
