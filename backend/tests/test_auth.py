import uuid


def test_register_then_login(client):
    body = {"email": f"{uuid.uuid4().hex}@test.dev", "password": "password123"}
    assert client.post("/v1/auth/register", json=body).status_code == 201
    assert "token" in client.post("/v1/auth/login", json=body).json()


def test_duplicate_email_and_wrong_password(client):
    body = {"email": f"{uuid.uuid4().hex}@test.dev", "password": "password123"}
    client.post("/v1/auth/register", json=body)
    assert client.post("/v1/auth/register", json=body).status_code == 409
    wrong = {**body, "password": "wrong-password"}
    assert client.post("/v1/auth/login", json=wrong).status_code == 401