"""WebSocket room manager for presence, isolated broadcasts, and rate limiting."""

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket


@dataclass(eq=False)
class RoomConnection:
    """Active authenticated WebSocket connection in a document room."""

    websocket: WebSocket
    user_id: int
    username: str
    role: str
    document_id: int
    msg_timestamps: deque[float] = field(default_factory=deque)


class RoomManager:
    """Manages per-document WebSocket rooms with strict isolation."""

    def __init__(self) -> None:
        self._rooms: dict[int, set[RoomConnection]] = defaultdict(set)

    def join(self, conn: RoomConnection) -> None:
        """Add a connection to its document room."""
        self._rooms[conn.document_id].add(conn)

    def leave(self, conn: RoomConnection) -> None:
        """Remove a connection from its document room."""
        room = self._rooms.get(conn.document_id)
        if room is None:
            return
        room.discard(conn)
        if not room:
            self._rooms.pop(conn.document_id, None)

    def presence_list(self, document_id: int) -> list[dict[str, Any]]:
        """Return deduplicated list of online users in a document room."""
        room = self._rooms.get(document_id, set())
        by_user: dict[int, dict[str, Any]] = {}
        for conn in room:
            by_user[conn.user_id] = {
                "user_id": conn.user_id,
                "username": conn.username,
                "role": conn.role,
            }
        return [by_user[uid] for uid in sorted(by_user)]

    async def broadcast(
        self,
        document_id: int,
        payload: dict[str, Any],
        exclude: RoomConnection | None = None,
    ) -> None:
        """Broadcast a JSON payload only to connections in `document_id`."""
        room = list(self._rooms.get(document_id, set()))
        for conn in room:
            if conn is exclude:
                continue
            try:
                await conn.websocket.send_json(payload)
            except Exception:
                self.leave(conn)

    @staticmethod
    def check_rate_limit(
        conn: RoomConnection,
        max_messages: int,
        window_seconds: float,
    ) -> bool:
        """Return True if under rate limit and record timestamp, False if exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        while conn.msg_timestamps and conn.msg_timestamps[0] < cutoff:
            conn.msg_timestamps.popleft()
        if len(conn.msg_timestamps) >= max_messages:
            return False
        conn.msg_timestamps.append(now)
        return True


room_manager = RoomManager()
