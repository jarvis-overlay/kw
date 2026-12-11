from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.db import get_conn
from app.schedule.service import FMT

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/schedule")
def list_schedules(request: Request):
    with get_conn() as conn:
        items = conn.execute("SELECT * FROM schedules ORDER BY remind_at").fetchall()
    return templates.TemplateResponse(request, "schedule.html", {"items": items})


@router.post("/schedule")
def create_schedule(title: str = Form(...), remind_at: str = Form(...)):
    title = title.strip()
    try:
        datetime.strptime(remind_at, FMT)
        valid = True
    except ValueError:
        valid = False
    if title and valid:
        with get_conn() as conn:
            conn.execute("INSERT INTO schedules (title, remind_at) VALUES (?, ?)", (title, remind_at))
    return RedirectResponse("/schedule", status_code=303)


@router.post("/schedule/{item_id}/delete")
def delete_schedule(item_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM schedules WHERE id = ?", (item_id,))
    return RedirectResponse("/schedule", status_code=303)
