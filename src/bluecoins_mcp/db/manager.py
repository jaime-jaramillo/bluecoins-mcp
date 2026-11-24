from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from bluecoins_mcp.db.views import register_semantic_views

logger = logging.getLogger(__name__)

REQUIRED_TABLES = frozenset(
    {
        "TRANSACTIONSTABLE",
        "ACCOUNTSTABLE",
        "CHILDCATEGORYTABLE",
        "PARENTCATEGORYTABLE",
        "SETTINGSTABLE",
    }
)


@dataclass(frozen=True)
class SyncHealth:
    db_loaded: bool
    sync_status: Literal["ok", "degraded"]
    last_sync_utc: str
    last_error: str | None = None


def _sqlite_ro_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro&immutable=1"


class DatabaseManager:
    """Maintains a verified local read-only snapshot of a NAS-synced Bluecoins SQLite file."""

    def __init__(
        self,
        source_path: Path,
        staging_dir: Path,
        check_interval_seconds: float = 5.0,
    ) -> None:
        self._source_path = source_path
        self._staging_dir = staging_dir
        self._check_interval = check_interval_seconds
        self._lock = threading.Lock()
        self._active_snapshot: Path | None = None
        self._obsolete_snapshots: list[Path] = []
        self._source_fingerprint: tuple[int, int, int] | None = None
        self._last_check_monotonic: float = 0.0
        self._last_sync_utc: str = ""
        self._sync_status: Literal["ok", "degraded"] = "ok"
        self._last_error: str | None = None

    def initialize(self) -> None:
        """Copy and verify the initial snapshot. Fails fast if missing or invalid."""
        with self._lock:
            self._staging_dir.mkdir(parents=True, exist_ok=True)
            if not self._source_path.is_file():
                raise FileNotFoundError(
                    f"Bluecoins database not found at configured path: {self._source_path}"
                )
            fingerprint = self._stat_source()
            snapshot = self._stage_and_verify()
            self._active_snapshot = snapshot
            self._source_fingerprint = fingerprint
            self._last_check_monotonic = time.monotonic()
            self._last_sync_utc = datetime.now(UTC).isoformat()
            self._sync_status = "ok"
            self._last_error = None

    def health(self) -> SyncHealth:
        with self._lock:
            return SyncHealth(
                db_loaded=self._active_snapshot is not None,
                sync_status=self._sync_status,
                last_sync_utc=self._last_sync_utc,
                last_error=self._last_error,
            )

    def _stat_source(self) -> tuple[int, int, int]:
        st = self._source_path.stat()
        return (st.st_mtime_ns, st.st_size, st.st_ino)

    def _stage_and_verify(self) -> Path:
        staging_file = self._staging_dir / f"bluecoins-{uuid.uuid4().hex}.fydb"
        try:
            shutil.copyfile(self._source_path, staging_file)
            conn = sqlite3.connect(_sqlite_ro_uri(staging_file), uri=True)
            try:
                check = conn.execute("PRAGMA quick_check").fetchone()
                if not check or check[0] != "ok":
                    raise sqlite3.DatabaseError(f"PRAGMA quick_check failed: {check}")
                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    ).fetchall()
                }
                missing = REQUIRED_TABLES - tables
                if missing:
                    raise sqlite3.DatabaseError(
                        f"Database missing required Bluecoins tables: {sorted(missing)}"
                    )
            finally:
                conn.close()
        except Exception:
            staging_file.unlink(missing_ok=True)
            raise
        return staging_file

    def _maybe_refresh(self) -> Path:
        now = time.monotonic()
        with self._lock:
            if self._active_snapshot is None:
                raise RuntimeError("DatabaseManager.initialize() must be called before querying.")
            self._sweep_obsolete()
            if (now - self._last_check_monotonic) < self._check_interval:
                return self._active_snapshot

            self._last_check_monotonic = now
            try:
                fingerprint = self._stat_source()
                if fingerprint != self._source_fingerprint or self._sync_status == "degraded":
                    new_snapshot = self._stage_and_verify()
                    old_snapshot = self._active_snapshot
                    self._active_snapshot = new_snapshot
                    self._source_fingerprint = fingerprint
                    self._last_sync_utc = datetime.now(UTC).isoformat()
                    self._sync_status = "ok"
                    self._last_error = None
                    if old_snapshot is not None:
                        self._obsolete_snapshots.append(old_snapshot)
                        self._sweep_obsolete()
                    logger.info("Bluecoins database snapshot refreshed successfully")
            except Exception as exc:
                self._sync_status = "degraded"
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.warning(
                    "Failed to refresh Bluecoins snapshot; serving last valid snapshot: %s",
                    self._last_error,
                )
            return self._active_snapshot

    def _sweep_obsolete(self) -> None:
        remaining: list[Path] = []
        for path in self._obsolete_snapshots:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                remaining.append(path)
        self._obsolete_snapshots = remaining

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Open a read-only SQLite connection with semantic TEMP VIEWs registered."""
        snapshot = self._maybe_refresh()
        conn = sqlite3.connect(_sqlite_ro_uri(snapshot), uri=True)
        try:
            conn.row_factory = sqlite3.Row
            register_semantic_views(conn)
            conn.execute("PRAGMA query_only = ON")
            yield conn
        finally:
            conn.close()

    def close(self) -> None:
        with self._lock:
            if self._active_snapshot is not None:
                self._obsolete_snapshots.append(self._active_snapshot)
                self._active_snapshot = None
            self._sweep_obsolete()
