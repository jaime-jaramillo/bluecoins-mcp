from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class SqlQueryResult(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    execution_ms: float
