from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@router.get("/")
def list_notes(request: Request, q: Optional[str] = None):
    q = (q or "").strip()
    sql = "SELECT * FROM notes"
    args: tuple = ()
    if q:
        sql += " WHERE title LIKE ? OR body LIKE ?"
        args = (f"%{q}%", f"%{q}%")
    sql += " ORDER BY pinned DESC, id DESC"
    with get_conn() as conn:
        notes = conn.execute(sql, args).fetchall()
    return templates.TemplateResponse(request, "notes.html", {"notes": notes, "q": q})


@router.post("/notes")
def create_note(title: str = Form(...), body: str = Form("")):
    title = title.strip()
    if title:
        with get_conn() as conn:
            conn.execute("INSERT INTO notes (title, body, created_at) VALUES (?, ?, ?)",
                         (title, body, _now()))
    return RedirectResponse("/", status_code=303)


def _get_note(note_id: int):
    with get_conn() as conn:
        note = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if note is None:
        raise HTTPException(404, "메모를 찾을 수 없습니다")
    return note


@router.get("/notes/{note_id}/edit")
def edit_note_page(request: Request, note_id: int):
    return templates.TemplateResponse(request, "note_edit.html", {"note": _get_note(note_id)})


@router.post("/notes/{note_id}/edit")
def edit_note(note_id: int, title: str = Form(...), body: str = Form("")):
    _get_note(note_id)
    title = title.strip()
    if title:
        with get_conn() as conn:
            conn.execute("UPDATE notes SET title = ?, body = ? WHERE id = ?", (title, body, note_id))
    return RedirectResponse("/", status_code=303)


@router.post("/notes/{note_id}/pin")
def toggle_pin(note_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE notes SET pinned = 1 - pinned WHERE id = ?", (note_id,))
    return RedirectResponse("/", status_code=303)


@router.post("/notes/{note_id}/delete")
def delete_note(note_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return RedirectResponse("/", status_code=303)
