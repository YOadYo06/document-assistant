import logging
from functools import lru_cache

import redis
from fastapi import HTTPException

from app.config import settings

log = logging.getLogger(__name__)


@lru_cache
def client() -> redis.Redis:
    return redis.Redis.from_url(settings.redis_url, socket_timeout=0.2, socket_connect_timeout=0.2)


def limit(key: str, per_minute: int) -> None:
    """Fixed-window counter. If Redis is down we let the request through (and log it)."""
    try:
        pipe = client().pipeline()
        pipe.set(f"rate:{key}", 0, ex=60, nx=True)  # start a 60 s window if none exists
        pipe.incr(f"rate:{key}")
        count = pipe.execute()[1]
    except redis.RedisError as error:
        log.warning("rate limit skipped, Redis unavailable: %s", error)
        return
    if count > per_minute:
        raise HTTPException(429, "too many requests, retry in a minute")