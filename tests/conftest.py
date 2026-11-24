from __future__ import annotations

from pathlib import Path

import pytest

from tests.fixtures.bluecoins_db import create_sample_bluecoins_db


@pytest.fixture()
def sample_db_dir(tmp_path: Path) -> Path:
    data_dir = tmp_path / "nas_data"
    create_sample_bluecoins_db(data_dir / "bluecoins.fydb")
    return data_dir


@pytest.fixture()
def staging_dir(tmp_path: Path) -> Path:
    return tmp_path / "staging"
