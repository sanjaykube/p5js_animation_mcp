"""
P5.js MCP Server — FastMCP 2.0  |  Production Ready

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  INSPECTOR (local test + auto-reload):
      python mcp_server.py --inspector

  CLAUDE DESKTOP (stdio):
      python mcp_server.py

  CLOUD (Railway/Render):
      python mcp_server.py --http
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import asyncio
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

# ─────────────────────────────────────────────────────────────
# Auth ALWAYS OFF
# ─────────────────────────────────────────────────────────────
os.environ["DANGEROUSLY_OMIT_AUTH"] = "true"

# ─────────────────────────────────────────────────────────────
# Path setup
# ─────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent
SRC  = ROOT / "src"
sys.path.insert(0, str(SRC))

# ─────────────────────────────────────────────────────────────
# .env loader (manual — no dotenv dependency needed)
# ─────────────────────────────────────────────────────────────
_env_file = ROOT / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            _k = _k.strip()
            _v = _v.strip()
            # Strip surrounding quotes if present
            if len(_v) >= 2 and (
                (_v.startswith('"') and _v.endswith('"')) or 
                (_v.startswith("'") and _v.endswith("'"))
            ):
                _v = _v[1:-1].strip()
            if _k and _v:
                # Resolve SKETCH_DATA_DIR relative to ROOT if it's a relative path
                if _k == "SKETCH_DATA_DIR":
                    _p = Path(_v)
                    if not _p.is_absolute():
                        _v = str((ROOT / _p).resolve())
                
                os.environ[_k] = _v

# ─────────────────────────────────────────────────────────────
# Imports
# ─────────────────────────────────────────────────────────────
from fastmcp import FastMCP
from tools.generate    import register_generate_tools
from tools.process     import register_process_tools
from tools.sketch_crud import register_crud_tools
from tools.provider    import register_provider_tools
from utils.store       import SketchStore
from utils.session     import SessionManager

# ─────────────────────────────────────────────────────────────
# Logging — stderr only (stdout = stdio MCP protocol)
# ─────────────────────────────────────────────────────────────
logging.basicConfig(
    stream=sys.stderr,
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("p5mcp")

# ─────────────────────────────────────────────────────────────
# Singletons
# ─────────────────────────────────────────────────────────────
sketch_store    = SketchStore()
session_manager = SessionManager()

# ─────────────────────────────────────────────────────────────
# FastMCP app
# ─────────────────────────────────────────────────────────────
mcp = FastMCP(
    name="p5js-animation-mcp",
    instructions="""
P5.js 2.0 Animation MCP Server

QUICK START:
  1. configure_provider(provider="groq") → session_id milegi (api_key .env se auto)
  2. generate_sketch(session_id="...", user_prompt="fireworks animation")
  3. process_sketch(session_id="...", sketch_id="...", user_prompt="add colors")

TOOLS:
  configure_provider   list_providers     get_current_provider
  update_model         clear_provider     list_sessions        new_session
  generate_sketch      process_sketch
  list_sketches        get_sketch         update_sketch
  delete_sketch        search_sketches    duplicate_sketch
  export_sketch        sketch_stats       health_check
    """.strip(),
)

# ─────────────────────────────────────────────────────────────
# Register tools
# ─────────────────────────────────────────────────────────────
register_generate_tools(mcp, sketch_store, session_manager)
register_process_tools (mcp, sketch_store, session_manager)
register_crud_tools    (mcp, sketch_store)
register_provider_tools(mcp, session_manager)


@mcp.tool(name="health_check", description="Server health aur status check.")
async def health_check() -> dict:
    total    = await sketch_store.count()
    groq_key = os.getenv("GROQ_API_KEY", "")
    oai_key  = os.getenv("OPENAI_API_KEY", "")
    gem_key  = os.getenv("GOOGLE_API_KEY", "")
    tracing  = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    project  = os.getenv("LANGCHAIN_PROJECT", "default")
    return {
        "status"          : "ok",
        "server"          : "p5js-animation-mcp",
        "version"         : "1.0.0",
        "total_sketches"  : total,
        "active_sessions" : session_manager.active_count(),
        "env_keys"        : {
            "groq"  : bool(groq_key),
            "openai": bool(oai_key),
            "gemini": bool(gem_key),
            "langsmith": tracing,
        },
        "langsmith_project": project if tracing else None,
        "data_dir"  : str(Path(os.getenv("SKETCH_DATA_DIR", "./data/sketches")).resolve()),
        "timestamp" : time.time(),
    }


# ─────────────────────────────────────────────────────────────
# Startup
# ─────────────────────────────────────────────────────────────
async def startup():
    logger.info("━" * 54)
    logger.info("  P5.js MCP Server — Starting")
    logger.info("━" * 54)
    await sketch_store.initialize()
    await session_manager.initialize()
    logger.info(f"  Sketches  : {await sketch_store.count()}")
    logger.info(f"  Sessions  : {session_manager.active_count()}")
    groq = os.getenv("GROQ_API_KEY", "")
    if groq:
        logger.info(f"  Groq Key  : ✅ loaded (...{groq[-4:]})")
    else:
        logger.info("  Groq Key  : ❌ not set")

    tracing = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    project = os.getenv("LANGCHAIN_PROJECT", "default")
    if tracing:
        logger.info(f"  LangSmith : ✅ enabled (Project: {project})")
    else:
        logger.info("  LangSmith : ❌ disabled")
    logger.info("━" * 54)


# ─────────────────────────────────────────────────────────────
# HTTP App — lifespan properly wired (fixes TaskGroup error)
# ─────────────────────────────────────────────────────────────
def _make_app():
    from starlette.applications import Starlette
    from starlette.responses    import JSONResponse
    from starlette.routing      import Mount, Route

    async def health_http(request):
        total = await sketch_store.count()
        return JSONResponse({
            "status"         : "ok",
            "server"         : "p5js-animation-mcp",
            "version"        : "1.0.0",
            "total_sketches" : total,
            "active_sessions": session_manager.active_count(),
            "timestamp"      : time.time(),
        })

    async def ui_page(request):
        """Built-in status page — koi external site nahi chahiye."""
        from starlette.responses import HTMLResponse
        groq = bool(os.getenv("GROQ_API_KEY"))
        total = await sketch_store.count()
        html = f"""
<!DOCTYPE html><html lang="en">
<head><meta charset="UTF-8"><title>P5.js MCP Server</title>
<style>
  body{{font-family:monospace;background:#0f0f0f;color:#e0e0e0;padding:2rem;max-width:700px;margin:auto}}
  h1{{color:#7c3aed}}  .ok{{color:#22c55e}} .warn{{color:#f59e0b}} .box{{background:#1a1a1a;border:1px solid #333;border-radius:8px;padding:1.5rem;margin:1rem 0}}
  code{{background:#2a2a2a;padding:2px 6px;border-radius:4px;color:#a78bfa}}
  a{{color:#7c3aed}} table{{width:100%;border-collapse:collapse}} td{{padding:6px 10px;border-bottom:1px solid #222}}
  td:first-child{{color:#888;width:160px}} .badge{{padding:2px 8px;border-radius:20px;font-size:12px}}
  .green{{background:#14532d;color:#86efac}} .red{{background:#450a0a;color:#fca5a5}}
</style></head>
<body>
<h1>🎨 P5.js MCP Server</h1>
<div class="box">
  <table>
    <tr><td>Status</td><td><span class="ok">● Running</span></td></tr>
    <tr><td>Version</td><td>1.0.0</td></tr>
    <tr><td>MCP Endpoint</td><td><code>http://127.0.0.1:8000/mcp</code></td></tr>
    <tr><td>Total Sketches</td><td>{total}</td></tr>
    <tr><td>Active Sessions</td><td>{session_manager.active_count()}</td></tr>
    <tr><td>Groq Key</td><td>{"<span class='badge green'>✅ Loaded</span>" if groq else "<span class='badge red'>❌ Not Set</span>"}</td></tr>
  </table>
</div>
<div class="box">
  <b>🔌 Inspector se connect karo:</b><br><br>
  <b>Option A</b> — Local (recommended):<br>
  <code>npx @modelcontextprotocol/inspector</code> chalao<br><br>
  <b>Option B</b> — Online Inspector:<br>
  <a href="https://modelcontextprotocol.io/docs/tools/inspector" target="_blank">MCP Inspector Docs</a><br><br>
  Transport: <code>Streamable HTTP</code><br>
  URL: <code>http://127.0.0.1:8000/mcp</code>
</div>
<div class="box">
  <b>📋 Quick Test — curl se:</b><br><br>
  <code style="display:block;white-space:pre">curl http://127.0.0.1:8000/health</code>
</div>
</body></html>"""
        return HTMLResponse(html)

    # FastMCP ASGI app
    mcp_asgi = mcp.http_app(path="/mcp")

    # Combined lifespan — CRITICAL for FastMCP TaskGroup init
    @asynccontextmanager
    async def lifespan(app):
        await startup()
        async with mcp_asgi.router.lifespan_context(app):
            yield
        logger.info("Server shutdown complete.")

    return Starlette(
        lifespan=lifespan,
        routes=[
            Route("/",       ui_page),       # browser mein status page
            Route("/health", health_http),   # JSON health check
            Route("/ui",     ui_page),       # alias
            Mount("/",       app=mcp_asgi),  # MCP protocol
        ],
    )


# ─────────────────────────────────────────────────────────────
# Runners
# ─────────────────────────────────────────────────────────────

def run_stdio():
    """Claude Desktop — stdio transport."""
    asyncio.run(startup())
    mcp.run(transport="stdio")


async def _serve(app, host: str, port: int, quiet: bool = False):
    """
    uvicorn.Config + Server.serve() pattern.
    - reload warnings nahi aate (uvicorn.run() string chahta hai reload ke liye)
    - Proper async — event loop already running hai to yeh safe hai
    """
    import uvicorn
    config = uvicorn.Config(
        app=app,
        host=host,
        port=port,
        log_level="warning" if quiet else "info",
        access_log=not quiet,
    )
    server = uvicorn.Server(config)
    await server.serve()


def run_http():
    """Railway / Render / Docker — HTTP transport."""
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    logger.info(f"HTTP mode → http://{host}:{port}/mcp")
    asyncio.run(_serve(_make_app(), host=host, port=port, quiet=False))


def run_inspector():
    """
    Local dev — HTTP server for MCP Inspector.
    Auto-reload: watchfiles install hogi to file change pe restart hoga.
    """
    host = "127.0.0.1"
    port = int(os.getenv("PORT", "8000"))
    groq = os.getenv("GROQ_API_KEY", "")

    print()
    print("┌─────────────────────────────────────────────────────────┐")
    print("│         🎨  P5.js MCP Server — Inspector Ready          │")
    print("├─────────────────────────────────────────────────────────┤")
    print(f"│  Health   : http://{host}:{port}/health                   │")
    print(f"│  MCP URL  : http://{host}:{port}/mcp                      │")
    print("├─────────────────────────────────────────────────────────┤")
    print("│  Inspector pe connect karo:                             │")
    print("│  1. https://inspector.modelcontextprotocol.io           │")
    print("│  2. Transport  →  Streamable HTTP                       │")
    print(f"│  3. URL        →  http://{host}:{port}/mcp               │")
    print("│  4. Connect    →  18 tools dikh jayengi ✅              │")
    print("├─────────────────────────────────────────────────────────┤")
    if groq:
        print(f"│  ✅ GROQ_API_KEY loaded  (key: ...{groq[-4:]})             │")
        print("│     configure_provider(provider='groq') → done!         │")
    else:
        print("│  ⚠️  GROQ_API_KEY not set — .env mein daalo             │")
    print("└─────────────────────────────────────────────────────────┘")
    print()

    asyncio.run(_serve(_make_app(), host=host, port=port, quiet=True))


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    args = sys.argv[1:]
    if "--inspector" in args:
        run_inspector()
    elif "--http" in args:
        run_http()
    else:
        run_stdio()
