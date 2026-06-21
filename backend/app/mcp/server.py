"""
VoyagerMCPServer — dual transport MCP server.

stdio transport: used by Claude Desktop / Cursor / Claude Code (via mcp/server_stdio.py).
HTTP/SSE transport: mounted at /mcp/v1 on the FastAPI app.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .tools import TOOL_DEFINITIONS, HANDLERS

logger = logging.getLogger(__name__)

mcp_router = APIRouter(prefix="/mcp/v1", tags=["mcp"])


# ── Shared request/response schemas ──────────────────────────────────────────

class ToolCallRequest(BaseModel):
    tool: str
    arguments: dict = {}


class MCPRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    method: str
    params: dict = {}


def _capabilities_response(req_id) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {"listChanged": False},
            },
            "serverInfo": {
                "name": "voyager-ai",
                "version": "1.0.0",
            },
        },
    }


def _tools_list_response(req_id) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {"tools": TOOL_DEFINITIONS},
    }


async def _dispatch_tool(method_name: str, params: dict, req_id) -> dict:
    """Route a tools/call JSON-RPC request to the appropriate handler."""
    tool_name = params.get("name", "")
    arguments = params.get("arguments", {})

    handler = HANDLERS.get(tool_name)
    if not handler:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
        }

    try:
        result_text = await handler(arguments)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": result_text}],
                "isError": False,
            },
        }
    except Exception as exc:
        logger.exception("Tool %s raised exception", tool_name)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                "isError": True,
            },
        }


async def _handle_jsonrpc(msg: dict) -> dict:
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params", {})

    if method == "initialize":
        return _capabilities_response(req_id)
    if method == "tools/list":
        return _tools_list_response(req_id)
    if method == "tools/call":
        return await _dispatch_tool(method, params, req_id)
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


# ── HTTP/SSE transport endpoints ──────────────────────────────────────────────

@mcp_router.get("")
async def mcp_capabilities():
    """Return MCP server capabilities (no req_id for HTTP GET)."""
    return _capabilities_response(None)["result"]


@mcp_router.get("/tools")
async def mcp_list_tools():
    return {"tools": TOOL_DEFINITIONS}


@mcp_router.post("/tools/call")
async def mcp_call_tool(req: ToolCallRequest):
    handler = HANDLERS.get(req.tool)
    if not handler:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Unknown tool: {req.tool}")
    result_text = await handler(req.arguments)
    return {"content": [{"type": "text", "text": result_text}]}


@mcp_router.post("/message")
async def mcp_jsonrpc(req: MCPRequest):
    """JSON-RPC 2.0 endpoint for HTTP transport clients."""
    response = await _handle_jsonrpc(req.model_dump())
    return response


@mcp_router.get("/sse")
async def mcp_sse():
    """
    Long-lived SSE connection for MCP HTTP+SSE transport.
    Sends an initial capabilities event then keeps the connection open.
    """
    async def generator() -> AsyncGenerator[str, None]:
        session_id = str(uuid.uuid4())
        caps = _capabilities_response(None)["result"]
        yield f"data: {json.dumps({'type': 'capabilities', 'session_id': session_id, **caps})}\n\n"

        # Heartbeat every 15s to keep the connection alive through proxies
        try:
            while True:
                await asyncio.sleep(15)
                yield "data: {\"type\":\"ping\"}\n\n"
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── stdio transport ───────────────────────────────────────────────────────────

class StdioMCPServer:
    """
    Reads JSON-RPC messages from stdin, writes responses to stdout.
    Used by Claude Desktop / Cursor / Claude Code.
    """

    async def run(self) -> None:
        loop = asyncio.get_event_loop()
        reader = asyncio.StreamReader()
        protocol = asyncio.StreamReaderProtocol(reader)
        await loop.connect_read_pipe(lambda: protocol, sys.stdin.buffer)

        while True:
            try:
                line = await reader.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                msg = json.loads(line)
                response = await _handle_jsonrpc(msg)
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
            except json.JSONDecodeError:
                pass
            except EOFError:
                break
            except Exception:
                logger.exception("stdio MCP server error")
