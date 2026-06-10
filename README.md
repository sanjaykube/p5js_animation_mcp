# 🎨 P5.js MCP Server

A **production-ready FastMCP server** for generating and processing [p5.js 2.0](https://p5js.org/) animations using multiple AI providers — Groq, OpenAI (ChatGPT), Google Gemini, and Kimi (Moonshot) — via LangChain.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🎨 **Generate** | Create p5.js animations from text prompts with optional system prompt override |
| ✏️ **Process** | Modify / fix / enhance existing sketches using AI |
| 📦 **CRUD** | Full create / read / update / delete + search + duplicate + export |
| 🔑 **Multi-Provider** | Groq, OpenAI, Gemini, Kimi — switchable per session |
| 🔒 **Isolated Sessions** | Each user's provider config and responses are strictly isolated |
| ⚡ **Async** | 100% async — safe for concurrent users |
| 💾 **Persistent** | File-backed sketch store (JSON), survives restarts |
| 🐳 **Deploy-ready** | Docker + docker-compose included |
| 📊 **Monitoring** | Built-in LangSmith tracing for detailed API usage & cost analysis |

---

## 📊 LangSmith Monitoring

This server includes built-in support for [LangSmith](https://smith.langchain.com/) tracing. To enable:

1. Create a LangSmith account and API key.
2. In your `.env` file, set:
   ```env
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_API_KEY=your_lsv2_key_here
   LANGCHAIN_PROJECT="p5js-animation-mcp"
   ```
3. All LLM calls from `generate_sketch` and `process_sketch` will now be traced with:
   - **Tags**: `session_id`, `sketch_id`, `provider`, `action`.
   - **Metadata**: Model name, detailed action type.
   - **Cost Analysis**: Automatic token usage tracking.

---

## 🗂 Project Structure

```
p5mcp/
├── src/
│   ├── server.py              # FastMCP app + lifespan
│   ├── tools/
│   │   ├── generate.py        # generate_sketch tool
│   │   ├── process.py         # process_sketch tool
│   │   ├── sketch_crud.py     # CRUD + search + export + stats
│   │   └── provider.py        # configure_provider + model tools
│   ├── utils/
│   │   ├── ai_provider.py     # LangChain provider factory
│   │   ├── session.py         # Per-user session manager
│   │   ├── store.py           # Async file-backed sketch store
│   │   ├── parser.py          # LLM response parser + validator
│   │   └── responses.py       # Typed response schema builders
│   └── prompts/
│       └── p5_prompts.py      # System & user prompt templates
├── tests/
│   └── test_core.py           # Unit tests (pytest-asyncio)
├── data/sketches/             # Sketch persistence dir (auto-created)
├── .env.example
├── pyproject.toml
├── Dockerfile
└── docker-compose.yml
```

---

## 🚀 Quick Start

### 1. Install

```bash
git clone <your-repo>
cd p5mcp
pip install -e ".[dev]"
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env as needed (PORT, SKETCH_DATA_DIR, etc.)
```

### 3. Run

```bash
# Development (hot reload)
ENV=development p5mcp

# OR directly
python -m p5mcp.src.server

# OR with uvicorn
uvicorn p5mcp.src.server:mcp --host 0.0.0.0 --port 8000 --reload
```

### 4. Docker

```bash
docker-compose up --build
```

---

## 🔧 MCP Tools Reference

### Provider Management

#### `configure_provider`
Must be called **before** generating or processing.

```json
{
  "session_id": "user-abc-123",
  "provider": "groq",
  "api_key": "gsk_...",
  "model": "llama-3.3-70b-versatile"   // optional
}
```

Supported providers:

| Provider | Default Model | Available Models |
|---|---|---|
| `groq` | `llama-3.3-70b-versatile` | llama-3.1-8b-instant, mixtral-8x7b-32768, gemma2-9b-it |
| `openai` | `gpt-4o` | gpt-4o-mini, gpt-4-turbo, gpt-3.5-turbo |
| `gemini` | `gemini-2.0-flash` | gemini-1.5-pro, gemini-1.5-flash |
| `kimi` | `moonshot-v1-8k` | moonshot-v1-32k, moonshot-v1-128k |

#### `get_current_provider`
```json
{ "session_id": "user-abc-123" }
```

#### `list_providers`
Lists all supported providers with models and docs links.

#### `update_model`
```json
{ "session_id": "user-abc-123", "model": "gpt-4o-mini" }
```

#### `clear_provider`
Removes provider config from session.

---

### Animation Generation

#### `generate_sketch`

```json
{
  "session_id": "user-abc-123",
  "user_prompt": "A fireworks explosion with colorful particles that fade out",
  "system_prompt": "...",        // optional – overrides default
  "extra_context": "Dark background, neon colors",  // optional
  "title": "My Fireworks",       // optional
  "tags": ["particles", "fireworks"],  // optional
  "save": true                   // default true
}
```

**Response:**
```json
{
  "success": true,
  "session_id": "user-abc-123",
  "action": "generated",
  "sketch": {
    "id": "uuid-...",
    "title": "My Fireworks",
    "description": "...",
    "code": "<!DOCTYPE html>...",
    "tags": ["particles", "fireworks"],
    "provider": "groq",
    "model": "llama-3.3-70b-versatile",
    "user_prompt": "...",
    "system_prompt": "..."
  },
  "message": "✅ Sketch 'My Fireworks' generated successfully.",
  "timestamp": 1710000000.0
}
```

---

### Processing Existing Sketches

#### `process_sketch`

```json
{
  "session_id": "user-abc-123",
  "sketch_id": "uuid-...",        // load from store
  "user_prompt": "Add mouse interaction – particles should follow the cursor",
  "save_as_new_version": true
}
```

Or with raw code directly:

```json
{
  "session_id": "user-abc-123",
  "raw_code": "<!DOCTYPE html>...",
  "user_prompt": "Fix the flickering issue and add color cycling"
}
```

**Response:**
```json
{
  "success": true,
  "action": "processed",
  "sketch": {
    "id": "uuid-...",
    "original_code": "...",
    "updated_code": "...",
    "changes_summary": "Added mouse-follow behavior to particles...",
    "provider": "openai",
    "model": "gpt-4o"
  }
}
```

---

### Sketch Library (CRUD)

#### `get_sketch`
```json
{ "session_id": "...", "sketch_id": "uuid-..." }
```

#### `list_sketches`
```json
{
  "session_id": "...",
  "tag": "particles",      // optional filter
  "provider": "groq",      // optional filter
  "limit": 20,
  "offset": 0
}
```

#### `update_sketch`
```json
{
  "session_id": "...",
  "sketch_id": "uuid-...",
  "title": "New Title",
  "description": "Updated desc",
  "tags": ["new", "tags"],
  "code": "<!DOCTYPE html>..."    // optional – replace code
}
```

#### `delete_sketch`
```json
{ "session_id": "...", "sketch_id": "uuid-..." }
```

#### `search_sketches`
```json
{ "session_id": "...", "query": "fireworks", "limit": 10 }
```

#### `duplicate_sketch`
```json
{ "session_id": "...", "sketch_id": "uuid-...", "new_title": "Fork of Fireworks" }
```

#### `export_sketch`
Returns raw HTML code + suggested filename for download.

#### `sketch_stats`
Returns total count, breakdown by provider, top 10 tags.

---

## 📐 Response Schema

All tools return a consistent envelope:

```json
{
  "success": true | false,
  "session_id": "...",
  "timestamp": 1710000000.0,
  "action": "generated | processed | read | list | deleted | error | ...",

  // On success: action-specific fields
  "sketch": { ... },
  "message": "...",

  // On error:
  "error": {
    "type": "NO_PROVIDER | NOT_FOUND | VALIDATION_ERROR | AI_ERROR",
    "detail": "...",
    "hint": "..."    // optional
  }
}
```

---

## 🧪 Running Tests

```bash
pytest tests/ -v

# With coverage
pytest tests/ -v --cov=p5mcp --cov-report=term-missing
```

---

## 🐳 Production Deployment

### Docker

```bash
cp .env.example .env
# Set PORT, SKETCH_DATA_DIR, ENV=production

docker-compose up -d
```

### Render / Railway / Fly.io

Set environment variables:
```
PORT=8000
HOST=0.0.0.0
ENV=production
SKETCH_DATA_DIR=/app/data/sketches
```

Start command:
```
python -m p5mcp.src.server
```

### Persistent Storage

Mount a volume to `SKETCH_DATA_DIR` (default `./data/sketches`) to persist sketches across deploys.

---

## 🔄 Workflow Example

```
1. Client connects
2. → configure_provider(session_id="u1", provider="groq", api_key="gsk_...")
3. → generate_sketch(session_id="u1", user_prompt="Spiral galaxy with glowing stars")
   ← { success: true, sketch: { id: "abc", code: "<!DOCTYPE html>..." } }
4. → process_sketch(session_id="u1", sketch_id="abc", user_prompt="Add audio reactivity")
   ← { success: true, sketch: { updated_code: "..." } }
5. → export_sketch(session_id="u1", sketch_id="abc")
   ← { code: "...", filename: "spiral_galaxy.html" }
```

---

## 🔒 Security Notes

- API keys are stored **only in-memory** per session and never logged or persisted to disk.
- Session data is strictly isolated — no cross-user data leakage.
- Sessions expire after `SESSION_TTL` seconds of inactivity (default 1 hour).
- For production, run behind a reverse proxy (nginx/caddy) with TLS.

---

## 📄 License

MIT
