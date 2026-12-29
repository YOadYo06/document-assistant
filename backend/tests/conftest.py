import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://docs:docs@localhost:5432/docs_test")

os.environ["MODELS"] = "fake"
os.environ["KAFKA_SERVERS"] = ""


import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c