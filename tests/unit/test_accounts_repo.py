from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.repositories.accounts import (
    compute_cycle_start_date,
    get_accounts,
    get_credit_card_summary,
    get_net_worth,
)


@pytest.fixture()
def db_manager(sample_db_dir: Path, staging_dir: Path) -> Iterator[DatabaseManager]:
    mgr = DatabaseManager(sample_db_dir / "bluecoins.fydb", staging_dir, check_interval_seconds=0.0)
    mgr.initialize()
    yield mgr
    mgr.close()


def test_get_accounts_filters_hidden_and_excludes_placeholder(db_manager: DatabaseManager) -> None:
    visible = get_accounts(db_manager, include_hidden=False)
    names = {a.account_name for a in visible.accounts}
    assert "(Sin cuenta)" not in names
    assert "Old Card" not in names
    assert names == {"Main Checking", "USD Savings", "USD Zero Wallet", "Visa Gold"}

    all_acc = get_accounts(db_manager, include_hidden=True)
    assert "Old Card" in {a.account_name for a in all_acc.accounts}

    checking = next(a for a in visible.accounts if a.account_name == "Main Checking")
    assert checking.balance_base == pytest.approx(5_650_000.0)


def test_get_net_worth_current_and_historical(db_manager: DatabaseManager) -> None:
    nw = get_net_worth(db_manager)
    assert nw.total_assets == pytest.approx(9_650_000.0)
    assert nw.total_liabilities == pytest.approx(1_100_000.0)
    assert nw.net_worth == pytest.approx(8_550_000.0)

    jan_nw = get_net_worth(db_manager, as_of_date="2026-01-31")
    assert jan_nw.total_assets == pytest.approx(4_700_000.0)
    assert jan_nw.total_liabilities == pytest.approx(0.0)
    assert jan_nw.net_worth == pytest.approx(4_700_000.0)


def test_credit_card_cycle_date_and_summary(db_manager: DatabaseManager) -> None:
    assert compute_cycle_start_date(31, date(2026, 3, 5)) == date(2026, 3, 1)
    assert compute_cycle_start_date(20, date(2026, 3, 25)) == date(2026, 3, 21)
    assert compute_cycle_start_date(20, date(2026, 3, 20)) == date(2026, 2, 21)
    assert compute_cycle_start_date(0, date(2026, 3, 25)) is None

    summary = get_credit_card_summary(
        db_manager, include_hidden=True, reference_date=date(2026, 3, 25)
    )
    cards = {c.account_name: c for c in summary.cards}
    visa = cards["Visa Gold"]
    assert visa.balance_owed == pytest.approx(1_100_000.0)
    assert visa.credit_limit_base == pytest.approx(10_000_000.0)
    assert visa.available_credit_base == pytest.approx(8_900_000.0)
    assert visa.utilization_pct == pytest.approx(11.0)
    assert visa.cycle_start_date == "2026-03-21"
    assert visa.current_cycle_spend_base == pytest.approx(150_000.0)

    old = cards["Old Card"]
    assert old.cycle_start_date is None
    assert old.current_cycle_spend_base is None
