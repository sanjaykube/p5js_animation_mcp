"""
MCP Tools: Provider configuration + session management
Auto-loads API keys from .env if not passed explicitly.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from fastmcp import FastMCP

from langsmith import traceable
from utils.ai_provider import DEFAULT_MODELS, provider_info
from utils.responses   import err_validation, ok_message
from utils.session     import SUPPORTED_PROVIDERS, SessionManager, _ENV_KEY_MAP

logger = logging.getLogger("p5mcp.provider")


def register_provider_tools(mcp: FastMCP, sessions: SessionManager) -> None:

    @mcp.tool(
        name="configure_provider",
        description=(
            "AI provider aur API key set karo. "
            "api_key optional hai — .env mein set hogi to auto-use hogi. "
            "session_id optional hai — nahi doge to auto-generate hogi. "
            f"Providers: {', '.join(sorted(SUPPORTED_PROVIDERS))}."
        ),
    )
    async def configure_provider(
        provider:   str,
        api_key:    Optional[str] = None,
        session_id: Optional[str] = None,
        model:      Optional[str] = None,
    ) -> dict:
        try:
            cfg = await sessions.create_session(
                provider=provider,
                api_key=api_key,
                model=model,
                session_id=session_id,
            )
        except ValueError as exc:
            return err_validation(session_id or "", "provider/api_key", str(exc))

        resolved_model = cfg.model or DEFAULT_MODELS.get(cfg.provider, "default")
        key_source = "parameter" if (api_key and api_key.strip()) else ".env file"
        logger.info(f"[{cfg.session_id}] Provider: {cfg.provider}/{resolved_model} (key from {key_source})")

        return {
            "success"   : True,
            "action"    : "provider_configured",
            "session_id": cfg.session_id,
            "provider"  : cfg.provider,
            "model"     : resolved_model,
            "key_source": key_source,
            "message"   : (
                f"✅ '{cfg.provider}' configured ({key_source}). "
                f"session_id: {cfg.session_id}"
            ),
            "tip": "Yeh session_id baaki saare tools mein use karo.",
        }

    @mcp.tool(
        name="new_session",
        description="Sirf ek naya unique session_id generate karo.",
    )
    async def new_session() -> dict:
        sid = sessions.generate_session_id()
        return {
            "success"   : True,
            "action"    : "session_created",
            "session_id": sid,
            "message"   : f"Naya session_id: {sid}",
        }

    @mcp.tool(
        name="get_current_provider",
        description="Session ka current provider check karo (key expose nahi hogi).",
    )
    async def get_current_provider(session_id: str) -> dict:
        cfg = await sessions.get_config(session_id)
        if cfg is None:
            return {
                "success"   : True,
                "session_id": session_id,
                "configured": False,
                "message"   : "Koi provider configured nahi. configure_provider call karo.",
            }
        return {
            "success"   : True,
            "session_id": session_id,
            "configured": True,
            "provider"  : cfg.provider,
            "model"     : cfg.model or DEFAULT_MODELS.get(cfg.provider),
            "created_at": cfg.created_at,
            "last_used" : cfg.last_used,
        }

    @mcp.tool(
        name="list_providers",
        description="Saare supported AI providers aur available models dekho.",
    )
    async def list_providers() -> dict:
        # Env mein kaunsi keys hain wo bhi dikhao
        available = {}
        for p, env_var in _ENV_KEY_MAP.items():
            available[p] = bool(os.getenv(env_var, ""))
        return {
            "success"        : True,
            "providers"      : provider_info(),
            "env_keys_loaded": available,
            "message"        : "Supported providers. env_keys_loaded=True means .env mein key hai.",
        }

    @mcp.tool(
        name="update_model",
        description="Session ka AI model change karo.",
    )
    async def update_model(session_id: str, model: str) -> dict:
        cfg = await sessions.get_config(session_id)
        if cfg is None:
            return err_validation(session_id, "session_id", "Session nahi mila.")
        cfg.model = model
        cfg.touch()
        await sessions._persist(cfg)
        return {
            "success"   : True,
            "session_id": session_id,
            "provider"  : cfg.provider,
            "model"     : model,
            "message"   : f"Model → '{model}'",
        }

    @mcp.tool(
        name="clear_provider",
        description="Session ki provider config remove karo.",
    )
    async def clear_provider(session_id: str) -> dict:
        deleted = await sessions.delete_config(session_id)
        return {
            "success"       : True,
            "session_id"    : session_id,
            "was_configured": deleted,
            "message"       : "Removed." if deleted else "Session nahi mila.",
        }

    @mcp.tool(
        name="list_sessions",
        description="Saare active sessions list karo (debug).",
    )
    async def list_sessions() -> dict:
        all_s = await sessions.list_sessions()
        return {
            "success" : True,
            "total"   : len(all_s),
            "sessions": all_s,
        }
