from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_client import make_asgi_app

from app import auth, chat, documents, storage
from app.db import migrate, pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    storage.create_bucket()
    yield


app = FastAPI(title="Document Assistant", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.mount("/metrics", make_asgi_app())  # keep this private in production


@app.get("/health")
def health():
    with pool().connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "UP"}