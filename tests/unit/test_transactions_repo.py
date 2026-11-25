from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.repositories.metadata import (
    get_database_overview,
    list_categories,
    list_labels,
)
from bluecoins_mcp.repositories.transactions import (
    get_transaction_details,
    search_transactions,
)


@pytest.fixture()
def db_manager(sample_db_dir: Path, staging_dir: Path) -> Iterator[DatabaseManager]:
    mgr = DatabaseManager(sample_db_dir / "bluecoins.fydb", staging_dir, check_interval_seconds=0.0)
    mgr.initialize()
    yield mgr
    mgr.close()


def test_metadata_overview_categories_and_labels(db_manager: DatabaseManager) -> None:
    overview = get_database_overview(db_manager)
    assert overview.default_currency == "COP"
    assert overview.schema_version == 47
    assert overview.active_transactions == 14
    assert overview.active_accounts == 4
    assert overview.hidden_accounts == 1
    assert set(overview.currencies) == {"COP", "USD"}
    assert overview.earliest_date == "2026-01-01"
    assert overview.latest_date == "2026-03-22"

    expense_cats = list_categories(db_manager, category_group="expense")
    parent_names = {c.parent_category for c in expense_cats}
    assert parent_names == {"Food", "Travel"}

    labels = {lb.label: lb.transaction_count for lb in list_labels(db_manager)}
    assert labels == {"essentials": 2, "shared": 2, "travel": 1}


def test_search_transactions_filters_pagination_and_total_sum(db_manager: DatabaseManager) -> None:
    feb_expenses = search_transactions(
        db_manager,
        start_date="2026-02-01",
        end_date="2026-02-28",
        transaction_type="expense",
        limit=2,
        offset=0,
    )
    assert feb_expenses.total_count == 4
    assert feb_expenses.returned_count == 2
    assert feb_expenses.sum_base == pytest.approx(-750_000.0)
    assert feb_expenses.transactions[0].transaction_id == 205

    shared = search_transactions(db_manager, label="shared", min_amount=150_000)
    assert [t.transaction_id for t in shared.transactions] == [202]

    flight = search_transactions(db_manager, query="ticket")
    assert [t.transaction_id for t in flight.transactions] == [204]


def test_get_transaction_details_resolves_splits_and_transfers(db_manager: DatabaseManager) -> None:
    split_detail = get_transaction_details(db_manager, 202)
    assert split_detail.transaction.transaction_id == 202
    assert set(split_detail.transaction.labels) == {"essentials", "shared"}
    assert [s.transaction_id for s in split_detail.split_siblings] == [203]
    assert split_detail.transfer_counterpart is None

    transfer_detail = get_transaction_details(db_manager, 103)
    assert transfer_detail.transfer_counterpart is not None
    assert transfer_detail.transfer_counterpart.transaction_id == 104
    assert transfer_detail.transfer_counterpart.account_name == "USD Savings"

    with pytest.raises(ValueError, match="not found"):
        get_transaction_details(db_manager, 999999)
