# Architecture

## System Overview

- **Backend (`backend/src/rtworkspace`)**: FastAPI application with SQLAlchemy 2.x persistence (SQLite default, PostgreSQL via `DATABASE_URL`), pure-function Operational Transformation (`ot.py`), in-memory room manager (`ws_manager.py`), and pluggable AI provider (`ai_provider.py`).
- **Frontend (`frontend/src`)**: React + TypeScript + Tailwind CSS client with `useDocumentSocket` managing first-message auth, exponential backoff reconnects, and plain-text rendering.

## Real-Time Edit Sequence

```mermaid
sequenceDiagram
    participant C1 as Client A (Editor)
    participant WS as FastAPI WS (/ws/documents/{id})
    participant OT as OT Engine (ot.py)
    participant DB as SQLite / PostgreSQL
    participant C2 as Client B (Editor/Viewer)

    C1->>WS: {"type": "auth", "token": "<jwt>"}
    WS->>DB: Verify JWT & workspace membership
    WS-->>C1: {"type": "welcome", "document": {...}, "presence": [...]}
    WS-->>C2: {"type": "presence", "event": "join", ...}

    C1->>WS: {"type": "op", "op_type": "insert", "pos": 5, "text": "!", "base_version": 0}
    WS->>OT: Acquire per-doc lock & load ops where version > base_version
    OT-->>WS: Transformed op(s)
    WS->>DB: Apply to Document.content, bump version, insert Operation
    WS-->>C1: {"type": "op", "operation": {...}, "server_version": 1}
    WS-->>C2: {"type": "op", "operation": {...}, "server_version": 1}
```
