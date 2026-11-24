from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.db.sql_guard import SqlGuardError, execute_readonly_sql


@pytest.fixture()
def db_manager(sample_db_dir: Path, staging_dir: Path) -> Iterator[DatabaseManager]:
    mgr = DatabaseManager(sample_db_dir / "bluecoins.fydb", staging_dir, check_interval_seconds=0.0)
    mgr.initialize()
    yield mgr
    mgr.close()


def test_select_and_cte_succeed(db_manager: DatabaseManager) -> None:
    res = execute_readonly_sql(
        db_manager,
        """
        WITH expenses AS (
            SELECT parent_category, ABS(amount_base) AS amt
            FROM v_transactions
            WHERE transaction_type = 'expense'
        )
        SELECT parent_category, ROUND(SUM(amt), 2) AS total
        FROM expenses
        GROUP BY parent_category
        ORDER BY total DESC;
        """,
    )
    assert res.columns == ["parent_category", "total"]
    assert res.row_count == 2
    assert res.truncated is False
    assert res.rows[0][0] == "Food"


@pytest.mark.parametrize(
    "blocked_sql",
    [
        "DELETE FROM TRANSACTIONSTABLE",
        "UPDATE ACCOUNTSTABLE SET accountName = 'hacked'",
        "INSERT INTO ITEMTABLE (itemName) VALUES ('x')",
        "DROP TABLE ITEMTABLE",
        "PRAGMA table_info(ACCOUNTSTABLE)",
        "ATTACH DATABASE ':memory:' AS extra",
        "CREATE TEMP TABLE evil (x INT)",
        "/* comment */ DELETE FROM ITEMTABLE",
        "SELECT 1; SELECT 2",
        "   ",
    ],
)
def test_mutating_pragma_and_multi_statements_are_blocked(
    db_manager: DatabaseManager, blocked_sql: str
) -> None:
    with pytest.raises(SqlGuardError):
        execute_readonly_sql(db_manager, blocked_sql)


def test_max_rows_truncation_and_cap(db_manager: DatabaseManager) -> None:
    res = execute_readonly_sql(
        db_manager,
        "SELECT transaction_id FROM v_transactions ORDER BY transaction_id",
        max_rows=3,
        max_rows_cap=500,
    )
    assert res.row_count == 3
    assert res.truncated is True

    with pytest.raises(SqlGuardError, match="max_rows"):
        execute_readonly_sql(db_manager, "SELECT 1", max_rows=0, max_rows_cap=500)


def test_query_timeout_aborts_long_running_cte(db_manager: DatabaseManager) -> None:
    heavy_sql = """
    WITH RECURSIVE cnt(x) AS (
        SELECT 1
        UNION ALL
        SELECT x + 1 FROM cnt WHERE x < 50000000
    )
    SELECT SUM(x) FROM cnt
    """
    with pytest.raises(SqlGuardError, match="timed out"):
        execute_readonly_sql(db_manager, heavy_sql, timeout_seconds=0.05)
