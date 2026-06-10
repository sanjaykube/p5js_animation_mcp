"""
SketchStore — async, file-backed persistent store for p5.js sketches.
- Restart-safe: har sketch ek JSON file hai
- DATA_DIR runtime pe resolve hota hai (env var change safe)
- Atomic writes via .tmp → rename
- asyncio.Lock se concurrent requests safe hain
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


def _data_dir() -> Path:
    """Runtime pe DATA_DIR resolve karo — restart pe fresh env var pick karega."""
    d = Path(os.getenv("SKETCH_DATA_DIR", "./data/sketches")).resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


# ─────────────────────────────────────────────
# Data model
# ─────────────────────────────────────────────
@dataclass
class Sketch:
    id:            str   = field(default_factory=lambda: str(uuid.uuid4()))
    title:         str   = "Untitled Sketch"
    description:   str   = ""
    code:          str   = ""
    tags:          list  = field(default_factory=list)
    provider:      str   = ""
    model:         str   = ""
    system_prompt: str   = ""
    user_prompt:   str   = ""
    version:       int   = 1
    created_at:    float = field(default_factory=time.time)
    updated_at:    float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)

    def update_fields(self, **kwargs):
        allowed = {"title", "description", "code", "tags"}
        for k, v in kwargs.items():
            if k in allowed:
                setattr(self, k, v)
        self.updated_at = time.time()
        self.version   += 1

    @classmethod
    def from_dict(cls, data: dict) -> "Sketch":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)


# ─────────────────────────────────────────────
# Store
# ─────────────────────────────────────────────
class SketchStore:
    def __init__(self):
        self._lock:  asyncio.Lock            = asyncio.Lock()
        self._cache: dict[str, Sketch]       = {}
        self._initialized: bool              = False

    # ── lifecycle ────────────────────────────────────────────

    async def initialize(self):
        if self._initialized:
            return
        await self._load_all()
        self._initialized = True

    async def close(self):
        pass  # writes happen immediately on each mutation

    # ── CRUD ─────────────────────────────────────────────────

    async def create(self, sketch: Sketch) -> Sketch:
        async with self._lock:
            self._cache[sketch.id] = sketch
            await self._write(sketch)
        return sketch

    async def get(self, sketch_id: str) -> Optional[Sketch]:
        async with self._lock:
            return self._cache.get(sketch_id)

    async def get_or_raise(self, sketch_id: str) -> Sketch:
        s = await self.get(sketch_id)
        if s is None:
            raise KeyError(f"Sketch '{sketch_id}' not found.")
        return s

    async def update(self, sketch_id: str, **kwargs) -> Sketch:
        async with self._lock:
            sketch = self._cache.get(sketch_id)
            if sketch is None:
                raise KeyError(f"Sketch '{sketch_id}' not found.")
            sketch.update_fields(**kwargs)
            await self._write(sketch)
        return sketch

    async def delete(self, sketch_id: str) -> bool:
        async with self._lock:
            if sketch_id not in self._cache:
                return False
            del self._cache[sketch_id]
            path = _data_dir() / f"{sketch_id}.json"
            path.unlink(missing_ok=True)
        return True

    async def list_all(
        self,
        tag:      Optional[str] = None,
        provider: Optional[str] = None,
        limit:    int = 50,
        offset:   int = 0,
    ) -> list[Sketch]:
        async with self._lock:
            items = list(self._cache.values())

        if tag:
            items = [s for s in items if tag in s.tags]
        if provider:
            items = [s for s in items if s.provider == provider]

        items.sort(key=lambda s: s.updated_at, reverse=True)
        return items[offset: offset + limit]

    async def count(self) -> int:
        async with self._lock:
            return len(self._cache)

    async def search(self, query: str, limit: int = 20) -> list[Sketch]:
        q = query.lower()
        async with self._lock:
            results = [
                s for s in self._cache.values()
                if q in s.title.lower()
                or q in s.description.lower()
                or q in s.user_prompt.lower()
                or any(q in t for t in s.tags)
            ]
        results.sort(key=lambda s: s.updated_at, reverse=True)
        return results[:limit]

    async def duplicate(self, sketch_id: str, new_title: Optional[str] = None) -> Sketch:
        original = await self.get_or_raise(sketch_id)
        clone = Sketch(
            title         = new_title or f"{original.title} (copy)",
            description   = original.description,
            code          = original.code,
            tags          = list(original.tags),
            provider      = original.provider,
            model         = original.model,
            system_prompt = original.system_prompt,
            user_prompt   = original.user_prompt,
        )
        return await self.create(clone)

    # ── internals ────────────────────────────────────────────

    async def _write(self, sketch: Sketch):
        """Atomic write: .tmp file likhke rename karo — corruption safe."""
        dd   = _data_dir()
        path = dd / f"{sketch.id}.json"
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _write_atomic, path, sketch.to_dict())

    async def _load_all(self):
        """Startup pe saare JSON files load karo."""
        import logging
        log  = logging.getLogger("p5mcp.store")
        dd   = _data_dir()
        loop = asyncio.get_event_loop()
        loaded = 0

        for path in dd.glob("*.json"):
            try:
                data   = await loop.run_in_executor(
                    None, lambda p=path: json.loads(p.read_text("utf-8"))
                )
                sketch = Sketch.from_dict(data)
                self._cache[sketch.id] = sketch
                loaded += 1
            except Exception as exc:
                log.warning(f"Sketch load failed {path.name}: {exc}")

        log.info(f"Loaded {loaded} sketches from {dd}")


def _write_atomic(path: Path, data: dict):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)
