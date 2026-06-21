"""
Standalone stdio entry point for Voyager AI MCP server.

Usage (Claude Desktop / Cursor config):
  {
    "mcpServers": {
      "voyager-ai": {
        "command": "python",
        "args": ["-m", "mcp.server_stdio"],
        "cwd": "/path/to/Multi_Agent_Travel_Planner",
        "env": {
          "VOYAGER_API_BASE_URL": "http://localhost:8000",
          "PYTHONPATH": "."
        }
      }
    }
  }

The server communicates via stdin/stdout JSON-RPC 2.0.
It delegates all tool calls to the running FastAPI backend at VOYAGER_API_BASE_URL.
"""

import asyncio
import logging
import sys
import os

# Allow running from repo root without installing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(
    level=logging.WARNING,
    stream=sys.stderr,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)


async def main() -> None:
    from backend.app.mcp.server import StdioMCPServer  # noqa: PLC0415
    server = StdioMCPServer()
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
