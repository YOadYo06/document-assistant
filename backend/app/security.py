from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

hasher = PasswordHasher()  # argon2id: slow on purpose, salted automatically
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return hasher.verify(stored, password)
    except VerificationError:
        return False


def create_token(user_id: UUID) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=settings.jwt_hours)}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> UUID:
    """Add `user: UUID = Depends(current_user)` to any endpoint that needs a logged-in user."""
    if credentials is None:
        raise HTTPException(401, "missing token")
    try:
        # algorithms=[...] is essential: never let the token choose how it is verified
        claims = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"],
                            options={"require": ["exp", "sub"]})
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "invalid token")