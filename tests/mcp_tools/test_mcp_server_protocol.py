"""The in-repo Python MCP server, exercised through a real MCP client session.

Why these go through the protocol: the SDK sits between a client and the tool
handlers. A newer SDK can start refusing a call before its handler runs, and a
test that calls the handler directly cannot see that. The server is unused in
production and must keep answering as it always has (its own error text, in a
normal result) until someone decides otherwise.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools.missions import MISSION_TOOLS

pytestmark = pytest.mark.asyncio


def _only_text(result) -> str:
    assert len(result.content) == 1
    assert result.content[0].type == "text"
    return result.content[0].text


async def test_client_sees_every_tool_with_its_declared_schema():
    async with create_connected_server_and_client_session(create_mcp_server()) as client:
        listed = await client.list_tools()

    assert [tool.name for tool in listed.tools] == [tool.name for tool in MISSION_TOOLS]
    assert {tool.name: tool.inputSchema for tool in listed.tools} == {
        tool.name: tool.inputSchema for tool in MISSION_TOOLS
    }


async def test_create_without_project_gets_the_servers_own_guidance():
    """The handler's message tells an agent what to do next; the SDK's does not."""
    async with create_connected_server_and_client_session(create_mcp_server()) as client:
        result = await client.call_tool(
            "create_mission",
            {
                "mission_id": "PROTO-001",
                "title": "Protocol check",
                "objective": "Reach the handler without a project id.",
                "success_criteria": ["The handler answers"],
            },
        )

    assert result.isError is False
    body = json.loads(_only_text(result))
    assert body["error"] == "project_id is required"
    assert "list_projects" in body["message"]


async def test_missing_required_argument_is_answered_by_the_handler():
    async with create_connected_server_and_client_session(create_mcp_server()) as client:
        result = await client.call_tool("get_mission", {})

    assert result.isError is False
    assert json.loads(_only_text(result)) == {"error": "Failed to get mission: 'mission_id'"}


async def test_status_the_service_accepts_is_not_refused_by_the_tool_schema():
    """list_missions' schema lists six statuses; the service also takes validation_failed."""
    pagination = MagicMock(page=1, page_size=20, total=0, pages=0)
    service = MagicMock()
    service.list_missions.return_value = ([], pagination)

    with (
        patch("app.mcp_server.tools.missions._mission_service", service),
        patch("app.mcp_server.tools.missions.get_db", return_value=iter([MagicMock()])),
    ):
        async with create_connected_server_and_client_session(create_mcp_server()) as client:
            result = await client.call_tool("list_missions", {"status": "validation_failed"})

    assert result.isError is False
    assert json.loads(_only_text(result)) == {
        "data": [],
        "pagination": {"page": 1, "page_size": 20, "total": 0, "pages": 0},
    }
    assert service.list_missions.call_args.kwargs["status"] == "validation_failed"


async def test_unknown_tool_name_is_answered_in_a_normal_result():
    async with create_connected_server_and_client_session(create_mcp_server()) as client:
        result = await client.call_tool("no_such_tool", {})

    assert result.isError is False
    assert _only_text(result) == "Unknown tool: no_such_tool"
