from fastapi import APIRouter, HTTPException, Request
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, EmailStr, Field

from app import ratelimit, security
from app.config import settings
from app.db import pool

router = APIRouter(prefix="/v1/auth", tags=["auth"])

# Used when the email does not exist, so both failures take the same time
DUMMY_HASH = security.hash_password("not-a-real-password")


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@router.post("/register", status_code=201)
def register(body: Credentials):
    try:
        with pool().connection() as conn:
            row = conn.execute(
                "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                (body.email.lower(), security.hash_password(body.password)),
            ).fetchone()
    except UniqueViolation:  # the database decides; "check, then insert" has a race condition
        raise HTTPException(409, "email already used")
    return {"token": security.create_token(row["id"])}


@router.post("/login")
def login(body: Credentials, request: Request):
    ratelimit.limit(f"login:{request.client.host}:{body.email.lower()}", settings.logins_per_minute)
    with pool().connection() as conn:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = %s", (body.email.lower(),)
        ).fetchone()
    stored = user["password_hash"] if user else DUMMY_HASH
    if not security.verify_password(stored, body.password) or not user:
        raise HTTPException(401, "wrong email or password")
    return {"token": security.create_token(user["id"])}