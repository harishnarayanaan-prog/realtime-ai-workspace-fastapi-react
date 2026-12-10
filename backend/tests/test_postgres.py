"""Optional PostgreSQL integration test (skipped unless DATABASE_URL is PostgreSQL)."""

import os

import pytest
from sqlalchemy import text

from rtworkspace.database import Base, create_db_engine

_DB_URL = os.environ.get("DATABASE_URL", "")
_IS_POSTGRES = _DB_URL.startswith("postgresql")


@pytest.mark.skipif(
    not _IS_POSTGRES,
    reason="DATABASE_URL does not point to PostgreSQL; skipping PostgreSQL integration test",
)
def test_postgres_schema_and_roundtrip() -> None:
    """Verify schema creation and simple query against PostgreSQL."""
    engine = create_db_engine(_DB_URL)
    Base.metadata.create_all(bind=engine)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar_one()
        assert result == 1
    engine.dispose()
