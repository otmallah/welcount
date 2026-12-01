import pytest
from fastapi.testclient import TestClient

from app.database import connect, init_db
from app.main import app


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WELCOUNT_DB", str(tmp_path / "api.db"))
    with TestClient(app) as test_client:  # `with` runs the lifespan (schema + seed)
        yield test_client
