import json
import secrets
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import List
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.cafe import naver
from app.cafe.parse import parse_board_url
from app.cafe.service import FMT
from app.core import config
from app.core.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif"}
MAX_IMAGES = 10          # 네이버 쪽 제한이 확인되지 않아 보수적으로 제한
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _back(path: str, notice: str = "") -> RedirectResponse:
    url = path + (f"?notice={quote(notice)}" if notice else "")
    return RedirectResponse(url, status_code=303)


def _now_fmt() -> str:
    return datetime.now().strftime(FMT)


# ---------- 화면 ----------
@router.get("/cafe")
def cafe_page(request: Request, notice: str = ""):
    with get_conn() as conn:
        boards = conn.execute("SELECT * FROM cafe_boards ORDER BY id").fetchall()
        tpls = [dict(r) for r in conn.execute("SELECT * FROM post_templates ORDER BY id")]
        posts = conn.execute(
            "SELECT p.*, b.name AS board_name FROM cafe_posts p "
            "LEFT JOIN cafe_boards b ON b.id = p.board_id "
            "ORDER BY (p.status IN ('pending','posting')) DESC, p.scheduled_at"
        ).fetchall()
    posts = [{**dict(p), "image_count": len(json.loads(p["images"]))} for p in posts]
    return templates.TemplateResponse(request, "cafe.html", {
        "boards": boards, "tpls": tpls, "posts": posts, "notice": notice,
        "dry_run": config.dry_run(), "connected": naver.token_status() is not None,
        "max_images": MAX_IMAGES,
    })


@router.get("/cafe/settings")
def settings_page(request: Request, notice: str = ""):
    with get_conn() as conn:
        boards = conn.execute("SELECT * FROM cafe_boards ORDER BY id").fetchall()
        tpls = conn.execute("SELECT * FROM post_templates ORDER BY id").fetchall()
    exp = naver.token_status()
    return templates.TemplateResponse(request, "cafe_settings.html", {
        "boards": boards, "tpls": tpls, "notice": notice, "dry_run": config.dry_run(),
        "has_keys": bool(config.naver_client_id() and config.naver_client_secret()),
        "connected": exp is not None,
        "expires": datetime.fromtimestamp(exp).strftime("%Y-%m-%d %H:%M") if exp else "",
        "redirect_uri": config.naver_redirect_uri(),
    })


# ---------- 네이버 로그인 ----------
@router.get("/naver/login")
def naver_login(reprompt: int = 0):
    if not (config.naver_client_id() and config.naver_client_secret()):
        return _back("/cafe/settings", ".env 에 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 을 먼저 넣어 주세요")
    state = secrets.token_urlsafe(16)
    resp = RedirectResponse(naver.authorize_url(state, bool(reprompt)), status_code=302)
    resp.set_cookie("naver_state", state, max_age=600, httponly=True, samesite="lax")
    return resp


@router.get("/naver/callback")
def naver_callback(request: Request, code: str = "", state: str = "", error: str = "",
                   error_description: str = ""):
    if error:
        return _back("/cafe/settings", f"네이버 로그인 실패: {error_description or error}")
    expected = request.cookies.get("naver_state")
    if not code or not expected or not secrets.compare_digest(expected, state):
        raise HTTPException(400, "잘못된 로그인 요청입니다 (state 불일치)")
    try:
        naver.exchange_code(code, state)
    except naver.NaverError as e:
        return _back("/cafe/settings", f"토큰 발급 실패: {e}")
    resp = _back("/cafe/settings", "네이버 계정이 연결되었습니다")
    resp.delete_cookie("naver_state")
    return resp


@router.post("/naver/disconnect")
def naver_disconnect():
    naver.disconnect()
    return _back("/cafe/settings", "연결을 해제했습니다")


# ---------- 게시판 ----------
@router.post("/cafe/boards")
def add_board(name: str = Form(...), url: str = Form(""), club_id: str = Form(""), menu_id: str = Form("")):
    ids = parse_board_url(url) if url.strip() else None
    if ids is None and club_id.strip().isdigit() and menu_id.strip().isdigit():
        ids = (club_id.strip(), menu_id.strip())
    if not name.strip():
        return _back("/cafe/settings", "게시판 이름을 입력해 주세요")
    if ids is None:
        return _back("/cafe/settings", "주소에서 카페 ID·게시판 ID를 찾지 못했습니다. 게시판 화면의 주소를 다시 복사하거나 숫자를 직접 입력해 주세요")
    with get_conn() as conn:
        conn.execute("INSERT INTO cafe_boards (name, club_id, menu_id) VALUES (?, ?, ?)",
                     (name.strip(), ids[0], ids[1]))
    return _back("/cafe/settings", f"게시판을 등록했습니다 (카페 {ids[0]} / 게시판 {ids[1]})")


@router.post("/cafe/boards/{board_id}/delete")
def delete_board(board_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM cafe_boards WHERE id = ?", (board_id,))
    return _back("/cafe/settings")


# ---------- 양식 ----------
@router.post("/cafe/templates")
def add_template(name: str = Form(...), subject: str = Form(""), content: str = Form("")):
    if name.strip():
        with get_conn() as conn:
            conn.execute("INSERT INTO post_templates (name, subject, content) VALUES (?, ?, ?)",
                         (name.strip(), subject, content))
    return _back("/cafe/settings")


@router.post("/cafe/templates/{tpl_id}/delete")
def delete_template(tpl_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM post_templates WHERE id = ?", (tpl_id,))
    return _back("/cafe/settings")


# ---------- 예약 글 ----------
def _normalize_time(value: str):
    value = value.strip()
    if not value:
        return _now_fmt()
    try:
        datetime.strptime(value, FMT)
    except ValueError:
        return None
    return value


@router.post("/cafe/posts")
async def create_post(board_id: int = Form(...), subject: str = Form(...), content: str = Form(""),
                      scheduled_at: str = Form(""), public: str = Form(""),
                      images: List[UploadFile] = File(default=[])):
    with get_conn() as conn:
        board = conn.execute("SELECT id FROM cafe_boards WHERE id = ?", (board_id,)).fetchone()
    when = _normalize_time(scheduled_at)
    if board is None or not subject.strip():
        return _back("/cafe", "게시판과 제목을 확인해 주세요")
    if when is None:
        return _back("/cafe", "게시 시각 형식이 올바르지 않습니다")

    files = [f for f in images if f.filename]
    if len(files) > MAX_IMAGES:
        return _back("/cafe", f"사진은 최대 {MAX_IMAGES}장까지 올릴 수 있습니다")
    saved = []
    updir = Path(config.upload_dir())
    for f in files:
        ext = Path(f.filename).suffix.lower()
        data = await f.read()
        if ext not in ALLOWED_EXT:
            return _back("/cafe", "사진은 jpg, png, gif 파일만 올릴 수 있습니다")
        if len(data) > MAX_IMAGE_BYTES:
            return _back("/cafe", "사진 한 장은 10MB 이하여야 합니다")
        saved.append((uuid.uuid4().hex + ext, data))
    updir.mkdir(parents=True, exist_ok=True)
    for name, data in saved:
        (updir / name).write_bytes(data)

    with get_conn() as conn:
        conn.execute(
            "INSERT INTO cafe_posts (board_id, subject, content, images, public, scheduled_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (board_id, subject.strip(), content, json.dumps([n for n, _ in saved]),
             1 if public else 0, when, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
    return _back("/cafe", "예약했습니다")


def _get_post(post_id: int):
    with get_conn() as conn:
        post = conn.execute("SELECT * FROM cafe_posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        raise HTTPException(404, "글을 찾을 수 없습니다")
    return post


@router.get("/cafe/posts/{post_id}/edit")
def edit_post_page(request: Request, post_id: int):
    post = _get_post(post_id)
    if post["status"] not in ("pending", "failed"):
        return _back("/cafe", "이미 처리된 글은 수정할 수 없습니다")
    with get_conn() as conn:
        boards = conn.execute("SELECT * FROM cafe_boards ORDER BY id").fetchall()
    return templates.TemplateResponse(request, "cafe_post_edit.html", {"post": post, "boards": boards})


@router.post("/cafe/posts/{post_id}/edit")
def edit_post(post_id: int, board_id: int = Form(...), subject: str = Form(...), content: str = Form(""),
              scheduled_at: str = Form(""), public: str = Form("")):
    post = _get_post(post_id)
    when = _normalize_time(scheduled_at)
    if post["status"] not in ("pending", "failed") or when is None or not subject.strip():
        return _back("/cafe", "수정할 수 없습니다")
    with get_conn() as conn:
        conn.execute(
            "UPDATE cafe_posts SET board_id = ?, subject = ?, content = ?, scheduled_at = ?, public = ?, "
            "status = 'pending', error = '' WHERE id = ?",
            (board_id, subject.strip(), content, when, 1 if public else 0, post_id))
    return _back("/cafe", "수정했습니다")


@router.post("/cafe/posts/{post_id}/retry")
def retry_post(post_id: int):
    post = _get_post(post_id)
    if post["status"] == "failed":
        with get_conn() as conn:
            conn.execute("UPDATE cafe_posts SET status = 'pending', error = '', scheduled_at = ? WHERE id = ?",
                         (_now_fmt(), post_id))
    return _back("/cafe", "다시 시도합니다")


@router.post("/cafe/posts/{post_id}/delete")
def delete_post(post_id: int):
    post = _get_post(post_id)
    with get_conn() as conn:
        conn.execute("DELETE FROM cafe_posts WHERE id = ?", (post_id,))
    for name in json.loads(post["images"]):
        try:
            (Path(config.upload_dir()) / name).unlink()
        except OSError:
            pass
    return _back("/cafe")
