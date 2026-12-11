from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/")
def list_notes(request: Request):
    with get_conn() as conn:
        notes = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
    return templates.TemplateResponse(request, "notes.html", {"notes": notes})


@router.post("/notes")
def create_note(title: str = Form(...), body: str = Form("")):
    title = title.strip()
    if title:
        with get_conn() as conn:
            conn.execute("INSERT INTO notes (title, body) VALUES (?, ?)", (title, body))
    return RedirectResponse("/", status_code=303)


@router.post("/notes/{note_id}/delete")
def delete_note(note_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return RedirectResponse("/", status_code=303)
