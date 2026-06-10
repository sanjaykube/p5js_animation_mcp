"""
SessionManager — per-user AI provider config.
- Auto session_id generate karta hai
- File-backed persistence — restart pe sessions survive karte hain
- Fully async + thread-safe
- Auth nahi — session_id hi identity hai
- .env se default keys auto-load karta hai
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

SUPPORTED_PROVIDERS = {"groq", "openai", "gemini", "kimi"}

# .env keys to provider mapping
_ENV_KEY_MAP = {
    "groq"  : "GROQ_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GOOGLE_API_KEY",
    "kimi"  : "MOONSHOT_API_KEY",
}


def _session_dir() -> Path:
    base = Path(os.getenv("SKETCH_DATA_DIR", "./data/sketches")).parent
    d = base / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _env_key_for(provider: str) -> str:
    """Env se provider ka API key lo (fallback)."""
    env_var = _ENV_KEY_MAP.get(provider, "")
    return os.getenv(env_var, "")


@dataclass
class SessionConfig:
    session_id: str   = field(default_factory=lambda: str(uuid.uuid4()))
    provider:   str   = ""
    api_key:    str   = ""
    model:      Optional[str] = None
    created_at: float = field(default_factory=time.time)
    last_used:  float = field(default_factory=time.time)

    def touch(self):
        self.last_used = time.time()

    def is_valid(self) -> bool:
        return bool(self.api_key) and self.provider in SUPPORTED_PROVIDERS

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SessionConfig":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class SessionManager:
    """Async-safe, file-persisted session store. No auth — session_id = identity."""

    def __init__(self, ttl_seconds: int = int(os.getenv("SESSION_TTL", "86400"))):
        self._sessions: dict[str, SessionConfig] = {}
        self._lock        = asyncio.Lock()
        self._ttl         = ttl_seconds
        self._initialized = False

    # ── lifecycle ────────────────────────────────────────────

    async def initialize(self):
        if self._initialized:
            return
        await self._load_all()
        self._initialized = True

    # ── session ID generator ─────────────────────────────────

    def generate_session_id(self) -> str:
        """Format: p5s_<hex_timestamp>_<8_random_chars>"""
        ts  = format(int(time.time()), 'x')
        rnd = uuid.uuid4().hex[:8]
        return f"p5s_{ts}_{rnd}"

    # ── create / update session ──────────────────────────────

    async def create_session(
        self,
        provider:   str,
        api_key:    Optional[str] = None,
        model:      Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> SessionConfig:
        """
        Naya session banao.
        - api_key nahi doge → .env se auto-load karega
        - session_id nahi doge → auto-generate hogi
        """
        provider = provider.lower().strip()
        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unsupported provider '{provider}'. "
                f"Choose from: {', '.join(sorted(SUPPORTED_PROVIDERS))}"
            )

        # api_key: parameter > env fallback
        resolved_key = (api_key or "").strip() or _env_key_for(provider)
        if not resolved_key:
            raise ValueError(
                f"api_key missing. Ya parameter mein do, ya .env mein "
                f"{_ENV_KEY_MAP.get(provider, 'API_KEY')} set karo."
            )

        sid = session_id or self.generate_session_id()

        async with self._lock:
            cfg = SessionConfig(
                session_id=sid,
                provider=provider,
                api_key=resolved_key,
                model=model,
            )
            self._sessions[sid] = cfg
            await self._persist(cfg)
            return cfg

    # backward compat
    async def set_config(
        self,
        session_id: str,
        provider:   str,
        api_key:    str,
        model:      Optional[str] = None,
    ) -> SessionConfig:
        return await self.create_session(
            provider=provider, api_key=api_key, model=model, session_id=session_id
        )

    # ── get ──────────────────────────────────────────────────

    async def get_config(self, session_id: str) -> Optional[SessionConfig]:
        async with self._lock:
            cfg = self._sessions.get(session_id)
            if cfg:
                cfg.touch()
            return cfg

    async def get_config_or_raise(self, session_id: str) -> SessionConfig:
        cfg = await self.get_config(session_id)
        if cfg is None:
            raise ValueError(
                f"Session '{session_id}' nahi mila. "
                "Pehle 'configure_provider' call karo."
            )
        if not cfg.is_valid():
            raise ValueError(
                f"Session '{session_id}' invalid hai. "
                "Dobara 'configure_provider' call karo."
            )
        return cfg

    # ── delete ───────────────────────────────────────────────

    async def delete_config(self, session_id: str) -> bool:
        async with self._lock:
            if session_id not in self._sessions:
                return False
            del self._sessions[session_id]
            path = _session_dir() / f"{session_id}.json"
            if path.exists():
                path.unlink()
            return True

    # ── purge expired ────────────────────────────────────────

    async def purge_expired(self) -> int:
        now = time.time()
        async with self._lock:
            expired = [
                sid for sid, cfg in self._sessions.items()
                if (now - cfg.last_used) > self._ttl
            ]
            for sid in expired:
                del self._sessions[sid]
                path = _session_dir() / f"{sid}.json"
                if path.exists():
                    path.unlink()
            return len(expired)

    # ── list ─────────────────────────────────────────────────

    async def list_sessions(self) -> list[dict]:
        async with self._lock:
            return [
                {
                    "session_id": sid,
                    "provider"  : cfg.provider,
                    "model"     : cfg.model,
                    "has_key"   : True,
                    "created_at": cfg.created_at,
                    "last_used" : cfg.last_used,
                }
                for sid, cfg in self._sessions.items()
            ]

    def active_count(self) -> int:
        return len(self._sessions)

    # ── persistence ──────────────────────────────────────────

    async def _persist(self, cfg: SessionConfig):
        path = _session_dir() / f"{cfg.session_id}.json"
        loop = asyncio.get_event_loop()
        data = cfg.to_dict()
        await loop.run_in_executor(
            None,
            lambda: path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        )

    async def _load_all(self):
        import logging
        log  = logging.getLogger("p5mcp.session")
        sdir = _session_dir()
        loop = asyncio.get_event_loop()
        now  = time.time()
        loaded = 0

        for path in sdir.glob("*.json"):
            try:
                data = await loop.run_in_executor(
                    None, lambda p=path: json.loads(p.read_text("utf-8"))
                )
                cfg = SessionConfig.from_dict(data)
                if (now - cfg.last_used) > self._ttl:
                    path.unlink(missing_ok=True)
                    continue
                self._sessions[cfg.session_id] = cfg
                loaded += 1
            except Exception as exc:
                log.warning(f"Session load failed {path.name}: {exc}")

        log.info(f"Loaded {loaded} persisted sessions from disk.")
