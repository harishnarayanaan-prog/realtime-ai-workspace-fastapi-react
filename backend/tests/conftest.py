"""Shared pytest fixtures for isolated SQLite databases and TestClient."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from rtworkspace import config, database
from rtworkspace.main import create_app
from rtworkspace.ws_manager import room_manager


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    """Return a per-test SQLite file path."""
    return tmp_path / "test_rtworkspace.db"


@pytest.fixture()
def client(
    test_db_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_url = f"sqlite:///{test_db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-signing-secret-for-unit-tests")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("WS_AUTH_TIMEOUT_SECONDS", "1.0")
    monkeypatch.setenv("WS_MAX_MESSAGE_BYTES", "4096")
    monkeypatch.setenv("WS_RATE_LIMIT_MAX_MESSAGES", "15")
    monkeypatch.setenv("WS_RATE_LIMIT_WINDOW_SECONDS", "10.0")

    config.get_settings.cache_clear()
    engine = database.create_db_engine(db_url)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    monkeypatch.setattr(database, "_engine", engine)
    monkeypatch.setattr(database, "_SessionLocal", factory)
    database.init_db(engine)
    room_manager._rooms.clear()

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    room_manager._rooms.clear()
    engine.dispose()
    config.get_settings.cache_clear()


@pytest.fixture()
def db_session(client: TestClient) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy Session bound to the test database."""
    factory = database.get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def register_user(
    client: TestClient,
    email: str,
    username: str,
    password: str = "StrongPass123!",
) -> dict:
    """Register a user and return the TokenResponse JSON."""
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "username": username, "password": password},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_headers(token: str) -> dict[str, str]:
    """Return Bearer Authorization headers."""
    return {"Authorization": f"Bearer {token}"}
