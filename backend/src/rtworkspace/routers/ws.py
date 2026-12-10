"""WebSocket endpoint for real-time collaborative editing, presence, chat, and AI."""

import asyncio
import json

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from rtworkspace.ai_provider import get_ai_provider
from rtworkspace.config import Settings, get_settings
from rtworkspace.database import get_session_factory
from rtworkspace.models import ChatMessage, Document, User, WorkspaceRole
from rtworkspace.routers.documents import commit_document_op, get_document_with_role
from rtworkspace.schemas import (
    WSAIRequestMessage,
    WSAuthMessage,
    WSChatMessage,
    WSClientMessage,
    WSOpMessage,
    WSPingMessage,
)
from rtworkspace.security import decode_access_token, get_membership_or_404
from rtworkspace.ws_manager import RoomConnection, room_manager

router = APIRouter(tags=["websocket"])
_ws_message_adapter: TypeAdapter[WSClientMessage] = TypeAdapter(WSClientMessage)


def _is_origin_allowed(origin: str | None, settings: Settings) -> bool:
    """Check Origin header against the allowlist when Origin is present."""
    if origin is None:
        return True
    return origin in settings.cors_origin_list


async def _send_error(websocket: WebSocket, code: str, detail: str) -> None:
    await websocket.send_json({"type": "error", "code": code, "detail": detail})


def _authenticate_ws_connection(
    db: Session,
    document_id: int,
    token: str,
    settings: Settings,
) -> tuple[User, Document, str]:
    """Validate JWT and workspace membership for a document room."""
    user_id = decode_access_token(token, settings=settings)
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    doc = get_document_with_role(db, document_id, user.id, min_role=WorkspaceRole.VIEWER)
    membership = get_membership_or_404(db, doc.workspace_id, user.id, min_role=WorkspaceRole.VIEWER)
    return user, doc, membership.role


@router.websocket("/ws/documents/{document_id}")
async def document_websocket(websocket: WebSocket, document_id: int) -> None:
    """Real-time document collaboration socket with first-message authentication."""
    settings = get_settings()
    origin = websocket.headers.get("origin")
    if not _is_origin_allowed(origin, settings):
        await websocket.close(code=1008, reason="Origin not allowed")
        return

    await websocket.accept()

    # Step 1: First-message authentication with timeout (tokens never in URL)
    try:
        raw_auth = await asyncio.wait_for(
            websocket.receive_text(),
            timeout=settings.ws_auth_timeout_seconds,
        )
    except TimeoutError:
        await _send_error(websocket, "AUTH_TIMEOUT", "Authentication timed out")
        await websocket.close(code=4001, reason="Authentication timeout")
        return
    except WebSocketDisconnect:
        return

    if len(raw_auth.encode("utf-8")) > settings.ws_max_message_bytes:
        await _send_error(websocket, "MESSAGE_TOO_LARGE", "Message exceeds size limit")
        await websocket.close(code=1009, reason="Message too large")
        return

    try:
        auth_data = json.loads(raw_auth)
        auth_msg = WSAuthMessage.model_validate(auth_data)
    except (json.JSONDecodeError, ValidationError):
        await _send_error(websocket, "AUTH_REQUIRED", "First message must be valid auth frame")
        await websocket.close(code=4001, reason="Authentication required")
        return

    session_factory = get_session_factory()
    db = session_factory()
    try:
        user, doc, role = _authenticate_ws_connection(db, document_id, auth_msg.token, settings)
    except HTTPException as exc:
        db.close()
        close_code = 4004 if exc.status_code == 404 else 4001
        await _send_error(websocket, "AUTH_FAILED", str(exc.detail))
        await websocket.close(code=close_code, reason="Unauthorized")
        return
    finally:
        db.close()

    conn = RoomConnection(
        websocket=websocket,
        user_id=user.id,
        username=user.username,
        role=role,
        document_id=document_id,
    )
    room_manager.join(conn)

    try:
        presence = room_manager.presence_list(document_id)
        await websocket.send_json(
            {
                "type": "welcome",
                "document": {
                    "id": doc.id,
                    "title": doc.title,
                    "content": doc.content,
                    "version": doc.version,
                    "role": role,
                },
                "presence": presence,
            }
        )
        await room_manager.broadcast(
            document_id,
            {
                "type": "presence",
                "event": "join",
                "user": {"user_id": user.id, "username": user.username, "role": role},
                "presence": presence,
            },
            exclude=conn,
        )

        # Step 2: Authenticated message loop
        while True:
            raw_msg = await websocket.receive_text()

            if len(raw_msg.encode("utf-8")) > settings.ws_max_message_bytes:
                await _send_error(websocket, "MESSAGE_TOO_LARGE", "Message exceeds size limit")
                await websocket.close(code=1009, reason="Message too large")
                break

            if not room_manager.check_rate_limit(
                conn,
                max_messages=settings.ws_rate_limit_max_messages,
                window_seconds=settings.ws_rate_limit_window_seconds,
            ):
                await _send_error(websocket, "RATE_LIMITED", "Rate limit exceeded")
                continue

            try:
                parsed = json.loads(raw_msg)
                msg = _ws_message_adapter.validate_python(parsed)
            except (json.JSONDecodeError, ValidationError):
                await _send_error(websocket, "INVALID_MESSAGE", "Malformed or unknown message")
                continue

            if isinstance(msg, WSPingMessage):
                await websocket.send_json({"type": "pong"})
                continue

            if isinstance(msg, WSAuthMessage):
                await _send_error(websocket, "ALREADY_AUTHENTICATED", "Already authenticated")
                continue

            if isinstance(msg, WSOpMessage):
                if role == WorkspaceRole.VIEWER:
                    await _send_error(websocket, "FORBIDDEN", "Viewers cannot edit documents")
                    continue
                db = session_factory()
                try:
                    fresh_doc = get_document_with_role(
                        db, document_id, user.id, min_role=WorkspaceRole.EDITOR
                    )
                    updated_doc, persisted = commit_document_op(
                        db=db,
                        doc=fresh_doc,
                        user_id=user.id,
                        op_type=msg.op_type,
                        pos=msg.pos,
                        text=msg.text,
                        length=msg.length,
                        base_version=msg.base_version,
                    )
                except HTTPException as exc:
                    code = "CONFLICT" if exc.status_code == 409 else "ERROR"
                    await _send_error(websocket, code, str(exc.detail))
                    continue
                finally:
                    db.close()

                for op_row in persisted:
                    await room_manager.broadcast(
                        document_id,
                        {
                            "type": "op",
                            "operation": {
                                "id": op_row.id,
                                "document_id": op_row.document_id,
                                "user_id": op_row.user_id,
                                "version": op_row.version,
                                "op_type": op_row.op_type,
                                "pos": op_row.pos,
                                "text": op_row.text,
                                "length": op_row.length,
                            },
                            "server_version": updated_doc.version,
                            "client_op_id": msg.client_op_id,
                        },
                    )
                continue

            if isinstance(msg, WSChatMessage):
                if role == WorkspaceRole.VIEWER:
                    await _send_error(websocket, "FORBIDDEN", "Viewers cannot send chat messages")
                    continue
                db = session_factory()
                try:
                    get_document_with_role(
                        db, document_id, user.id, min_role=WorkspaceRole.EDITOR
                    )
                    chat_row = ChatMessage(
                        document_id=document_id,
                        user_id=user.id,
                        content=msg.content,
                    )
                    db.add(chat_row)
                    db.commit()
                    db.refresh(chat_row)
                finally:
                    db.close()

                await room_manager.broadcast(
                    document_id,
                    {
                        "type": "chat",
                        "message": {
                            "id": chat_row.id,
                            "document_id": chat_row.document_id,
                            "user_id": chat_row.user_id,
                            "username": user.username,
                            "content": chat_row.content,
                            "created_at": chat_row.created_at.isoformat(),
                        },
                    },
                )
                continue

            if isinstance(msg, WSAIRequestMessage):
                db = session_factory()
                try:
                    fresh_doc = get_document_with_role(
                        db, document_id, user.id, min_role=WorkspaceRole.VIEWER
                    )
                    content_snapshot = fresh_doc.content
                finally:
                    db.close()

                provider = get_ai_provider(settings)
                ai_result = await provider.generate(
                    action=msg.action,
                    document_content=content_snapshot,
                    selection=msg.selection,
                    instruction=msg.instruction,
                )
                await websocket.send_json(
                    {
                        "type": "ai_response",
                        "action": ai_result.action,
                        "suggestion": ai_result.suggestion,
                        "provider": ai_result.provider,
                        "is_mock": ai_result.is_mock,
                    }
                )

    except WebSocketDisconnect:
        pass
    finally:
        room_manager.leave(conn)
        remaining_presence = room_manager.presence_list(document_id)
        await room_manager.broadcast(
            document_id,
            {
                "type": "presence",
                "event": "leave",
                "user": {"user_id": user.id, "username": user.username, "role": role},
                "presence": remaining_presence,
            },
        )
