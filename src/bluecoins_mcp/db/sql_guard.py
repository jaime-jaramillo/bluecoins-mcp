from __future__ import annotations

import sqlite3
import time

from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.models.sql import SqlQueryResult

ALLOWED_AUTHORIZER_ACTIONS = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
    }
)


class SqlGuardError(ValueError):
    """Raised when a user-supplied SQL query violates read-only guardrails or fails."""


def _readonly_authorizer(
    action_code: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger_name: str | None,
) -> int:
    if action_code in ALLOWED_AUTHORIZER_ACTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _strip_single_statement(sql: str) -> str:
    cleaned = sql.strip()
    if not cleaned:
        raise SqlGuardError("SQL query must not be empty.")
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise SqlGuardError("SQL query must not be empty.")

    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    n = len(cleaned)
    while i < n:
        ch = cleaned[i]
        nxt = cleaned[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_single:
            if ch == "'" and nxt == "'":
                i += 1
            elif ch == "'":
                in_single = False
        elif in_double:
            if ch == '"' and nxt == '"':
                i += 1
            elif ch == '"':
                in_double = False
        else:
            if ch == "-" and nxt == "-":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == ";":
                raise SqlGuardError("Only a single SQL SELECT statement is permitted.")
        i += 1
    return cleaned


def execute_readonly_sql(
    manager: DatabaseManager,
    sql: str,
    max_rows: int = 100,
    max_rows_cap: int = 500,
    timeout_seconds: float = 5.0,
) -> SqlQueryResult:
    """Execute a single read-only SQL statement with engine-level authorizer and timeout."""
    if max_rows < 1 or max_rows > max_rows_cap:
        raise SqlGuardError(f"max_rows must be between 1 and {max_rows_cap} (got {max_rows}).")

    statement = _strip_single_statement(sql)
    started = time.perf_counter()
    deadline = started + timeout_seconds

    def _progress_handler() -> int:
        return 1 if time.perf_counter() >= deadline else 0

    with manager.connection() as conn:
        conn.set_authorizer(_readonly_authorizer)
        conn.set_progress_handler(_progress_handler, 1000)
        try:
            cursor = conn.execute(statement)
            columns = [desc[0] for desc in (cursor.description or [])]
            fetched = cursor.fetchmany(max_rows + 1)
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if "interrupted" in msg:
                raise SqlGuardError(f"SQL query timed out after {timeout_seconds:.1f}s.") from exc
            if "not authorized" in msg:
                raise SqlGuardError(
                    "SQL statement blocked: only read-only SELECT queries are permitted."
                ) from exc
            raise SqlGuardError(f"SQL execution error: {exc}") from exc
        except sqlite3.DatabaseError as exc:
            msg = str(exc).lower()
            if "not authorized" in msg:
                raise SqlGuardError(
                    "SQL statement blocked: only read-only SELECT queries are permitted."
                ) from exc
            raise SqlGuardError(f"SQL error: {exc}") from exc
        finally:
            conn.set_progress_handler(None, 0)
            conn.set_authorizer(None)

    truncated = len(fetched) > max_rows
    rows = [list(row) for row in fetched[:max_rows]]
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return SqlQueryResult(
        columns=columns,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        execution_ms=elapsed_ms,
    )
