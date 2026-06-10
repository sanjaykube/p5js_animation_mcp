"""
Standardised response schemas for all MCP tool responses.
Every tool must return one of these typed dicts so clients get a consistent contract.
"""

from __future__ import annotations

import time
from typing import Any, Optional


# ─────────────────────────────────────────────
# Base builder
# ─────────────────────────────────────────────
def _base(success: bool, session_id: str) -> dict:
    return {
        "success": success,
        "session_id": session_id,
        "timestamp": time.time(),
    }


# ─────────────────────────────────────────────
# Success responses
# ─────────────────────────────────────────────
def ok_generated(
    session_id: str,
    sketch_id: str,
    title: str,
    code: str,
    description: str,
    provider: str,
    model: str,
    user_prompt: str,
    system_prompt: str,
    tags: list[str],
) -> dict:
    return {
        **_base(True, session_id),
        "action": "generated",
        "sketch": {
            "id": sketch_id,
            "title": title,
            "description": description,
            "code": code,
            "tags": tags,
            "provider": provider,
            "model": model,
            "user_prompt": user_prompt,
            "system_prompt": system_prompt,
        },
        "message": f"✅ Sketch '{title}' generated successfully.",
    }


def ok_processed(
    session_id: str,
    sketch_id: str,
    original_code: str,
    updated_code: str,
    changes_summary: str,
    provider: str,
    model: str,
) -> dict:
    return {
        **_base(True, session_id),
        "action": "processed",
        "sketch": {
            "id": sketch_id,
            "original_code": original_code,
            "updated_code": updated_code,
            "changes_summary": changes_summary,
            "provider": provider,
            "model": model,
        },
        "message": f"✅ Sketch '{sketch_id}' processed successfully.",
    }


def ok_sketch(session_id: str, sketch: Any) -> dict:
    """Return a sketch object."""
    data = sketch.to_dict() if hasattr(sketch, "to_dict") else sketch
    return {**_base(True, session_id), "action": "read", "sketch": data}


def ok_list(
    session_id: str,
    sketches: list[Any],
    total: int,
    offset: int,
    limit: int,
) -> dict:
    return {
        **_base(True, session_id),
        "action": "list",
        "sketches": [s.to_dict() if hasattr(s, "to_dict") else s for s in sketches],
        "pagination": {"total": total, "offset": offset, "limit": limit},
    }


def ok_deleted(session_id: str, sketch_id: str) -> dict:
    return {
        **_base(True, session_id),
        "action": "deleted",
        "sketch_id": sketch_id,
        "message": f"🗑️  Sketch '{sketch_id}' deleted.",
    }


def ok_provider_set(session_id: str, provider: str, model: str) -> dict:
    return {
        **_base(True, session_id),
        "action": "provider_configured",
        "provider": provider,
        "model": model,
        "message": f"🔑 Provider '{provider}' configured (model: {model}).",
    }


def ok_message(session_id: str, action: str, message: str, data: Optional[dict] = None) -> dict:
    resp = {**_base(True, session_id), "action": action, "message": message}
    if data:
        resp.update(data)
    return resp


# ─────────────────────────────────────────────
# Error responses
# ─────────────────────────────────────────────
def err(session_id: str, error_type: str, detail: str, hint: Optional[str] = None) -> dict:
    resp = {
        **_base(False, session_id),
        "action": "error",
        "error": {
            "type": error_type,
            "detail": detail,
        },
    }
    if hint:
        resp["error"]["hint"] = hint
    return resp


def err_no_provider(session_id: str) -> dict:
    return err(
        session_id,
        "NO_PROVIDER",
        "No AI provider configured for this session.",
        hint="Call 'configure_provider' with provider name and API key first.",
    )


def err_not_found(session_id: str, sketch_id: str) -> dict:
    return err(
        session_id,
        "NOT_FOUND",
        f"Sketch '{sketch_id}' does not exist.",
    )


def err_validation(session_id: str, field: str, detail: str) -> dict:
    return err(session_id, "VALIDATION_ERROR", f"Invalid '{field}': {detail}")


def err_ai(session_id: str, provider: str, detail: str) -> dict:
    return err(
        session_id,
        "AI_ERROR",
        f"AI provider '{provider}' returned an error: {detail}",
        hint="Check your API key and quota.",
    )
