"""
MCP Tools: generate_sketch
Generates a brand-new p5.js animation from a text prompt.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastmcp import FastMCP

from langsmith import traceable
from utils.ai_provider import DEFAULT_MODELS, invoke_llm
from utils.parser import extract_title_from_html, parse_generated_response, validate_p5_code
from utils.responses import err_ai, err_no_provider, err_validation, ok_generated
from utils.session import SessionManager
from utils.store import Sketch, SketchStore
from prompts.p5_prompts import GENERATE_SYSTEM_PROMPT, build_generate_prompt

logger = logging.getLogger("p5mcp.generate")


def register_generate_tools(
    mcp: FastMCP,
    store: SketchStore,
    sessions: SessionManager,
) -> None:

    @mcp.tool(
        name="generate_sketch",
        description=(
            "Generate a new p5.js 2.0 animation from a text description. "
            "Requires a valid session_id with a configured AI provider. "
            "Optionally pass a custom system_prompt to override the default generation style."
        ),
    )
    async def generate_sketch(
        session_id: str,
        user_prompt: str,
        system_prompt: Optional[str] = None,
        extra_context: Optional[str] = None,
        title: Optional[str] = None,
        tags: Optional[list[str]] = None,
        save: bool = True,
    ) -> dict:
        # ── validation ──────────────────────────────────────
        if not session_id:
            return err_validation("", "session_id", "must not be empty")
        if not user_prompt or not user_prompt.strip():
            return err_validation(session_id, "user_prompt", "must not be empty")

        # ── get provider config ──────────────────────────────
        try:
            cfg = await sessions.get_config_or_raise(session_id)
        except ValueError as exc:
            return err_no_provider(session_id)

        # ── build prompts ────────────────────────────────────
        sys_prompt = system_prompt or GENERATE_SYSTEM_PROMPT
        usr_prompt = build_generate_prompt(user_prompt, extra_context or "")

        # ── call LLM (async, isolated per session) ───────────
        try:
            logger.info(f"[{session_id}] Generating sketch via {cfg.provider}…")
            
            # LangSmith tracing
            local_tags = list(tags) if tags else []
            local_tags.extend([f"session:{session_id}", "action:generate", f"provider:{cfg.provider}"])
            metadata = {
                "session_id": session_id,
                "provider": cfg.provider,
                "model": cfg.model or DEFAULT_MODELS.get(cfg.provider, "unknown"),
                "action": "generate_sketch"
            }
            
            raw = await invoke_llm(cfg, sys_prompt, usr_prompt, tags=local_tags, metadata=metadata)
        except Exception as exc:
            logger.exception(f"[{session_id}] AI error")
            return err_ai(session_id, cfg.provider, str(exc))

        # ── parse response ───────────────────────────────────
        code, meta = parse_generated_response(raw)
        warnings = validate_p5_code(code)
        if warnings:
            logger.warning(f"[{session_id}] Code warnings: {warnings}")

        derived_title = (
            title
            or meta.get("title")
            or extract_title_from_html(code)
            or "Generated Sketch"
        )
        derived_tags = local_tags or meta.get("tags", [])
        description = meta.get("description", "")

        # ── optionally save ──────────────────────────────────
        sketch_id = "unsaved"
        if save:
            from utils.store import Sketch

            model_name = cfg.model or ""
            sketch = Sketch(
                title=derived_title,
                description=description,
                code=code,
                tags=derived_tags,
                provider=cfg.provider,
                model=model_name,
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
            )
            sketch = await store.create(sketch)
            sketch_id = sketch.id
            logger.info(f"[{session_id}] Saved sketch {sketch_id}")

        return ok_generated(
            session_id=session_id,
            sketch_id=sketch_id,
            title=derived_title,
            code=code,
            description=description,
            provider=cfg.provider,
            model=cfg.model or "",
            user_prompt=user_prompt,
            system_prompt=sys_prompt,
            tags=derived_tags,
        )
