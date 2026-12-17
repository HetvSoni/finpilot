import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="finpilot-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-use-0123456789"
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["ASSISTANT_RATE_LIMIT_PER_MINUTE"] = "0"
# Never use a developer's real Plaid keys from .env in tests.
os.environ["PLAID_CLIENT_ID"] = ""
os.environ["PLAID_SECRET"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client_factory():
    clients = []

    def make() -> TestClient:
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture(scope="session")
def demo(client_factory):
    c = client_factory()
    r = c.post("/api/auth/demo-login")
    assert r.status_code == 200, r.text
    return c


_counter = {"n": 0}


@pytest.fixture
def new_user(client_factory):
    def make(name="Test User"):
        _counter["n"] += 1
        c = client_factory()
        r = c.post("/api/auth/register", json={"email": f"user{_counter['n']}@example.com",
                                               "full_name": name, "password": "Password123"})
        assert r.status_code == 201, r.text
        return c
    return make
