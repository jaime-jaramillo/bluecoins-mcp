from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from bluecoins_mcp.db.manager import DatabaseManager


def test_database_manager_fails_fast_if_missing_on_startup(tmp_path: Path) -> None:
    mgr = DatabaseManager(
        source_path=tmp_path / "missing.fydb",
        staging_dir=tmp_path / "staging",
        check_interval_seconds=0.0,
    )
    with pytest.raises(FileNotFoundError):
        mgr.initialize()


def test_semantic_views_apply_bluecoins_rules(sample_db_dir: Path, staging_dir: Path) -> None:
    mgr = DatabaseManager(
        source_path=sample_db_dir / "bluecoins.fydb",
        staging_dir=staging_dir,
        check_interval_seconds=0.0,
    )
    mgr.initialize()
    try:
        with mgr.connection() as conn:
            # v_transactions excludes deleted (901) and reminder (902)
            ids = {
                r["transaction_id"]
                for r in conn.execute("SELECT transaction_id FROM v_transactions")
            }
            assert 901 not in ids
            assert 902 not in ids
            assert 202 in ids

            # Multi-label aggregation on tx 202
            tx202 = conn.execute(
                "SELECT * FROM v_transactions WHERE transaction_id = 202"
            ).fetchone()
            assert tx202["amount_base"] == pytest.approx(-200_000.0)
            assert set(tx202["labels"].split(", ")) == {"essentials", "shared"}

            # USD tx on COP card has both base and tx currency amounts
            tx204 = conn.execute(
                "SELECT * FROM v_transactions WHERE transaction_id = 204"
            ).fetchone()
            assert tx204["amount_base"] == pytest.approx(-400_000.0)
            assert tx204["amount_tx"] == pytest.approx(-100.0)
            assert tx204["transaction_currency"] == "USD"

            # v_accounts excludes (Sin cuenta) placeholder and fixes USD FX drift
            accounts = {r["account_name"]: r for r in conn.execute("SELECT * FROM v_accounts")}
            assert "(Sin cuenta)" not in accounts
            assert accounts["USD Zero Wallet"]["balance_native"] == pytest.approx(0.0)
            assert accounts["USD Zero Wallet"]["balance_base"] == pytest.approx(0.0)
            assert accounts["USD Savings"]["balance_native"] == pytest.approx(1000.0)
            assert accounts["USD Savings"]["balance_base"] == pytest.approx(4_000_000.0)

            # v_transfers pairs transferGroupID=5001
            transfers = conn.execute(
                "SELECT * FROM v_transfers WHERE transfer_group_id = 5001"
            ).fetchall()
            assert len(transfers) == 1
            assert transfers[0]["from_account"] == "Main Checking"
            assert transfers[0]["to_account"] == "USD Savings"
    finally:
        mgr.close()


def test_hot_reload_on_atomic_rename_and_fallback_on_corrupt_write(
    sample_db_dir: Path, staging_dir: Path, tmp_path: Path
) -> None:
    source = sample_db_dir / "bluecoins.fydb"
    mgr = DatabaseManager(source_path=source, staging_dir=staging_dir, check_interval_seconds=0.0)
    mgr.initialize()
    try:
        with mgr.connection() as conn:
            initial_count = conn.execute("SELECT COUNT(*) FROM v_transactions").fetchone()[0]

        # Simulate NAS sync replacing the file via atomic rename with a new transaction
        updated = tmp_path / "updated.fydb"
        updated.write_bytes(source.read_bytes())
        wconn = sqlite3.connect(updated)
        try:
            wconn.execute(
                """INSERT INTO TRANSACTIONSTABLE (
                    transactionsTableID, itemID, amount, transactionCurrency, conversionRateNew,
                    date, transactionTypeID, categoryID, accountID, notes, status,
                    accountReference, accountPairID, deletedTransaction,
                    newSplitTransactionID, transferGroupID, reminderTransaction
                ) VALUES (401, 6, -25000000000, 'COP', 1.0, '2026-03-25 10:00:00',
                          3, 201, 10, 'New coffee', 2, 1, 10, 6, 0, 0, NULL)"""
            )
            wconn.commit()
        finally:
            wconn.close()
        os.replace(updated, source)

        with mgr.connection() as conn:
            reloaded_count = conn.execute("SELECT COUNT(*) FROM v_transactions").fetchone()[0]
        assert reloaded_count == initial_count + 1
        assert mgr.health().sync_status == "ok"

        # Simulate mid-sync truncated/corrupt overwrite
        source.write_bytes(b"corrupted partial sqlite bytes")
        with mgr.connection() as conn:
            still_serving_count = conn.execute("SELECT COUNT(*) FROM v_transactions").fetchone()[0]
        assert still_serving_count == initial_count + 1
        assert mgr.health().sync_status == "degraded"
    finally:
        mgr.close()
