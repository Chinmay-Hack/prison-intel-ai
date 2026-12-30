"""Tests run on a throwaway SQLite file, or on TEST_DATABASE_URL when it is set."""

import base64
import itertools
import os
import tempfile
from pathlib import Path

_folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite:///{(Path(_folder.name) / 'test.db').as_posix()}"
)
os.environ["AUDIO_DIR"] = str(Path(_folder.name) / "audio")
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["DATA_ENCRYPTION_KEY"] = base64.b64encode(os.urandom(32)).decode()
# The rules need no model, so the workflow tests give the same result everywhere. The tests of
# each engine choose it themselves.
os.environ["AI_PROVIDER"] = "rules"
os.environ["OLLAMA_MODEL"] = "qwen3:4b"
os.environ["RUN_WORKER"] = "false"
os.environ["SPEAKER_SEPARATION"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, create_schema, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORD = "test-only-password"
_stations = itertools.count(1)


def station(**changes) -> str:
    """A new telephone that is ready for a call. Returns its station ID."""
    from app.models import Telephone
    from app.services import access_numbers

    code = f"TEST-{next(_stations):03d}"
    with SessionLocal() as db:
        phone = Telephone(**{
            "code": code, "name": f"Test telephone {code}", "prison": "Test prison",
            "block": "Test block", "station_number": code[-3:], "location": "Test booth",
            "feed_connected": True, "monitoring_authorized": True,
            "authorization_reference": "TEST", "is_demo": True, **changes,
        })
        access_numbers.give(db, phone)
        db.add(phone)
        db.commit()
    return code


@pytest.fixture(scope="session", autouse=True)
def database():
    assert "test" in str(engine.url.database), "Refusing to wipe a database not named 'test'"
    Base.metadata.drop_all(engine)
    create_schema()
    with SessionLocal() as db:
        seed(db, PASSWORD)
    yield
    engine.dispose()


@pytest.fixture
def anonymous():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def sign_in():
    clients = []

    def _sign_in(username: str) -> TestClient:
        client = TestClient(app)
        clients.append(client)
        reply = client.post(
            "/api/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert reply.status_code == 200, reply.text
        return client

    yield _sign_in
    for client in clients:
        client.close()
