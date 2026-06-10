FROM python:3.12-slim

LABEL maintainer="you@example.com"
LABEL description="P5.js MCP Server – FastMCP + LangChain"

# ── system deps ───────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ── app user ──────────────────────────────────
RUN useradd -m -u 1000 appuser

WORKDIR /app

# ── Python deps ───────────────────────────────
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e ".[dev]" || pip install --no-cache-dir -e .

# ── source ────────────────────────────────────
COPY src/ ./src/
COPY .env.example ./.env.example

# ── data dir ──────────────────────────────────
RUN mkdir -p /app/data/sketches && chown -R appuser /app

USER appuser

# ── healthcheck ───────────────────────────────
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

EXPOSE 8000

CMD ["python", "-m", "p5mcp.src.server"]
