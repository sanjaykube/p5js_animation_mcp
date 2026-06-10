"""
Tests for P5 MCP Server.
Run: pytest tests/ -v
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from p5mcp.src.utils.session import SessionManager, SessionConfig, SUPPORTED_PROVIDERS
from p5mcp.src.utils.store import Sketch, SketchStore
from p5mcp.src.utils.parser import parse_generated_response, validate_p5_code
from p5mcp.src.utils.responses import ok_generated, err_no_provider, err_not_found


# ─────────────────────────────────────────────
# Session Manager Tests
# ─────────────────────────────────────────────
class TestSessionManager:
    @pytest.fixture
    def manager(self):
        return SessionManager(ttl_seconds=60)

    async def test_set_and_get_config(self, manager):
        cfg = await manager.set_config("user-1", "openai", "sk-test")
        assert cfg.provider == "openai"
        assert cfg.api_key == "sk-test"
        assert cfg.is_valid()

        retrieved = await manager.get_config("user-1")
        assert retrieved is not None
        assert retrieved.provider == "openai"

    async def test_unsupported_provider_raises(self, manager):
        with pytest.raises(ValueError, match="Unsupported provider"):
            await manager.set_config("user-2", "unknown_ai", "key")

    async def test_all_providers_accepted(self, manager):
        for i, provider in enumerate(SUPPORTED_PROVIDERS):
            cfg = await manager.set_config(f"user-{i}", provider, "key-123")
            assert cfg.provider == provider

    async def test_get_nonexistent_session(self, manager):
        result = await manager.get_config("nonexistent")
        assert result is None

    async def test_get_config_or_raise(self, manager):
        with pytest.raises(ValueError, match="No valid provider"):
            await manager.get_config_or_raise("missing")

    async def test_delete_config(self, manager):
        await manager.set_config("del-user", "groq", "key")
        deleted = await manager.delete_config("del-user")
        assert deleted is True
        assert await manager.get_config("del-user") is None

    async def test_active_count(self, manager):
        assert manager.active_count() == 0
        await manager.set_config("u1", "openai", "k1")
        await manager.set_config("u2", "groq", "k2")
        assert manager.active_count() == 2

    async def test_sessions_are_isolated(self, manager):
        await manager.set_config("alice", "openai", "key-alice")
        await manager.set_config("bob", "groq", "key-bob")

        alice_cfg = await manager.get_config("alice")
        bob_cfg = await manager.get_config("bob")

        assert alice_cfg.provider == "openai"
        assert bob_cfg.provider == "groq"
        assert alice_cfg.api_key != bob_cfg.api_key


# ─────────────────────────────────────────────
# Store Tests
# ─────────────────────────────────────────────
class TestSketchStore:
    @pytest.fixture
    async def store(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SKETCH_DATA_DIR", str(tmp_path / "sketches"))
        import p5mcp.src.utils.store as store_module
        store_module.DATA_DIR = tmp_path / "sketches"
        s = SketchStore()
        await s.initialize()
        return s

    async def test_create_and_get(self, store):
        sketch = Sketch(title="Test", code="<html></html>")
        created = await store.create(sketch)
        assert created.id is not None

        fetched = await store.get(created.id)
        assert fetched is not None
        assert fetched.title == "Test"

    async def test_get_nonexistent_returns_none(self, store):
        result = await store.get("nonexistent-id")
        assert result is None

    async def test_update(self, store):
        sketch = Sketch(title="Old Title")
        created = await store.create(sketch)
        updated = await store.update(created.id, title="New Title")
        assert updated.title == "New Title"
        assert updated.version == 2

    async def test_delete(self, store):
        sketch = Sketch(title="ToDelete")
        created = await store.create(sketch)
        deleted = await store.delete(created.id)
        assert deleted is True
        assert await store.get(created.id) is None

    async def test_delete_nonexistent(self, store):
        assert await store.delete("fake-id") is False

    async def test_list_all(self, store):
        await store.create(Sketch(title="A", tags=["cool"]))
        await store.create(Sketch(title="B", tags=["cool", "art"]))
        await store.create(Sketch(title="C", tags=["dark"]))

        all_sketches = await store.list_all()
        assert len(all_sketches) == 3

        filtered = await store.list_all(tag="cool")
        assert len(filtered) == 2

    async def test_search(self, store):
        await store.create(Sketch(title="Fireworks", description="boom animation"))
        await store.create(Sketch(title="Snow", description="winter particles"))

        results = await store.search("fireworks")
        assert len(results) == 1
        assert results[0].title == "Fireworks"

    async def test_duplicate(self, store):
        original = await store.create(Sketch(title="Original", code="<html>x</html>"))
        clone = await store.duplicate(original.id, new_title="Copy")
        assert clone.id != original.id
        assert clone.title == "Copy"
        assert clone.code == original.code


# ─────────────────────────────────────────────
# Parser Tests
# ─────────────────────────────────────────────
class TestParser:
    def test_parse_with_meta(self):
        raw = """<!DOCTYPE html><html><body></body></html>
<!-- META_START -->
{"title": "Cool Sketch", "tags": ["art"], "description": "A test"}
<!-- META_END -->"""
        code, meta = parse_generated_response(raw)
        assert code.startswith("<!DOCTYPE")
        assert meta["title"] == "Cool Sketch"
        assert "art" in meta["tags"]

    def test_parse_without_meta(self):
        raw = "<!DOCTYPE html><html></html>"
        code, meta = parse_generated_response(raw)
        assert "<!DOCTYPE" in code
        assert meta == {}

    def test_strips_markdown_fences(self):
        raw = "```html\n<!DOCTYPE html><html></html>\n```"
        code, _ = parse_generated_response(raw)
        assert "```" not in code

    def test_validate_valid_code(self):
        code = """<!DOCTYPE html>
<html><head>
<script src="p5.min.js"></script>
</head><body>
<script>function setup(){}function draw(){}</script>
</body></html>"""
        warnings = validate_p5_code(code)
        assert len(warnings) == 0

    def test_validate_missing_setup(self):
        code = "<html><script src='p5.min.js'></script><script>function draw(){}</script></html>"
        warnings = validate_p5_code(code)
        assert any("setup" in w for w in warnings)


# ─────────────────────────────────────────────
# Response Schema Tests
# ─────────────────────────────────────────────
class TestResponses:
    def test_ok_generated_structure(self):
        resp = ok_generated(
            session_id="s1",
            sketch_id="sk1",
            title="Test",
            code="<html/>",
            description="desc",
            provider="openai",
            model="gpt-4o",
            user_prompt="make art",
            system_prompt="sys",
            tags=["art"],
        )
        assert resp["success"] is True
        assert resp["session_id"] == "s1"
        assert resp["sketch"]["id"] == "sk1"
        assert "timestamp" in resp

    def test_err_no_provider_structure(self):
        resp = err_no_provider("s2")
        assert resp["success"] is False
        assert resp["error"]["type"] == "NO_PROVIDER"
        assert "hint" in resp["error"]

    def test_err_not_found_structure(self):
        resp = err_not_found("s3", "sk999")
        assert resp["success"] is False
        assert "sk999" in resp["error"]["detail"]
