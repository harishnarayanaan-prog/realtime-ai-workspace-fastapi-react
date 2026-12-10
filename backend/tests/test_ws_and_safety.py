"""WebSocket protocol, security, presence, chat persistence, and room-isolation tests."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from tests.conftest import auth_headers, register_user

from rtworkspace.security import create_access_token


def _setup_two_rooms(client: TestClient) -> dict:
    owner = register_user(client, "ws_owner@example.com", "ws_owner")
    editor = register_user(client, "ws_editor@example.com", "ws_editor")
    viewer = register_user(client, "ws_viewer@example.com", "ws_viewer")
    outsider = register_user(client, "ws_outsider@example.com", "ws_outsider")

    ws_id = client.post(
        "/api/workspaces",
        json={"name": "WS Workspace"},
        headers=auth_headers(owner["access_token"]),
    ).json()["id"]

    for user, role in [(editor, "editor"), (viewer, "viewer")]:
        client.post(
            f"/api/workspaces/{ws_id}/members",
            json={"email": user["user"]["email"], "role": role},
            headers=auth_headers(owner["access_token"]),
        )

    doc_a = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "Doc A", "content": "Alpha"},
        headers=auth_headers(owner["access_token"]),
    ).json()["id"]

    doc_b = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "Doc B", "content": "Beta"},
        headers=auth_headers(owner["access_token"]),
    ).json()["id"]

    return {
        "owner": owner,
        "editor": editor,
        "viewer": viewer,
        "outsider": outsider,
        "doc_a": doc_a,
        "doc_b": doc_b,
    }


def test_ws_bad_origin_rejected(client: TestClient) -> None:
    """WebSocket connection from a disallowed Origin is closed with 1008."""
    env = _setup_two_rooms(client)
    with (
        pytest.raises(WebSocketDisconnect) as exc_info,
        client.websocket_connect(
            f"/ws/documents/{env['doc_a']}",
            headers={"origin": "https://evil.example"},
        ),
    ):
        pass
    assert exc_info.value.code == 1008


@pytest.mark.parametrize(
    ("auth_mode", "expected_code"),
    [
        pytest.param("expired", 4001, id="expired_token_rejected"),
        pytest.param("tampered", 4001, id="tampered_token_rejected"),
        pytest.param("non_auth_frame", 4001, id="non_auth_first_frame_rejected"),
        pytest.param("outsider", 4004, id="outsider_rejected_with_4004"),
    ],
)
def test_ws_auth_failures(client: TestClient, auth_mode: str, expected_code: int) -> None:
    """Invalid tokens, non-auth first frames, and non-members are cleanly closed."""
    env = _setup_two_rooms(client)
    with client.websocket_connect(
        f"/ws/documents/{env['doc_a']}",
        headers={"origin": "http://localhost:5173"},
    ) as ws:
        if auth_mode == "expired":
            tok = create_access_token(
                env["owner"]["user"]["id"], expires_delta=timedelta(seconds=-10)
            )
            ws.send_json({"type": "auth", "token": tok})
        elif auth_mode == "tampered":
            ws.send_json({"type": "auth", "token": env["owner"]["access_token"][:-4] + "ZZZZ"})
        elif auth_mode == "non_auth_frame":
            ws.send_json({"type": "ping"})
        else:
            ws.send_json({"type": "auth", "token": env["outsider"]["access_token"]})

        err = ws.receive_json()
        assert err["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == expected_code


def test_ws_auth_timeout_closes_connection(client: TestClient) -> None:
    """Idle unauthenticated WebSocket closes with 4001 after auth timeout."""
    env = _setup_two_rooms(client)
    with client.websocket_connect(
        f"/ws/documents/{env['doc_a']}",
        headers={"origin": "http://localhost:5173"},
    ) as ws:
        err = ws.receive_json()
        assert err["code"] == "AUTH_TIMEOUT"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == 4001


def test_ws_malformed_json_unknown_type_and_oversized(client: TestClient) -> None:
    """Malformed JSON and unknown types return errors without crashing; oversized closes 1009."""
    env = _setup_two_rooms(client)
    with client.websocket_connect(
        f"/ws/documents/{env['doc_a']}",
        headers={"origin": "http://localhost:5173"},
    ) as ws:
        ws.send_json({"type": "auth", "token": env["editor"]["access_token"]})
        assert ws.receive_json()["type"] == "welcome"

        ws.send_text("{not-valid-json")
        assert ws.receive_json()["code"] == "INVALID_MESSAGE"

        ws.send_json({"type": "unknown_cmd", "payload": 123})
        assert ws.receive_json()["code"] == "INVALID_MESSAGE"

        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"

        # Exceeds WS_MAX_MESSAGE_BYTES=4096 in test fixture
        ws.send_text("x" * 5000)
        assert ws.receive_json()["code"] == "MESSAGE_TOO_LARGE"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == 1009


def test_ws_rate_limit_triggers(client: TestClient) -> None:
    """Exceeding per-connection rate limit returns RATE_LIMITED error."""
    env = _setup_two_rooms(client)
    with client.websocket_connect(
        f"/ws/documents/{env['doc_a']}",
        headers={"origin": "http://localhost:5173"},
    ) as ws:
        ws.send_json({"type": "auth", "token": env["editor"]["access_token"]})
        assert ws.receive_json()["type"] == "welcome"

        codes: list[str] = []
        for _ in range(18):
            ws.send_json({"type": "ping"})
            frame = ws.receive_json()
            codes.append(frame.get("code", frame["type"]))

        assert "RATE_LIMITED" in codes


def test_ws_viewer_cannot_write_op_or_chat(client: TestClient) -> None:
    """Viewers receive FORBIDDEN on op and chat frames over WebSocket."""
    env = _setup_two_rooms(client)
    with client.websocket_connect(
        f"/ws/documents/{env['doc_a']}",
        headers={"origin": "http://localhost:5173"},
    ) as ws:
        ws.send_json({"type": "auth", "token": env["viewer"]["access_token"]})
        assert ws.receive_json()["type"] == "welcome"

        ws.send_json(
            {"type": "op", "op_type": "insert", "pos": 0, "text": "hack", "base_version": 0}
        )
        assert ws.receive_json()["code"] == "FORBIDDEN"

        ws.send_json({"type": "chat", "content": "viewer message"})
        assert ws.receive_json()["code"] == "FORBIDDEN"


def test_ws_presence_chat_and_no_cross_room_leakage(client: TestClient) -> None:
    """Ops, chat, and presence stay strictly isolated inside their document room."""
    env = _setup_two_rooms(client)
    headers = {"origin": "http://localhost:5173"}

    with (
        client.websocket_connect(f"/ws/documents/{env['doc_a']}", headers=headers) as ws_a_owner,
        client.websocket_connect(f"/ws/documents/{env['doc_b']}", headers=headers) as ws_b_editor,
    ):
        ws_a_owner.send_json({"type": "auth", "token": env["owner"]["access_token"]})
        ws_b_editor.send_json({"type": "auth", "token": env["editor"]["access_token"]})

        assert ws_a_owner.receive_json()["type"] == "welcome"
        assert ws_b_editor.receive_json()["type"] == "welcome"

        # Viewer joins doc A -> owner in doc A gets join event; editor in doc B does not
        with client.websocket_connect(f"/ws/documents/{env['doc_a']}", headers=headers) as ws_a_v:
            ws_a_v.send_json({"type": "auth", "token": env["viewer"]["access_token"]})
            welcome_v = ws_a_v.receive_json()
            assert len(welcome_v["presence"]) == 2

            join_evt = ws_a_owner.receive_json()
            assert join_evt["type"] == "presence"
            assert join_evt["event"] == "join"

            # Owner sends op & chat in doc A
            ws_a_owner.send_json(
                {
                    "type": "op",
                    "op_type": "insert",
                    "pos": 5,
                    "text": "!",
                    "base_version": 0,
                    "client_op_id": "op-1",
                }
            )
            op_evt_owner = ws_a_owner.receive_json()
            op_evt_viewer = ws_a_v.receive_json()
            assert op_evt_owner["type"] == "op"
            assert op_evt_viewer["operation"]["version"] == 1

            ws_a_owner.send_json({"type": "chat", "content": "Room A secret"})
            assert ws_a_owner.receive_json()["type"] == "chat"
            assert ws_a_v.receive_json()["message"]["content"] == "Room A secret"

        # Viewer left doc A -> owner receives leave event
        leave_evt = ws_a_owner.receive_json()
        assert leave_evt["type"] == "presence"
        assert leave_evt["event"] == "leave"

        # Verify doc B editor receives ping/pong with zero leaked doc A frames
        ws_b_editor.send_json({"type": "ping"})
        assert ws_b_editor.receive_json() == {"type": "pong"}

    # Verify chat persisted via REST
    chat_resp = client.get(
        f"/api/documents/{env['doc_a']}/chat",
        headers=auth_headers(env["owner"]["access_token"]),
    )
    assert chat_resp.status_code == 200
    assert [m["content"] for m in chat_resp.json()] == ["Room A secret"]
