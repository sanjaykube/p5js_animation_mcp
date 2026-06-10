"""
MCP Tools: full CRUD + search/duplicate for sketch management.
"""

from __future__ import annotations

import logging
from typing import Optional

from langsmith import traceable
from fastmcp import FastMCP

from utils.responses import (
    err_not_found,
    err_validation,
    ok_deleted,
    ok_list,
    ok_message,
    ok_sketch,
)
from utils.store import SketchStore

logger = logging.getLogger("p5mcp.crud")


def register_crud_tools(mcp: FastMCP, store: SketchStore) -> None:

    # ── GET ──────────────────────────────────────────────────
    @mcp.tool(name="get_sketch", description="Retrieve a single saved sketch by ID.")
    async def get_sketch(session_id: str, sketch_id: str) -> dict:
        @traceable(run_type="tool", name="get_sketch")
        async def _run():
            sketch = await store.get(sketch_id)
            if sketch is None:
                return err_not_found(session_id, sketch_id)
            return ok_sketch(session_id, sketch)
        return await _run()

    # ── LIST ─────────────────────────────────────────────────
    @mcp.tool(
        name="list_sketches",
        description="List all saved sketches with optional filtering by tag or provider.",
    )
    async def list_sketches(
        session_id: str,
        tag: Optional[str] = None,
        provider: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        @traceable(run_type="tool", name="list_sketches")
        async def _run():
            if limit < 1 or limit > 100:
                return err_validation(session_id, "limit", "must be between 1 and 100")
            sketches = await store.list_all(tag=tag, provider=provider, limit=limit, offset=offset)
            total = await store.count()
            return ok_list(session_id, sketches, total=total, offset=offset, limit=limit)
        return await _run()

    # ── UPDATE ───────────────────────────────────────────────
    @mcp.tool(
        name="update_sketch",
        description="Update metadata (title, description, tags) of a saved sketch.",
    )
    async def update_sketch(
        session_id: str,
        sketch_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[list[str]] = None,
        code: Optional[str] = None,
    ) -> dict:
        @traceable(run_type="tool", name="update_sketch")
        async def _run():
            kwargs = {}
            if title is not None:
                kwargs["title"] = title
            if description is not None:
                kwargs["description"] = description
            if tags is not None:
                kwargs["tags"] = tags
            if code is not None:
                kwargs["code"] = code

            if not kwargs:
                return err_validation(session_id, "fields", "at least one field must be provided")

            try:
                sketch = await store.update(sketch_id, **kwargs)
            except KeyError:
                return err_not_found(session_id, sketch_id)

            return ok_sketch(session_id, sketch)
        return await _run()

    # ── DELETE ───────────────────────────────────────────────
    @mcp.tool(name="delete_sketch", description="Permanently delete a saved sketch.")
    async def delete_sketch(session_id: str, sketch_id: str) -> dict:
        @traceable(run_type="tool", name="delete_sketch")
        async def _run():
            deleted = await store.delete(sketch_id)
            if not deleted:
                return err_not_found(session_id, sketch_id)
            return ok_deleted(session_id, sketch_id)
        return await _run()

    # ── SEARCH ───────────────────────────────────────────────
    @mcp.tool(
        name="search_sketches",
        description="Full-text search sketches by title, description, tags, or user prompt.",
    )
    async def search_sketches(
        session_id: str,
        query: str,
        limit: int = 20,
    ) -> dict:
        @traceable(run_type="tool", name="search_sketches")
        async def _run():
            if not query or not query.strip():
                return err_validation(session_id, "query", "must not be empty")
            results = await store.search(query, limit=limit)
            return ok_list(session_id, results, total=len(results), offset=0, limit=limit)
        return await _run()

    # ── DUPLICATE ────────────────────────────────────────────
    @mcp.tool(
        name="duplicate_sketch",
        description="Create a copy of a saved sketch (optionally with a new title).",
    )
    async def duplicate_sketch(
        session_id: str,
        sketch_id: str,
        new_title: Optional[str] = None,
    ) -> dict:
        @traceable(run_type="tool", name="duplicate_sketch")
        async def _run():
            try:
                clone = await store.duplicate(sketch_id, new_title=new_title)
            except KeyError:
                return err_not_found(session_id, sketch_id)
            return ok_sketch(session_id, clone)
        return await _run()

    # ── EXPORT ───────────────────────────────────────────────
    @mcp.tool(
        name="export_sketch",
        description="Export a sketch's raw HTML code for download / embedding.",
    )
    async def export_sketch(session_id: str, sketch_id: str) -> dict:
        @traceable(run_type="tool", name="export_sketch")
        async def _run():
            sketch = await store.get(sketch_id)
            if sketch is None:
                return err_not_found(session_id, sketch_id)
            return ok_message(
                session_id,
                "exported",
                f"Sketch '{sketch.title}' ready for export.",
                data={
                    "sketch_id": sketch_id,
                    "title": sketch.title,
                    "code": sketch.code,
                    "filename": f"{sketch.title.replace(' ', '_').lower()}.html",
                },
            )
        return await _run()

    # ── STATS ─────────────────────────────────────────────────
    @mcp.tool(name="sketch_stats", description="Return aggregate stats about the sketch library.")
    async def sketch_stats(session_id: str) -> dict:
        @traceable(run_type="tool", name="sketch_stats")
        async def _run():
            all_sketches = await store.list_all(limit=9999)
            provider_counts: dict[str, int] = {}
            tag_counts: dict[str, int] = {}
            for s in all_sketches:
                provider_counts[s.provider] = provider_counts.get(s.provider, 0) + 1
                for t in s.tags:
                    tag_counts[t] = tag_counts.get(t, 0) + 1

            top_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]

            return ok_message(
                session_id,
                "stats",
                "Library statistics retrieved.",
                data={
                    "total_sketches": len(all_sketches),
                    "by_provider": provider_counts,
                    "top_tags": [{"tag": t, "count": c} for t, c in top_tags],
                },
            )
        return await _run()
