from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.db import get_conn
from app.schedule.service import FMT, REPEATS

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _valid(title: str, remind_at: str, repeat: str) -> bool:
    try:
        datetime.strptime(remind_at, FMT)
    except ValueError:
        return False
    return bool(title.strip()) and repeat in REPEATS


@router.get("/schedule")
def list_schedules(request: Request):
    with get_conn() as conn:
        items = conn.execute("SELECT * FROM schedules ORDER BY notified, remind_at").fetchall()
    return templates.TemplateResponse(request, "schedule.html", {"items": items, "repeats": REPEATS})


@router.post("/schedule")
def create_schedule(title: str = Form(...), remind_at: str = Form(...), repeat_rule: str = Form("none")):
    if _valid(title, remind_at, repeat_rule):
        with get_conn() as conn:
            conn.execute("INSERT INTO schedules (title, remind_at, repeat_rule) VALUES (?, ?, ?)",
                         (title.strip(), remind_at, repeat_rule))
    return RedirectResponse("/schedule", status_code=303)


def _get_item(item_id: int):
    with get_conn() as conn:
        item = conn.execute("SELECT * FROM schedules WHERE id = ?", (item_id,)).fetchone()
    if item is None:
        raise HTTPException(404, "일정을 찾을 수 없습니다")
    return item


@router.get("/schedule/{item_id}/edit")
def edit_page(request: Request, item_id: int):
    return templates.TemplateResponse(request, "schedule_edit.html",
                                      {"item": _get_item(item_id), "repeats": REPEATS})


@router.post("/schedule/{item_id}/edit")
def edit_schedule(item_id: int, title: str = Form(...), remind_at: str = Form(...),
                  repeat_rule: str = Form("none")):
    _get_item(item_id)
    if _valid(title, remind_at, repeat_rule):
        with get_conn() as conn:
            # 수정하면 알림을 다시 걸어 둔다
            conn.execute("UPDATE schedules SET title = ?, remind_at = ?, repeat_rule = ?, notified = 0 "
                         "WHERE id = ?", (title.strip(), remind_at, repeat_rule, item_id))
    return RedirectResponse("/schedule", status_code=303)


@router.post("/schedule/{item_id}/delete")
def delete_schedule(item_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM schedules WHERE id = ?", (item_id,))
    return RedirectResponse("/schedule", status_code=303)
