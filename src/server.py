"""
P5.js MCP Server - FastMCP-based server for generating and processing p5.js animations
using multiple AI providers (Groq, OpenAI, Gemini, Kimi) via LangChain.
"""

import logging
import os
import sys
from pathlib import Path

# ── Fix imports: add src/ to path so absolute imports work everywhere ──────────
_SRC_DIR = Path(__file__).parent
_ROOT_DIR = _SRC_DIR.parent
for _p in [str(_SRC_DIR), str(_ROOT_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastmcp import FastMCP

from tools.generate import register_generate_tools
from tools.process import register_process_tools
from tools.sketch_crud import register_crud_tools
from tools.provider import register_provider_tools
from utils.store import SketchStore
from utils.session import SessionManager

# ─────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("p5mcp")

# ─────────────────────────────────────────────
# Global singletons
# ─────────────────────────────────────────────
sketch_store = SketchStore()
session_manager = SessionManager()


# ─────────────────────────────────────────────
# FastMCP instance
# ─────────────────────────────────────────────
mcp = FastMCP(
    name="p5js-animation-mcp",
    instructions="""
You are a p5.js animation expert. This MCP server helps you:
1. Generate new p5.js animations from text prompts using AI
2. Process and enhance existing p5.js sketches
3. Manage a library of sketches (CRUD)
4. Switch between AI providers (Groq / OpenAI / Gemini / Kimi)

Always return structured responses. Each user request is isolated — responses are never shared between users.
    """.strip(),
)

# ─────────────────────────────────────────────
# Register tool groups
# ─────────────────────────────────────────────
register_generate_tools(mcp, sketch_store, session_manager)
register_process_tools(mcp, sketch_store, session_manager)
register_crud_tools(mcp, sketch_store)
register_provider_tools(mcp, session_manager)


# ─────────────────────────────────────────────
# Health check tool
# ─────────────────────────────────────────────
@mcp.tool(name="health_check", description="Check server health and stats.")
async def health_check() -> dict:
    total = await sketch_store.count()
    return {
        "status": "ok",
        "server": "p5js-animation-mcp",
        "version": "1.0.0",
        "total_sketches": total,
        "active_sessions": session_manager.active_count(),
    }


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import asyncio
    asyncio.run(sketch_store.initialize())
    logger.info("🚀 P5.js MCP Server running (stdio transport)…")
    mcp.run(transport="stdio")
