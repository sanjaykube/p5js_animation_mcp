"""
Integration tests – mock the LLM so no real API keys needed.
"""

import pytest
from unittest.mock import AsyncMock, patch

from p5mcp.src.utils.session import SessionManager
from p5mcp.src.utils.store import SketchStore


MOCK_HTML = """<!DOCTYPE html>
<html>
<head>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/p5.js/2.0.0/p5.min.js"></script>
</head>
<body>
<script>
function setup() { createCanvas(800, 600); }
function draw() { background(0); ellipse(mouseX, mouseY, 20, 20); }
</script>
</body>
</html>
<!-- META_START -->
{"title": "Mouse Follower", "description": "Ball follows cursor", "tags": ["mouse", "basic"]}
<!-- META_END -->
"""


@pytest.fixture
async def store(tmp_path, monkeypatch):
    import p5mcp.src.utils.store as store_module
    store_module.DATA_DIR = tmp_path / "sketches"
    s = SketchStore()
    await s.initialize()
    return s


@pytest.fixture
async def sessions():
    return SessionManager()


class TestGenerateToolIntegration:
    async def test_generate_sketch_happy_path(self, store, sessions):
        from p5mcp.src.tools.generate import register_generate_tools
        from fastmcp import FastMCP

        mcp = FastMCP(name="test")
        register_generate_tools(mcp, store, sessions)

        await sessions.set_config("user-1", "openai", "fake-key")

        with patch("p5mcp.src.tools.generate.invoke_llm", new=AsyncMock(return_value=MOCK_HTML)):
            # Get the registered tool function directly
            tool_fn = None
            for tool in mcp._tool_manager.list_tools():
                if tool.name == "generate_sketch":
                    tool_fn = tool.fn
                    break

            assert tool_fn is not None
            result = await tool_fn(
                session_id="user-1",
                user_prompt="A ball that follows the mouse",
            )

        assert result["success"] is True
        assert result["sketch"]["title"] == "Mouse Follower"
        assert "<!DOCTYPE" in result["sketch"]["code"]
        assert result["sketch"]["provider"] == "openai"

        # Verify saved to store
        sketch_id = result["sketch"]["id"]
        assert sketch_id != "unsaved"
        saved = await store.get(sketch_id)
        assert saved is not None
        assert saved.title == "Mouse Follower"

    async def test_generate_without_provider_fails(self, store, sessions):
        from p5mcp.src.tools.generate import register_generate_tools
        from fastmcp import FastMCP

        mcp = FastMCP(name="test2")
        register_generate_tools(mcp, store, sessions)

        for tool in mcp._tool_manager.list_tools():
            if tool.name == "generate_sketch":
                result = await tool.fn(
                    session_id="no-session",
                    user_prompt="Test",
                )
                break

        assert result["success"] is False
        assert result["error"]["type"] == "NO_PROVIDER"

    async def test_generate_empty_prompt_fails(self, store, sessions):
        from p5mcp.src.tools.generate import register_generate_tools
        from fastmcp import FastMCP

        mcp = FastMCP(name="test3")
        register_generate_tools(mcp, store, sessions)
        await sessions.set_config("user-2", "groq", "fake-key")

        for tool in mcp._tool_manager.list_tools():
            if tool.name == "generate_sketch":
                result = await tool.fn(session_id="user-2", user_prompt="   ")
                break

        assert result["success"] is False
        assert result["error"]["type"] == "VALIDATION_ERROR"


class TestProcessToolIntegration:
    PROCESS_RESPONSE = """<!DOCTYPE html>
<html><head><script src="p5.min.js"></script></head>
<body><script>
function setup(){createCanvas(800,600);}
function draw(){background(0); fill(255,0,0); ellipse(mouseX,mouseY,30,30);}
</script></body></html>
<!-- META_START -->
{"changes_summary": "Changed circle color to red and increased size."}
<!-- META_END -->
"""

    async def test_process_with_raw_code(self, store, sessions):
        from p5mcp.src.tools.process import register_process_tools
        from fastmcp import FastMCP

        mcp = FastMCP(name="test-proc")
        register_process_tools(mcp, store, sessions)
        await sessions.set_config("proc-user", "gemini", "fake-key")

        original = "<!DOCTYPE html><html><script>function setup(){}function draw(){}</script></html>"

        with patch(
            "p5mcp.src.tools.process.invoke_llm",
            new=AsyncMock(return_value=self.PROCESS_RESPONSE),
        ):
            for tool in mcp._tool_manager.list_tools():
                if tool.name == "process_sketch":
                    result = await tool.fn(
                        session_id="proc-user",
                        user_prompt="Make the circle red",
                        raw_code=original,
                    )
                    break

        assert result["success"] is True
        assert "red" in result["sketch"]["changes_summary"].lower()
        assert result["sketch"]["original_code"] == original
        assert "<!DOCTYPE" in result["sketch"]["updated_code"]


class TestCRUDIntegration:
    async def test_full_crud_lifecycle(self, store, sessions):
        from p5mcp.src.tools.sketch_crud import register_crud_tools
        from fastmcp import FastMCP

        mcp = FastMCP(name="crud-test")
        register_crud_tools(mcp, store)

        tools = {t.name: t.fn for t in mcp._tool_manager.list_tools()}

        # Create via store directly
        from p5mcp.src.utils.store import Sketch
        sketch = await store.create(Sketch(title="CRUD Test", code="<html/>", tags=["test"]))

        # GET
        result = await tools["get_sketch"](session_id="s", sketch_id=sketch.id)
        assert result["success"] is True
        assert result["sketch"]["title"] == "CRUD Test"

        # UPDATE
        result = await tools["update_sketch"](
            session_id="s", sketch_id=sketch.id, title="Updated Title"
        )
        assert result["sketch"]["title"] == "Updated Title"

        # LIST
        result = await tools["list_sketches"](session_id="s")
        assert result["success"] is True
        assert len(result["sketches"]) >= 1

        # SEARCH
        result = await tools["search_sketches"](session_id="s", query="Updated")
        assert result["success"] is True
        assert any(s["id"] == sketch.id for s in result["sketches"])

        # DUPLICATE
        result = await tools["duplicate_sketch"](
            session_id="s", sketch_id=sketch.id, new_title="Clone"
        )
        assert result["success"] is True
        assert result["sketch"]["id"] != sketch.id

        # EXPORT
        result = await tools["export_sketch"](session_id="s", sketch_id=sketch.id)
        assert result["success"] is True
        assert "filename" in result

        # DELETE
        result = await tools["delete_sketch"](session_id="s", sketch_id=sketch.id)
        assert result["success"] is True

        # Confirm gone
        result = await tools["get_sketch"](session_id="s", sketch_id=sketch.id)
        assert result["success"] is False
        assert result["error"]["type"] == "NOT_FOUND"
