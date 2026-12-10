# Security Model

## Authentication & Password Storage

- Passwords are hashed using Python stdlib `hashlib.scrypt` (`N=16384, r=8, p=1, dklen=32`) with a 16-byte cryptographic random salt (`secrets.token_bytes(16)`) and verified with `hmac.compare_digest`.
- Plaintext passwords and `password_hash` are never returned by any API endpoint or logged.
- Access tokens are short-lived HS256 JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=60` by default) validated via `PyJWT`.

## Authorization & Existence Hiding

- Workspace roles: `owner` > `editor` > `viewer`.
- Non-members and missing resources both return HTTP `404` (and WebSocket close `4004`) so workspace/document existence cannot be enumerated.
- Viewers receive HTTP `403` (and WebSocket `FORBIDDEN`) on any write operation (`POST /documents`, `POST /ops`, WS `op`, WS `chat`).

## WebSocket Hardening

- **No tokens in URLs**: Authentication occurs only via the first JSON frame (`{"type": "auth", "token": "..."}`) within `WS_AUTH_TIMEOUT_SECONDS` (closes `4001` on timeout or invalid token).
- **Origin allowlist**: Connections with a disallowed `Origin` header are closed immediately with `1008`.
- **Frame size limit**: Messages exceeding `WS_MAX_MESSAGE_BYTES` close the socket with `1009`.
- **Rate limiting**: Sliding-window per-connection rate limit (`WS_RATE_LIMIT_MAX_MESSAGES` per `WS_RATE_LIMIT_WINDOW_SECONDS`) returns `RATE_LIMITED` without crashing.
- **Room isolation**: `RoomManager` keys connections by `document_id`, preventing cross-room leakage of ops, chat, or presence.

## XSS & Prompt-Injection Safety

- The React frontend renders all document text, chat messages, and AI suggestions as plain text (no `dangerouslySetInnerHTML`).
- Document and chat content is treated strictly as untrusted data; prompt-injection strings cannot alter user roles, workspace permissions, or the active AI provider.
- AI suggestions are displayed in a preview card and require an explicit user **Apply** click (disabled for viewers), which submits a standard OT operation.
