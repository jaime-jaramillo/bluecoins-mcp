from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.client import Client

from bluecoins_mcp.config import Settings
from bluecoins_mcp.server import create_server

EXPECTED_TOOLS = {
    "get_database_overview",
    "list_categories",
    "list_labels",
    "search_transactions",
    "get_transaction_details",
    "get_cash_flow",
    "get_spending_breakdown",
    "get_monthly_trends",
    "compare_periods",
    "get_accounts",
    "get_net_worth",
    "get_credit_card_summary",
    "run_sql_query",
}


def _as_dict(result: Any) -> dict[str, Any]:
    if hasattr(result, "structured_content") and isinstance(result.structured_content, dict):
        return result.structured_content
    if hasattr(result, "data"):
        data = result.data
        if isinstance(data, dict):
            return data
        if hasattr(data, "model_dump"):
            dumped: dict[str, Any] = data.model_dump()
            return dumped
    text = result.content[0].text
    parsed: dict[str, Any] = json.loads(text)
    return parsed


@pytest.fixture()
def mcp_server(sample_db_dir: Path, staging_dir: Path) -> Iterator[FastMCP]:
    settings = Settings(
        bluecoins_data_dir=sample_db_dir,
        db_staging_dir=staging_dir,
        auth_mode="none",
        allow_unauthenticated=True,
    )
    mcp, manager = create_server(settings)
    yield mcp
    manager.close()


async def test_all_13_tools_and_2_resources_registered_with_readonly_annotations(
    mcp_server: FastMCP,
) -> None:
    async with Client(mcp_server) as client:
        tools = await client.list_tools()
        tool_names = {t.name for t in tools}
        assert tool_names == EXPECTED_TOOLS
        for tool in tools:
            assert tool.annotations is not None
            assert tool.annotations.read_only_hint is True
            assert tool.annotations.destructive_hint is False
            assert tool.annotations.idempotent_hint is True
            assert tool.annotations.open_world_hint is False

        resources = await client.list_resources()
        uris = {str(r.uri) for r in resources}
        assert {"bluecoins://info", "bluecoins://schema"} <= uris

        info_res = await client.read_resource("bluecoins://info")
        info_text = getattr(info_res[0], "text", "")
        info_data = json.loads(info_text)
        assert info_data["default_currency"] == "COP"

        schema_res = await client.read_resource("bluecoins://schema")
        schema_text = getattr(schema_res[0], "text", "")
        assert "v_transactions" in schema_text


async def test_end_to_end_tool_invocations(mcp_server: FastMCP) -> None:
    async with Client(mcp_server) as client:
        overview = _as_dict(await client.call_tool("get_database_overview", {}))
        assert overview["default_currency"] == "COP"

        txs = _as_dict(
            await client.call_tool(
                "search_transactions",
                {
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-28",
                    "transaction_type": "expense",
                },
            )
        )
        assert txs["total_count"] == 4

        nw = _as_dict(await client.call_tool("get_net_worth", {}))
        assert nw["net_worth"] == pytest.approx(8_550_000.0)

        sql_ok = _as_dict(
            await client.call_tool(
                "run_sql_query",
                {"sql": "SELECT COUNT(*) AS n FROM v_accounts"},
            )
        )
        assert sql_ok["rows"] == [[5]]

        with pytest.raises(Exception, match="blocked"):
            await client.call_tool("run_sql_query", {"sql": "DELETE FROM ITEMTABLE"})
