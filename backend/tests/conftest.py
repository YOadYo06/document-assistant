import os
import threading
import uuid
from http.server import ThreadingHTTPServer

# Must run before the app is imported: tests use their own database
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://docs:docs@localhost:5432/docs_test")
os.environ["REDIS_URL"] = os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15")
os.environ["LOGINS_PER_MINUTE"] = "1000"
os.environ["QUESTIONS_PER_MINUTE"] = "1000"

# Settings from your terminal or .env must not change how tests behave
os.environ["MODELS"] = "fake"
os.environ["KAFKA_SERVERS"] = ""

import pytest
from fastapi.testclient import TestClient
from moto.server import ThreadedMotoServer

from scripts.fake_llm import Handler

# A fake S3 server inside the test process: same API, nothing to install
llm_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=llm_server.serve_forever, daemon=True).start()
os.environ["LLM_URL"] = f"http://127.0.0.1:{llm_server.server_port}/v1"

s3_server = ThreadedMotoServer(port=0, verbose=False)
s3_server.start()
os.environ["S3_ENDPOINT"] = "http://127.0.0.1:%s" % s3_server.get_host_and_port()[1]

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # "with" runs the startup code (migrations)
        yield c


@pytest.fixture
def new_user(client):
    """Returns a function that registers a fresh user and gives back the auth headers."""

    def make() -> dict:
        email = f"{uuid.uuid4().hex[:12]}@test.dev"
        res = client.post("/v1/auth/register", json={"email": email, "password": "password123"})
        return {"Authorization": f"Bearer {res.json()['token']}"}

    return make