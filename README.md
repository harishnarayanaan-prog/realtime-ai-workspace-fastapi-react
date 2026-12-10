# Real-Time AI Workspace

A collaborative document workspace built with **FastAPI**, **SQLAlchemy 2.x**, **React**, **TypeScript**, and **WebSockets**. Multiple users can authenticate, create workspaces, share documents with role-based access (`owner`, `editor`, `viewer`), edit concurrently via Operational Transformation (OT), see live presence, chat in real time, and invoke an AI assistant panel with explicit user-applied suggestions.

## Architecture & Highlights

- **Server-Authoritative Document Model**: Every document maintains a monotonically increasing integer `version` and an append-only `operations` log (`insert(pos, text)` and `delete(pos, length)`).
- **Pure-Function Operational Transformation (`rtworkspace.ot`)**: Incoming concurrent operations are transformed against committed operations since `base_version` under a per-document lock, applied, persisted, and broadcast to the room.
- **Offline-First AI Provider (`rtworkspace.ai_provider`)**: Defaults to `MockAIProvider` labelled `"mock, no LLM"` with zero network calls. An env-gated `OpenAIProvider` is available when `AI_PROVIDER=openai` and `OPENAI_API_KEY` are set in `.env`.
- **WebSocket Security**: First-message token authentication (no tokens in URLs), auth timeout, `Origin` allowlist, max frame size, per-connection sliding-window rate limit, Pydantic schema validation, and strict per-document room isolation.

## Local Setup

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy PyJWT httpx pytest pytest-cov ruff
Copy-Item ..\.env.example ..\.env
uvicorn rtworkspace.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## REST API

| Method | Path | Role Required | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Service health check |
| `POST` | `/api/auth/register` | Public | Register user (`scrypt` hash), return JWT |
| `POST` | `/api/auth/login` | Public | Authenticate user, return JWT |
| `GET` | `/api/auth/me` | Authenticated | Return current user profile |
| `GET` | `/api/workspaces` | Authenticated | List workspaces for current user |
| `POST` | `/api/workspaces` | Authenticated | Create workspace (caller becomes `owner`) |
| `POST` | `/api/workspaces/{id}/members` | `owner` | Add or update workspace member role |
| `GET` | `/api/workspaces/{id}/documents` | `viewer+` | List documents in workspace |
| `POST` | `/api/workspaces/{id}/documents` | `editor+` | Create document in workspace |
| `GET` | `/api/documents/{id}` | `viewer+` | Read document content and version |
| `POST` | `/api/documents/{id}/ops` | `editor+` | Submit OT operation via REST |
| `GET` | `/api/documents/{id}/ops?since=N` | `viewer+` | Fetch operations committed after version `N` |
| `GET` | `/api/documents/{id}/chat` | `viewer+` | Fetch persisted room chat history |

## WebSocket Protocol (`/ws/documents/{id}`)

1. **Client connects** (validated against `CORS_ORIGINS` `Origin` allowlist).
2. **First-message auth** (within `WS_AUTH_TIMEOUT_SECONDS`):
   `{"type": "auth", "token": "<jwt>"}` -> Server responds with `welcome` (document snapshot + `presence` list) or closes (`4001`/`4004`).
3. **Client frames**:
   - `{"type": "op", "op_type": "insert"|"delete", "pos": 0, "text": "...", "base_version": 0}`
   - `{"type": "chat", "content": "..."}`
   - `{"type": "ai_request", "action": "summarise"|"rewrite-selection"|"suggest-title", "selection": "..."}`
   - `{"type": "ping"}`
4. **Server frames**: `welcome`, `presence` (`join`/`leave`), `op`, `chat`, `ai_response` (includes `provider` label), `pong`, `error`.

## Security Model Summary

- Passwords hashed with `hashlib.scrypt` + 16-byte random salt; never stored or returned in plaintext.
- Non-members receive `404` on REST and `4004` on WebSocket so resource existence is never leaked.
- Viewers can read documents and request AI suggestions, but all writes (`op`, `chat`, document creation) are rejected server-side (`403` / `FORBIDDEN`).
- All document, chat, and AI text is rendered as plain React text nodes (no `dangerouslySetInnerHTML`).

## Limitations & Pending Work

- **Pending (COULD tier)**: Live remote cursors, document version history UI, real-LLM run with an API key, Docker containerization (`Not verified`), and horizontal scaling with Redis pub/sub.
- **PostgreSQL**: Supported via `DATABASE_URL`; `test_postgres.py` is skipped when `DATABASE_URL` is SQLite (`Not verified` against a live PostgreSQL instance in this session).
- **Single-process room state**: WebSocket rooms and per-document OT locks live in process memory.
