import os
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.cafe.router import router as cafe_router
from app.cafe.service import generate_auto_posts, process_due_posts, recover_interrupted_posts
from app.core.db import init_db
from app.notes.router import router as notes_router
from app.notify.router import router as notify_router
from app.schedule.router import router as schedule_router
from app.schedule.service import check_due


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler = None
    if os.environ.get("DISABLE_SCHEDULER") != "1":
        recover_interrupted_posts()  # 지난번에 게시 도중 꺼졌다면 '실패'로 표시
        scheduler = BackgroundScheduler()
        scheduler.add_job(check_due, "interval", seconds=30, max_instances=1)
        scheduler.add_job(generate_auto_posts, "interval", seconds=30, max_instances=1)
        scheduler.add_job(process_due_posts, "interval", seconds=30, max_instances=1)
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Personal Hub", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent / "static")), name="static")
app.include_router(notes_router)
app.include_router(schedule_router)
app.include_router(notify_router)
app.include_router(cafe_router)


@app.get("/health")
def health():
    return {"ok": True}
