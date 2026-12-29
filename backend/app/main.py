from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import auth
from app.db import migrate, pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    yield


app = FastAPI(title="Document Assistant", lifespan=lifespan)
app.include_router(auth.router)


@app.get("/health")
def health():
    with pool().connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "UP"}