"""REST endpoint tests: role matrix, status codes, ops catch-up, and concurrency."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from tests.conftest import auth_headers, register_user


def _setup_workspace_with_roles(client: TestClient) -> dict:
    owner = register_user(client, "owner@example.com", "owner")
    editor = register_user(client, "editor@example.com", "editor")
    viewer = register_user(client, "viewer@example.com", "viewer")
    outsider = register_user(client, "outsider@example.com", "outsider")

    ws_resp = client.post(
        "/api/workspaces",
        json={"name": "Alpha Team"},
        headers=auth_headers(owner["access_token"]),
    )
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]

    for user, role in [(editor, "editor"), (viewer, "viewer")]:
        m_resp = client.post(
            f"/api/workspaces/{ws_id}/members",
            json={"email": user["user"]["email"], "role": role},
            headers=auth_headers(owner["access_token"]),
        )
        assert m_resp.status_code == 201

    doc_resp = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "Design Spec", "content": "Hello"},
        headers=auth_headers(owner["access_token"]),
    )
    assert doc_resp.status_code == 201

    return {
        "owner": owner,
        "editor": editor,
        "viewer": viewer,
        "outsider": outsider,
        "ws_id": ws_id,
        "doc_id": doc_resp.json()["id"],
    }


def test_health_endpoint(client: TestClient) -> None:
    """Health endpoint returns 200 ok."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("role_key", "expected_status"),
    [
        pytest.param("owner", 201, id="owner_can_add_member"),
        pytest.param("editor", 403, id="editor_cannot_add_member"),
        pytest.param("viewer", 403, id="viewer_cannot_add_member"),
        pytest.param("outsider", 404, id="outsider_gets_404_on_add_member"),
    ],
)
def test_add_member_role_matrix(
    client: TestClient, role_key: str, expected_status: int
) -> None:
    """Only workspace owners can add members; non-members get 404."""
    env = _setup_workspace_with_roles(client)
    new_user = register_user(client, "newbie@example.com", "newbie")
    resp = client.post(
        f"/api/workspaces/{env['ws_id']}/members",
        json={"email": new_user["user"]["email"], "role": "viewer"},
        headers=auth_headers(env[role_key]["access_token"]),
    )
    assert resp.status_code == expected_status


@pytest.mark.parametrize(
    ("role_key", "expected_status"),
    [
        pytest.param("owner", 201, id="owner_can_create_doc"),
        pytest.param("editor", 201, id="editor_can_create_doc"),
        pytest.param("viewer", 403, id="viewer_cannot_create_doc"),
        pytest.param("outsider", 404, id="outsider_gets_404_on_create_doc"),
    ],
)
def test_create_document_role_matrix(
    client: TestClient, role_key: str, expected_status: int
) -> None:
    """Owners and editors can create documents; viewers get 403; outsiders get 404."""
    env = _setup_workspace_with_roles(client)
    resp = client.post(
        f"/api/workspaces/{env['ws_id']}/documents",
        json={"title": "Notes", "content": ""},
        headers=auth_headers(env[role_key]["access_token"]),
    )
    assert resp.status_code == expected_status


@pytest.mark.parametrize(
    ("role_key", "expected_status"),
    [
        pytest.param("owner", 200, id="owner_can_read_doc"),
        pytest.param("editor", 200, id="editor_can_read_doc"),
        pytest.param("viewer", 200, id="viewer_can_read_doc"),
        pytest.param("outsider", 404, id="outsider_gets_404_on_read_doc"),
    ],
)
def test_read_document_role_matrix(
    client: TestClient, role_key: str, expected_status: int
) -> None:
    """All workspace members can read documents; non-members get 404."""
    env = _setup_workspace_with_roles(client)
    resp = client.get(
        f"/api/documents/{env['doc_id']}",
        headers=auth_headers(env[role_key]["access_token"]),
    )
    assert resp.status_code == expected_status


@pytest.mark.parametrize(
    ("role_key", "expected_status"),
    [
        pytest.param("owner", 200, id="owner_can_submit_op"),
        pytest.param("editor", 200, id="editor_can_submit_op"),
        pytest.param("viewer", 403, id="viewer_cannot_submit_op"),
        pytest.param("outsider", 404, id="outsider_gets_404_on_submit_op"),
    ],
)
def test_submit_op_role_matrix(
    client: TestClient, role_key: str, expected_status: int
) -> None:
    """Viewers cannot write operations via REST; outsiders get 404."""
    env = _setup_workspace_with_roles(client)
    resp = client.post(
        f"/api/documents/{env['doc_id']}/ops",
        json={"op_type": "insert", "pos": 5, "text": "!", "base_version": 0},
        headers=auth_headers(env[role_key]["access_token"]),
    )
    assert resp.status_code == expected_status


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        pytest.param(
            {"op_type": "insert", "pos": 0, "text": "", "base_version": 0},
            422,
            id="empty_insert_text_422",
        ),
        pytest.param(
            {"op_type": "delete", "pos": 0, "length": 0, "base_version": 0},
            422,
            id="zero_delete_length_422",
        ),
        pytest.param(
            {"op_type": "insert", "pos": 0, "text": "x", "base_version": 99},
            409,
            id="ahead_base_version_409",
        ),
    ],
)
def test_op_validation_and_conflict_status_codes(
    client: TestClient, payload: dict, expected_status: int
) -> None:
    """Bad operation payloads return 422 and invalid base_version returns 409."""
    env = _setup_workspace_with_roles(client)
    resp = client.post(
        f"/api/documents/{env['doc_id']}/ops",
        json=payload,
        headers=auth_headers(env["editor"]["access_token"]),
    )
    assert resp.status_code == expected_status


def test_ops_since_catchup_and_stale_op_transform(client: TestClient) -> None:
    """Submitting a concurrent op with stale base_version transforms it and preserves both."""
    env = _setup_workspace_with_roles(client)
    headers = auth_headers(env["editor"]["access_token"])
    doc_id = env["doc_id"]

    # Op 1 at base_version 0: "Hello" -> "Hello world"
    r1 = client.post(
        f"/api/documents/{doc_id}/ops",
        json={"op_type": "insert", "pos": 5, "text": " world", "base_version": 0},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()[0]["version"] == 1

    # Op 2 also at stale base_version 0: insert "!" at pos 5 -> transformed to pos 11
    r2 = client.post(
        f"/api/documents/{doc_id}/ops",
        json={"op_type": "insert", "pos": 5, "text": "!", "base_version": 0},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()[0]["version"] == 2

    doc = client.get(f"/api/documents/{doc_id}", headers=headers).json()
    assert doc["content"] == "Hello world!"
    assert doc["version"] == 2

    ops_since_1 = client.get(f"/api/documents/{doc_id}/ops?since=1", headers=headers).json()
    assert [op["version"] for op in ops_since_1] == [2]


def test_concurrent_op_submissions_produce_consistent_versions(client: TestClient) -> None:
    """Concurrent REST op submissions produce contiguous unique versions without data loss."""
    env = _setup_workspace_with_roles(client)
    doc_id = env["doc_id"]
    token = env["editor"]["access_token"]

    def send_append(idx: int) -> int:
        resp = client.post(
            f"/api/documents/{doc_id}/ops",
            json={"op_type": "insert", "pos": 0, "text": f"[{idx}]", "base_version": 0},
            headers=auth_headers(token),
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(send_append, range(6)))

    assert all(code == 200 for code in statuses)
    ops = client.get(f"/api/documents/{doc_id}/ops?since=0", headers=auth_headers(token)).json()
    assert [op["version"] for op in ops] == [1, 2, 3, 4, 5, 6]
    doc = client.get(f"/api/documents/{doc_id}", headers=auth_headers(token)).json()
    assert doc["version"] == 6
    for idx in range(6):
        assert f"[{idx}]" in doc["content"]
