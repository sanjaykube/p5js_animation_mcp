"""
MCP Tools: process_sketch
Takes an existing p5.js sketch + user instructions and returns an enhanced version.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastmcp import FastMCP

from langsmith import traceable
from utils.ai_provider import DEFAULT_MODELS, invoke_llm
from utils.parser import parse_generated_response, validate_p5_code
from utils.responses import (
    err_ai,
    err_no_provider,
    err_not_found,
    err_validation,
    ok_processed,
)
from utils.session import SessionManager
from utils.store import SketchStore
from prompts.p5_prompts import PROCESS_SYSTEM_PROMPT, build_process_prompt

logger = logging.getLogger("p5mcp.process")


def register_process_tools(
    mcp: FastMCP,
    store: SketchStore,
    sessions: SessionManager,
) -> None:

    @mcp.tool(
        name="process_sketch",
        description=(
            "Modify or enhance an existing p5.js sketch using AI. "
            "Provide either sketch_id (to load from store) or raw_code directly. "
            "Returns the updated code plus a summary of changes."
        ),
    )
    async def process_sketch(
        session_id: str,
        user_prompt: str,
        sketch_id: Optional[str] = None,
        raw_code: Optional[str] = None,
        system_prompt: Optional[str] = None,
        save_as_new_version: bool = True,
    ) -> dict:
        # ── validation ──────────────────────────────────────
        if not session_id:
            return err_validation("", "session_id", "must not be empty")
        if not user_prompt or not user_prompt.strip():
            return err_validation(session_id, "user_prompt", "must not be empty")
        if not sketch_id and not raw_code:
            return err_validation(session_id, "sketch_id/raw_code", "provide at least one")

        # ── resolve sketch code ──────────────────────────────
        original_code: str
        resolved_id = sketch_id or "inline"

        if sketch_id:
            sketch = await store.get(sketch_id)
            if sketch is None:
                return err_not_found(session_id, sketch_id)
            original_code = sketch.code
        else:
            original_code = raw_code  # type: ignore[assignment]

        # ── get provider config ──────────────────────────────
        try:
            cfg = await sessions.get_config_or_raise(session_id)
        except ValueError:
            return err_no_provider(session_id)

        # ── build prompts ────────────────────────────────────
        sys_prompt = system_prompt or PROCESS_SYSTEM_PROMPT
        usr_prompt = build_process_prompt(original_code, user_prompt)

        # ── call LLM ─────────────────────────────────────────
        try:
            logger.info(f"[{session_id}] Processing sketch '{resolved_id}' via {cfg.provider}…")
            
            # LangSmith tracing
            tags = [f"session:{session_id}", f"sketch:{resolved_id}", "action:process", f"provider:{cfg.provider}"]
            metadata = {
                "session_id": session_id,
                "sketch_id": resolved_id,
                "provider": cfg.provider,
                "model": cfg.model or DEFAULT_MODELS.get(cfg.provider, "unknown"),
                "action": "process_sketch"
            }

            raw = await invoke_llm(cfg, sys_prompt, usr_prompt, tags=tags, metadata=metadata)
        except Exception as exc:
            logger.exception(f"[{session_id}] AI error during process")
            return err_ai(session_id, cfg.provider, str(exc))

        # ── parse ─────────────────────────────────────────────
        updated_code, meta = parse_generated_response(raw)
        changes_summary = meta.get("changes_summary", "Changes applied per user instructions.")
        warnings = validate_p5_code(updated_code)
        if warnings:
            logger.warning(f"[{session_id}] Process warnings: {warnings}")

        # ── optionally update store ───────────────────────────
        if sketch_id and save_as_new_version:
            try:
                await store.update(sketch_id, code=updated_code)
                logger.info(f"[{session_id}] Updated sketch {sketch_id} in store")
            except KeyError:
                pass  # race condition – not critical

        return ok_processed(
            session_id=session_id,
            sketch_id=resolved_id,
            original_code=original_code,
            updated_code=updated_code,
            changes_summary=changes_summary,
            provider=cfg.provider,
            model=cfg.model or "",
        )
