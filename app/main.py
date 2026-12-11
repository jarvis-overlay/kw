from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.db import init_db
from app.notes.router import router as notes_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Personal Hub", lifespan=lifespan)
app.include_router(notes_router)


@app.get("/health")
def health():
    return {"ok": True}
