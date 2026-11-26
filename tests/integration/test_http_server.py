from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from bluecoins_mcp.config import Settings
from bluecoins_mcp.db.manager import DatabaseManager
from bluecoins_mcp.server import create_http_app

VALID_TOKEN_1 = "primary-secret-token-with-at-least-32-chars"
VALID_TOKEN_2 = "rotated-secret-token-with-at-least-32-chars"


@pytest.fixture()
def http_app_and_manager(
    sample_db_dir: Path, staging_dir: Path
) -> Iterator[tuple[Any, DatabaseManager, Path]]:
    settings = Settings(
        bluecoins_data_dir=sample_db_dir,
        db_staging_dir=staging_dir,
        db_sync_check_interval_seconds=0.0,
        auth_mode="bearer",
        mcp_auth_tokens=f"{VALID_TOKEN_1},{VALID_TOKEN_2}",
    )
    app, manager = create_http_app(settings)
    yield app, manager, sample_db_dir / "bluecoins.fydb"
    manager.close()


async def test_health_is_unauthenticated_and_reflects_degraded_sync(
    http_app_and_manager: tuple[Any, DatabaseManager, Path],
) -> None:
    app, manager, source_db = http_app_and_manager
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["db_loaded"] is True
        assert body["sync_status"] == "ok"
        assert "COP" not in resp.text

        source_db.write_bytes(b"corrupt")
        with manager.connection() as conn:
            assert conn.execute("SELECT COUNT(*) FROM v_transactions").fetchone()[0] > 0

        resp2 = await client.get("/health")
        assert resp2.status_code == 200
        assert resp2.json()["status"] == "degraded"
        assert resp2.json()["sync_status"] == "degraded"


async def test_mcp_endpoint_enforces_bearer_auth_and_supports_rotation(
    http_app_and_manager: tuple[Any, DatabaseManager, Path],
) -> None:
    app, _, _ = http_app_and_manager
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }
    base_headers = {"Accept": "application/json, text/event-stream"}

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            r_unauth = await client.post("/mcp", json=init_payload, headers=base_headers)
            assert r_unauth.status_code == 401

            r_bad = await client.post(
                "/mcp",
                json=init_payload,
                headers={
                    **base_headers,
                    "Authorization": "Bearer wrong-token-0000000000000000000000",
                },
            )
            assert r_bad.status_code == 401

            r_ok1 = await client.post(
                "/mcp",
                json=init_payload,
                headers={**base_headers, "Authorization": f"Bearer {VALID_TOKEN_1}"},
            )
            assert r_ok1.status_code == 200

            r_ok2 = await client.post(
                "/mcp",
                json=init_payload,
                headers={**base_headers, "Authorization": f"Bearer {VALID_TOKEN_2}"},
            )
            assert r_ok2.status_code == 200
