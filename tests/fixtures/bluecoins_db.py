from __future__ import annotations

import sqlite3
from pathlib import Path

MICROS = 1_000_000


def _m(amount: float) -> int:
    return int(round(amount * MICROS))


SCHEMA_SQL = """
PRAGMA user_version = 47;

CREATE TABLE "ACCOUNTINGGROUPTABLE"(
    accountingGroupTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    accountGroupName TEXT
);

CREATE TABLE "ACCOUNTTYPETABLE"(
    accountTypeTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    accountTypeName TEXT,
    accountingGroupID INTEGER
);

CREATE TABLE "ACCOUNTSTABLE"(
    accountsTableID INTEGER PRIMARY KEY,
    accountName TEXT,
    accountTypeID INTEGER,
    accountHidden INTEGER,
    accountCurrency TEXT,
    accountConversionRateNew REAL,
    creditLimit INTEGER,
    cutOffDa INTEGER,
    creditCardDueDate INTEGER,
    cashBasedAccounts INTEGER,
    accountSelectorVisibility INTEGER,
    currencyChanged INTEGER,
    accountsExtraColumnInt1 INTEGER,
    accountsExtraColumnInt2 INTEGER,
    accountsExtraColumnString1 TEXT,
    accountsExtraColumnString2 TEXT
);

CREATE TABLE "CATEGORYGROUPTABLE"(
    categoryGroupTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    categoryGroupName TEXT
);

CREATE TABLE "PARENTCATEGORYTABLE"(
    parentCategoryTableID INTEGER PRIMARY KEY,
    parentCategoryName TEXT,
    budgetAmountCategoryParent INTEGER,
    budgetEnabledCategoryParent INTEGER,
    categoryGroupID INTEGER,
    budgetPeriodCategoryParent INTEGER,
    budgetCustomSetupParent TEXT,
    categoryParentExtraColumnInt1 INTEGER,
    categoryParentExtraColumnInt2 INTEGER,
    categoryParentExtraColumnString1 TEXT,
    categoryParentExtraColumnString2 TEXT
);

CREATE TABLE "CHILDCATEGORYTABLE"(
    categoryTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    childCategoryName TEXT,
    budgetAmount INTEGER,
    budgetCustomSetup TEXT,
    budgetEnabledCategoryChild INTEGER,
    budgetPeriod INTEGER,
    childCategoryIcon TEXT,
    categorySelectorVisibility INTEGER,
    parentCategoryID INTEGER,
    categoryExtraColumnInt1 INTEGER,
    categoryExtraColumnInt2 INTEGER,
    categoryExtraColumnString1 TEXT,
    categoryExtraColumnString2 TEXT
);

CREATE TABLE "ITEMTABLE"(
    itemTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    itemName TEXT,
    itemAutoFillVisibility INTEGER
);

CREATE TABLE "LABELSTABLE"(
    labelsTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    labelName TEXT,
    transactionIDLabels INTEGER
);

CREATE TABLE "SETTINGSTABLE"(
    settingsTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    defaultSettings TEXT
);

CREATE TABLE "TRANSACTIONTYPETABLE"(
    transactionTypeTableID INTEGER PRIMARY KEY AUTOINCREMENT,
    transactionTypeName TEXT
);

CREATE TABLE "TRANSACTIONSTABLE"(
    transactionsTableID INTEGER PRIMARY KEY,
    itemID INTEGER,
    amount INTEGER,
    transactionCurrency VARCHAR(5),
    conversionRateNew REAL,
    date TEXT,
    transactionTypeID INTEGER,
    categoryID INTEGER,
    accountID INTEGER,
    notes VARCHAR(255),
    status INTEGER,
    accountReference INTEGER,
    accountPairID INTEGER,
    uidPairID INTEGER,
    deletedTransaction INTEGER,
    newSplitTransactionID INTEGER,
    transferGroupID INTEGER,
    reminderTransaction INTEGER,
    reminderGroupID INTEGER,
    reminderFrequency INTEGER,
    reminderRepeatEvery INTEGER,
    reminderEndingType INTEGER,
    reminderStartDate TEXT,
    reminderEndDate TEXT,
    reminderAfterNoOfOccurences INTEGER,
    reminderAutomaticLogTransaction INTEGER,
    reminderRepeatByDayOfMonth INTEGER,
    reminderExcludeWeekend INTEGER,
    reminderWeekDayMoveSetting INTEGER,
    reminderUnbilled INTEGER,
    creditCardInstallment INTEGER,
    reminderVersion INTEGER,
    dataExtraColumnString1 VARCHAR(255)
);
"""


def create_sample_bluecoins_db(path: Path) -> Path:
    """Build an anonymized v47 Bluecoins SQLite database covering all domain edge cases."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_SQL)

        conn.executemany(
            "INSERT INTO SETTINGSTABLE (settingsTableID, defaultSettings) VALUES (?, ?)",
            [(1, "COP"), (2, "en")],
        )
        conn.executemany(
            "INSERT INTO ACCOUNTINGGROUPTABLE "
            "(accountingGroupTableID, accountGroupName) VALUES (?, ?)",
            [(0, "(Sin cuenta)"), (1, "Activos"), (2, "Pasivos")],
        )
        conn.executemany(
            "INSERT INTO ACCOUNTTYPETABLE "
            "(accountTypeTableID, accountTypeName, accountingGroupID) VALUES (?, ?, ?)",
            [
                (0, "(Sin cuenta)", 0),
                (3, "Banco", 1),
                (5, "Inversiones", 1),
                (8, "Tarjeta de Crédito", 2),
                (15, "Cuentas Virtuales", 1),
            ],
        )
        conn.executemany(
            """INSERT INTO ACCOUNTSTABLE (
                accountsTableID, accountName, accountTypeID, accountHidden,
                accountCurrency, accountConversionRateNew, creditLimit,
                cutOffDa, creditCardDueDate, cashBasedAccounts,
                accountSelectorVisibility, currencyChanged
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, 0)""",
            [
                (1, "(Sin cuenta)", 0, 0, "COP", 1.0, 0, 0, 0),
                (10, "Main Checking", 3, 0, "COP", 1.0, 0, 0, 0),
                (11, "USD Savings", 5, 0, "USD", 0.00025, 0, 0, 0),
                (12, "USD Zero Wallet", 15, 0, "USD", 0.00025, 0, 0, 0),
                (20, "Visa Gold", 8, 0, "COP", 1.0, _m(10_000_000), 20, 5),
                (21, "Old Card", 8, 1, "COP", 1.0, _m(5_000_000), 0, 0),
            ],
        )
        conn.executemany(
            "INSERT INTO CATEGORYGROUPTABLE "
            "(categoryGroupTableID, categoryGroupName) VALUES (?, ?)",
            [(0, "(Sin Categoría)"), (1, "Transferir"), (2, "Ingresos"), (3, "Gastos")],
        )
        conn.executemany(
            """INSERT INTO PARENTCATEGORYTABLE (
                parentCategoryTableID, parentCategoryName, budgetAmountCategoryParent,
                budgetEnabledCategoryParent, categoryGroupID, budgetPeriodCategoryParent
            ) VALUES (?, ?, 0, 0, ?, 3)""",
            [
                (1, "(Sin Categoría)", 0),
                (2, "Transferir", 1),
                (10, "Income", 2),
                (20, "Food", 3),
                (21, "Travel", 3),
            ],
        )
        conn.executemany(
            """INSERT INTO CHILDCATEGORYTABLE (
                categoryTableID, childCategoryName, budgetAmount, budgetEnabledCategoryChild,
                budgetPeriod, categorySelectorVisibility, parentCategoryID
            ) VALUES (?, ?, 0, 0, 3, 1, ?)""",
            [
                (2, "Nueva cuenta", 1),
                (3, "Transferir", 2),
                (100, "Salary", 10),
                (200, "Groceries", 20),
                (201, "Dining", 20),
                (210, "Flights", 21),
            ],
        )
        conn.executemany(
            "INSERT INTO TRANSACTIONTYPETABLE "
            "(transactionTypeTableID, transactionTypeName) VALUES (?, ?)",
            [(2, "Nueva cuenta"), (3, "Gastos"), (4, "Ingresos"), (5, "Transferir")],
        )
        conn.executemany(
            "INSERT INTO ITEMTABLE "
            "(itemTableID, itemName, itemAutoFillVisibility) VALUES (?, ?, 1)",
            [
                (1, "Acme Corp"),
                (2, "Fresh Market"),
                (3, "Transfer"),
                (4, "Bistro Central"),
                (5, "Airline Intl"),
                (6, "Corner Cafe"),
                (7, "FX Exchange"),
            ],
        )

        tx_rows = [
            (100, 3, 0, "COP", 1.0, "2026-01-01 00:00:00", 2, 2, 10, "", 2, 3, 10, 6, 0, 0, None),
            (
                101,
                1,
                _m(5_000_000),
                "COP",
                1.0,
                "2026-01-05 09:00:00",
                4,
                100,
                10,
                "Jan payroll",
                2,
                1,
                10,
                6,
                0,
                0,
                None,
            ),
            (
                102,
                2,
                _m(-300_000),
                "COP",
                1.0,
                "2026-01-10 18:30:00",
                3,
                200,
                10,
                "Weekly groceries",
                2,
                1,
                10,
                6,
                0,
                0,
                None,
            ),
            (
                103,
                3,
                _m(-4_000_000),
                "COP",
                1.0,
                "2026-01-15 12:00:00",
                5,
                3,
                10,
                "Move to savings",
                2,
                1,
                11,
                6,
                0,
                5001,
                None,
            ),
            (
                104,
                3,
                _m(4_000_000),
                "USD",
                0.00025,
                "2026-01-15 12:00:00",
                5,
                3,
                11,
                "Move to savings",
                2,
                2,
                10,
                6,
                0,
                5001,
                None,
            ),
            (
                105,
                7,
                _m(400_000),
                "USD",
                0.00025,
                "2026-01-16 10:00:00",
                5,
                3,
                12,
                "Deposit 100 USD",
                2,
                2,
                10,
                6,
                0,
                5002,
                None,
            ),
            (
                106,
                7,
                _m(-500_000),
                "USD",
                0.00020,
                "2026-01-20 10:00:00",
                5,
                3,
                12,
                "Withdraw 100 USD",
                2,
                1,
                10,
                6,
                0,
                5003,
                None,
            ),
            (
                201,
                1,
                _m(5_000_000),
                "COP",
                1.0,
                "2026-02-05 09:00:00",
                4,
                100,
                10,
                "Feb payroll",
                2,
                1,
                10,
                6,
                0,
                0,
                None,
            ),
            (
                202,
                2,
                _m(-200_000),
                "COP",
                1.0,
                "2026-02-14 20:00:00",
                3,
                200,
                20,
                "Market split",
                2,
                1,
                20,
                6,
                202,
                0,
                None,
            ),
            (
                203,
                4,
                _m(-100_000),
                "COP",
                1.0,
                "2026-02-14 20:00:00",
                3,
                201,
                20,
                "Market split",
                2,
                1,
                20,
                6,
                202,
                0,
                None,
            ),
            (
                204,
                5,
                _m(-400_000),
                "USD",
                0.00025,
                "2026-02-20 23:15:00",
                3,
                210,
                20,
                "Flight ticket",
                0,
                1,
                20,
                6,
                0,
                0,
                None,
            ),
            (
                205,
                6,
                _m(-50_000),
                "COP",
                1.0,
                "2026-02-28 23:55:00",
                3,
                201,
                10,
                "Late coffee",
                2,
                1,
                10,
                6,
                0,
                0,
                None,
            ),
            (
                301,
                4,
                _m(-150_000),
                "COP",
                1.0,
                "2026-03-22 14:00:00",
                3,
                201,
                20,
                "Post-cutoff dinner",
                2,
                1,
                20,
                6,
                0,
                0,
                None,
            ),
            (
                302,
                2,
                _m(-250_000),
                "COP",
                1.0,
                "2026-03-10 11:00:00",
                3,
                200,
                20,
                "Pre-cutoff market",
                2,
                1,
                20,
                6,
                0,
                0,
                None,
            ),
            (
                901,
                2,
                _m(-999_999),
                "COP",
                1.0,
                "2026-02-10 10:00:00",
                3,
                200,
                10,
                "Deleted row",
                2,
                1,
                10,
                5,
                0,
                0,
                None,
            ),
            (
                902,
                5,
                _m(-888_888),
                "COP",
                1.0,
                "2027-01-01 10:00:00",
                3,
                210,
                10,
                "Future reminder",
                0,
                1,
                10,
                6,
                0,
                0,
                9,
            ),
        ]
        conn.executemany(
            """INSERT INTO TRANSACTIONSTABLE (
                transactionsTableID, itemID, amount, transactionCurrency, conversionRateNew,
                date, transactionTypeID, categoryID, accountID, notes, status,
                accountReference, accountPairID, deletedTransaction,
                newSplitTransactionID, transferGroupID, reminderTransaction
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            tx_rows,
        )

        conn.executemany(
            "INSERT INTO LABELSTABLE (labelName, transactionIDLabels) VALUES (?, ?)",
            [
                ("essentials", 102),
                ("essentials", 202),
                ("shared", 202),
                ("shared", 203),
                ("travel", 204),
            ],
        )

        conn.commit()
    finally:
        conn.close()
    return path
