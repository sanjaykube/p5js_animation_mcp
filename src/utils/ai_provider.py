"""
AI Provider factory using LangChain.
Supports: Groq, OpenAI (ChatGPT), Google Gemini, Moonshot Kimi.
Each call is stateless – no shared mutable state across users.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser

from .session import SessionConfig


# ─────────────────────────────────────────────
# Default models per provider
# ─────────────────────────────────────────────
DEFAULT_MODELS: dict[str, str] = {
    "groq":    "llama-3.3-70b-versatile",
    "openai":  "gpt-4o",
    "gemini":  "gemini-2.0-flash",
    "kimi":    "moonshot-v1-8k",
}


# ─────────────────────────────────────────────
# Factory
# ─────────────────────────────────────────────
def build_llm(cfg: SessionConfig) -> BaseChatModel:
    """Return a LangChain chat model instance for the given session config."""
    model = cfg.model or DEFAULT_MODELS[cfg.provider]

    if cfg.provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(api_key=cfg.api_key, model_name=model, temperature=0.7)

    if cfg.provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(api_key=cfg.api_key, model=model, temperature=0.7)

    if cfg.provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            google_api_key=cfg.api_key, model=model, temperature=0.7
        )

    if cfg.provider == "kimi":
        # Kimi (Moonshot) is OpenAI-compatible
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            api_key=cfg.api_key,
            model=model,
            base_url="https://api.moonshot.cn/v1",
            temperature=0.7,
        )

    raise ValueError(f"Unknown provider: {cfg.provider}")


# ─────────────────────────────────────────────
# Async invoke helper
# ─────────────────────────────────────────────
async def invoke_llm(
    cfg: SessionConfig,
    system_prompt: str,
    user_prompt: str,
    tags: Optional[list[str]] = None,
    metadata: Optional[dict] = None,
) -> str:
    """
    Invoke the LLM asynchronously.  Returns the raw text response.
    Completely isolated per call – no shared state.
    """
    llm = build_llm(cfg)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    # LangSmith tracing config
    config = {
        "tags": tags or [],
        "metadata": metadata or {},
    }

    chain = llm | StrOutputParser()
    result: str = await chain.ainvoke(messages, config=config)
    return result.strip()


# ─────────────────────────────────────────────
# Provider info
# ─────────────────────────────────────────────
def provider_info() -> list[dict]:
    return [
        {
            "provider": "groq",
            "default_model": DEFAULT_MODELS["groq"],
            "available_models": [
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
                "mixtral-8x7b-32768",
                "gemma2-9b-it",
            ],
            "docs": "https://console.groq.com/docs",
        },
        {
            "provider": "openai",
            "default_model": DEFAULT_MODELS["openai"],
            "available_models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
            "docs": "https://platform.openai.com/docs",
        },
        {
            "provider": "gemini",
            "default_model": DEFAULT_MODELS["gemini"],
            "available_models": [
                "gemini-2.0-flash",
                "gemini-1.5-pro",
                "gemini-1.5-flash",
            ],
            "docs": "https://ai.google.dev/docs",
        },
        {
            "provider": "kimi",
            "default_model": DEFAULT_MODELS["kimi"],
            "available_models": [
                "moonshot-v1-8k",
                "moonshot-v1-32k",
                "moonshot-v1-128k",
            ],
            "docs": "https://platform.moonshot.cn/docs",
        },
    ]
