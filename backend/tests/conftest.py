import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure test runs use isolated temporary SQLite & storage before importing app
_tmp_dir = tempfile.mkdtemp(prefix="mnemos_test_")
os.environ["SUPABASE_DB_URL"] = f"sqlite:///{Path(_tmp_dir) / 'test.db'}"
os.environ["LOCAL_STORAGE_DIR"] = str(Path(_tmp_dir) / "storage")
os.environ["ALLOW_DEV_AUTH"] = "true"
os.environ["GEMINI_API_KEY"] = ""
os.environ["LANGSMITH_TRACING"] = "false"

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.utils.security import create_dev_token  # noqa: E402


@pytest.fixture()
def db_session():
    db_path = Path(_tmp_dir) / "test_fixture.db"
    if db_path.exists():
        db_path.unlink()
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers_user_a():
    token = create_dev_token("user-a-uuid", "alice@mnemos.local", "Alice")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def auth_headers_user_b():
    token = create_dev_token("user-b-uuid", "bob@mnemos.local", "Bob")
    return {"Authorization": f"Bearer {token}"}
