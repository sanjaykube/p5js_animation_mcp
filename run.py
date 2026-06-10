"""
Easiest way to run the P5 MCP server on any OS.

Usage:
    python run.py              # stdio mode (for MCP Inspector)
    python run.py --http       # HTTP mode on port 8000
    python run.py --inspect    # Open MCP Inspector in browser
"""

import sys
import os
import asyncio
from pathlib import Path

# Add src/ to path
SRC = Path(__file__).parent / "src"
sys.path.insert(0, str(SRC))

from server import mcp, sketch_store, logger


async def startup():
    await sketch_store.initialize()
    logger.info("✅ Sketch store initialized")


def run_stdio():
    """Run in stdio mode — used by fastmcp inspector."""
    asyncio.run(startup())
    logger.info("🚀 P5.js MCP Server (stdio)…")
    mcp.run(transport="stdio")


def run_http(host="0.0.0.0", port=8000):
    """Run as HTTP server for direct API access."""
    import uvicorn

    asyncio.run(startup())
    logger.info(f"🌐 P5.js MCP Server → http://{host}:{port}")

    # FastMCP exposes a streamable_http app
    app = mcp.streamable_http_app()
    uvicorn.run(app, host=host, port=port, log_level="info")


def run_inspector():
    """Launch fastmcp dev inspector pointing at this server."""
    os.execlp("fastmcp", "fastmcp", "dev", "inspector", str(SRC / "server.py"))


if __name__ == "__main__":
    args = sys.argv[1:]

    if "--http" in args:
        port = int(os.getenv("PORT", "8000"))
        run_http(port=port)
    elif "--inspect" in args:
        run_inspector()
    else:
        run_stdio()
