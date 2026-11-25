from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.repositories.analytics import (
    compare_periods,
    get_cash_flow,
    get_monthly_trends,
    get_spending_breakdown,
)


@pytest.fixture()
def db_manager(sample_db_dir: Path, staging_dir: Path) -> Iterator[DatabaseManager]:
    mgr = DatabaseManager(sample_db_dir / "bluecoins.fydb", staging_dir, check_interval_seconds=0.0)
    mgr.initialize()
    yield mgr
    mgr.close()


def test_cash_flow_excludes_transfers_deleted_and_reminders(db_manager: DatabaseManager) -> None:
    jan = get_cash_flow(db_manager, "2026-01-01", "2026-01-31")
    assert jan.total_income == pytest.approx(5_000_000.0)
    assert jan.total_expenses == pytest.approx(300_000.0)
    assert jan.net_cash_flow == pytest.approx(4_700_000.0)
    assert jan.savings_rate_pct == pytest.approx(94.0)
    assert jan.income_count == 1
    assert jan.expense_count == 1


def test_spending_breakdown_parent_and_multi_label(db_manager: DatabaseManager) -> None:
    by_parent = get_spending_breakdown(
        db_manager, "2026-02-01", "2026-02-28", group_by="parent_category"
    )
    assert by_parent.grand_total_base == pytest.approx(750_000.0)
    assert by_parent.total_transactions == 4
    names = {g.name: g.total_base for g in by_parent.groups}
    assert names == {"Travel": 400_000.0, "Food": 350_000.0}

    by_label = get_spending_breakdown(db_manager, "2026-02-01", "2026-02-28", group_by="label")
    assert by_label.grand_total_base == pytest.approx(750_000.0)
    label_totals = {g.name: g.total_base for g in by_label.groups}
    assert label_totals["travel"] == pytest.approx(400_000.0)
    assert label_totals["shared"] == pytest.approx(300_000.0)
    assert label_totals["essentials"] == pytest.approx(200_000.0)
    assert label_totals["(Unlabeled)"] == pytest.approx(50_000.0)


def test_monthly_trends_and_period_comparison(db_manager: DatabaseManager) -> None:
    trends = get_monthly_trends(db_manager, months=3)
    assert [p.year_month for p in trends.months] == ["2026-01", "2026-02", "2026-03"]
    assert trends.months[0].expenses_base == pytest.approx(300_000.0)
    assert trends.months[1].expenses_base == pytest.approx(750_000.0)
    assert trends.months[2].expenses_base == pytest.approx(400_000.0)

    comp = compare_periods(
        db_manager,
        period_a_start="2026-01-01",
        period_a_end="2026-01-31",
        period_b_start="2026-02-01",
        period_b_end="2026-02-28",
        group_by="parent_category",
    )
    assert comp.period_a_total_base == pytest.approx(300_000.0)
    assert comp.period_b_total_base == pytest.approx(750_000.0)
    assert comp.amount_diff == pytest.approx(450_000.0)
    assert comp.pct_change == pytest.approx(150.0)
    assert comp.groups[0].name == "Travel"
    assert comp.groups[0].amount_diff == pytest.approx(400_000.0)
