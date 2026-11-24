from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from bluecoins_mcp.config import Settings
from bluecoins_mcp.models.common import date_range_bounds, parse_iso_date, round_money
from tests.fixtures.bluecoins_db import create_sample_bluecoins_db


def test_settings_defaults_and_token_parsing(tmp_path: Path) -> None:
    token_a = "a" * 32
    token_b = "b" * 40
    settings = Settings(
        bluecoins_data_dir=tmp_path,
        mcp_auth_tokens=f" {token_a} , {token_b} ",
        oauth_allowed_identities="Alice@Example.com, sub-123 ",
    )
    assert settings.db_source_path == tmp_path / "bluecoins.fydb"
    assert settings.parsed_auth_tokens == [token_a, token_b]
    assert settings.parsed_oauth_allowed_identities == {"alice@example.com", "sub-123"}


def test_round_money_normalizes_negative_zero() -> None:
    assert round_money(-0.0001) == 0.0
    assert str(round_money(-0.0001)) == "0.0"
    assert round_money(None) == 0.0
    assert round_money(1234.567) == 1234.57


def test_date_range_bounds_inclusive_and_validates() -> None:
    start_ts, end_excl = date_range_bounds("2026-02-01", "2026-02-28")
    assert start_ts == "2026-02-01 00:00:00"
    assert end_excl == "2026-03-01 00:00:00"

    assert str(parse_iso_date("2026-04-15")) == "2026-04-15"

    with pytest.raises(ValueError, match="Invalid ISO date"):
        parse_iso_date("15/04/2026", "start_date")

    with pytest.raises(ValueError, match="start_date must be on or before end_date"):
        date_range_bounds("2026-05-10", "2026-05-01")


def test_synthetic_bluecoins_db_fixture_has_expected_schema_and_rows(tmp_path: Path) -> None:
    db_path = create_sample_bluecoins_db(tmp_path / "bluecoins.fydb")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 47
        assert (
            conn.execute(
                "SELECT defaultSettings FROM SETTINGSTABLE WHERE settingsTableID = 1"
            ).fetchone()[0]
            == "COP"
        )
        active_tx = conn.execute(
            "SELECT COUNT(*) FROM TRANSACTIONSTABLE "
            "WHERE deletedTransaction = 6 AND reminderTransaction IS NULL"
        ).fetchone()[0]
        deleted_tx = conn.execute(
            "SELECT COUNT(*) FROM TRANSACTIONSTABLE WHERE deletedTransaction = 5"
        ).fetchone()[0]
        reminder_tx = conn.execute(
            "SELECT COUNT(*) FROM TRANSACTIONSTABLE WHERE reminderTransaction = 9"
        ).fetchone()[0]
        assert active_tx >= 14
        assert deleted_tx >= 1
        assert reminder_tx >= 1
    finally:
        conn.close()
