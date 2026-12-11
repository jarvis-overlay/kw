import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import List
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.cafe import images as imgs
from app.cafe import naver
from app.cafe.parse import parse_board_url
from app.cafe.service import FMT, create_post_from_saved, first_run, max_posts_per_day
from app.core import config
from app.core.db import get_conn

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

def _back(path: str, notice: str = "") -> RedirectResponse:
    url = path + (f"?notice={quote(notice)}" if notice else "")
    return RedirectResponse(url, status_code=303)


def _now_fmt() -> str:
    return datetime.now().strftime(FMT)


def _heads_by_board() -> dict:
    out: dict = {}
    with get_conn() as conn:
        for h in conn.execute("SELECT * FROM board_heads ORDER BY id"):
            out.setdefault(h["board_id"], []).append(dict(h))
    return out


# ---------- 화면 ----------
@router.get("/cafe")
def cafe_page(request: Request, notice: str = ""):
    with get_conn() as conn:
        boards = conn.execute("SELECT * FROM cafe_boards ORDER BY id").fetchall()
        posts = conn.execute(
            "SELECT p.*, b.name AS board_name FROM cafe_posts p "
            "LEFT JOIN cafe_boards b ON b.id = p.board_id "
            "ORDER BY (p.status IN ('pending','posting')) DESC, p.scheduled_at"
        ).fetchall()
    posts = [{**dict(p), "image_count": len(json.loads(p["images"]))} for p in posts]
    with get_conn() as conn:
        saved = [{**dict(r), "image_count": len(json.loads(r["images"]))} for r in conn.execute(
            "SELECT s.*, b.name AS board_name, b.min_images AS min_images FROM saved_posts s "
            "LEFT JOIN cafe_boards b ON b.id = s.board_id ORDER BY s.id DESC")]
    heads = _heads_by_board()
    boards_data = [{"id": b["id"], "name": b["name"], "form_text": b["form_text"],
                    "min_images": b["min_images"],
                    "heads": [{"id": h["id"], "name": h["name"]} for h in heads.get(b["id"], [])]}
                   for b in boards]
    return templates.TemplateResponse(request, "cafe.html", {
        "boards": boards, "boards_data": boards_data, "saved": saved, "posts": posts, "notice": notice,
        "dry_run": config.dry_run(), "connected": naver.token_status() is not None,
        "max_images": imgs.max_images(), "max_per_day": max_posts_per_day(),
        "has_pending": any(p["status"] in ("pending", "posting") for p in posts),
    })


@router.get("/cafe/settings")
def settings_page(request: Request, notice: str = ""):
    with get_conn() as conn:
        boards = conn.execute("SELECT * FROM cafe_boards ORDER BY id").fetchall()
    exp = naver.token_status()
    return templates.TemplateResponse(request, "cafe_settings.html", {
        "boards": boards, "heads": _heads_by_board(), "notice": notice, "dry_run": config.dry_run(),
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
def add_board(name: str = Form(...), url: str = Form(""), club_id: str = Form(""), menu_id: str = Form(""),
              form_text: str = Form("")):
    ids = parse_board_url(url) if url.strip() else None
    if ids is None and club_id.strip().isdigit() and menu_id.strip().isdigit():
        ids = (club_id.strip(), menu_id.strip())
    if not name.strip():
        return _back("/cafe/settings", "게시판 이름을 입력해 주세요")
    if ids is None:
        return _back("/cafe/settings", "주소에서 카페 ID·게시판 ID를 찾지 못했습니다. 게시판 화면의 주소를 다시 복사하거나 숫자를 직접 입력해 주세요")
    with get_conn() as conn:
        conn.execute("INSERT INTO cafe_boards (name, club_id, menu_id, form_text) VALUES (?, ?, ?, ?)",
                     (name.strip(), ids[0], ids[1], form_text))
    return _back("/cafe/settings", f"게시판을 등록했습니다 (카페 {ids[0]} / 게시판 {ids[1]})")


@router.post("/cafe/boards/{board_id}/delete")
def delete_board(board_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM cafe_boards WHERE id = ?", (board_id,))
        conn.execute("DELETE FROM board_heads WHERE board_id = ?", (board_id,))
        old = conn.execute("SELECT images FROM saved_posts WHERE board_id = ?", (board_id,)).fetchall()
        conn.execute("DELETE FROM saved_posts WHERE board_id = ?", (board_id,))
    for r in old:
        imgs.delete_images(json.loads(r["images"]))
    return _back("/cafe/settings")


@router.post("/cafe/boards/{board_id}/min_images")
def set_min_images(board_id: int, min_images: int = Form(0)):
    n = max(0, min(min_images, imgs.max_images()))
    with get_conn() as conn:
        conn.execute("UPDATE cafe_boards SET min_images = ? WHERE id = ?", (n, board_id))
    return _back("/cafe/settings", f"최소 사진 수를 {n}장으로 저장했습니다")


@router.post("/cafe/boards/{board_id}/form")
def save_board_form(board_id: int, form_text: str = Form("")):
    with get_conn() as conn:
        conn.execute("UPDATE cafe_boards SET form_text = ? WHERE id = ?", (form_text, board_id))
    return _back("/cafe/settings", "글 양식을 저장했습니다")


@router.post("/cafe/boards/{board_id}/heads")
def add_head(board_id: int, name: str = Form(...), head_id: str = Form(...), prefix_title: str = Form("")):
    if not name.strip() or not head_id.strip().isdigit():
        return _back("/cafe/settings", "말머리 이름과 번호(숫자)를 확인해 주세요")
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM cafe_boards WHERE id = ?", (board_id,)).fetchone() is None:
            raise HTTPException(404, "게시판을 찾을 수 없습니다")
        conn.execute("INSERT INTO board_heads (board_id, name, head_id, prefix_title) VALUES (?, ?, ?, ?)",
                     (board_id, name.strip(), head_id.strip(), 1 if prefix_title else 0))
    return _back("/cafe/settings", "말머리를 추가했습니다")


@router.post("/cafe/heads/{head_pk}/delete")
def delete_head(head_pk: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM board_heads WHERE id = ?", (head_pk,))
    return _back("/cafe/settings")


# ---------- 저장한 글 (내 템플릿 + 자동 게시) ----------
def _get_saved(saved_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM saved_posts WHERE id = ?", (saved_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "저장한 글을 찾을 수 없습니다")
    return row


@router.post("/cafe/saved")
async def save_post_template(name: str = Form(...), board_id: int = Form(...), head: str = Form(""),
                             subject: str = Form(""), content: str = Form(""), saved_id: str = Form(""),
                             images: List[UploadFile] = File(default=[])):
    if not name.strip():
        raise HTTPException(400, "이름을 입력해 주세요")
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM cafe_boards WHERE id = ?", (board_id,)).fetchone() is None:
            raise HTTPException(404, "게시판을 찾을 수 없습니다")
    files = [f for f in images if f.filename]
    if len(files) > imgs.max_images():
        raise HTTPException(400, f"사진은 최대 {imgs.max_images()}장까지 올릴 수 있습니다")
    reuse = [] if files else _saved_image_names(saved_id)
    try:
        names = imgs.copy_images(reuse) if reuse else imgs.store_uploads(
            [(f.filename, await f.read()) for f in files])
    except imgs.ImageError as e:
        raise HTTPException(400, str(e))
    with get_conn() as conn:
        conn.execute("INSERT INTO saved_posts (name, board_id, head_pk, subject, content, images) "
                     "VALUES (?, ?, ?, ?, ?, ?)",
                     (name.strip(), board_id, head.strip(), subject, content, json.dumps(names)))
    return {"ok": True}


@router.post("/cafe/saved/{saved_id}/update")
async def update_saved(saved_id: int, subject: str = Form(""), content: str = Form(""),
                       public: str = Form(""), auto: str = Form(""), every_days: int = Form(1),
                       run_time: str = Form("09:00"), images: List[UploadFile] = File(default=[])):
    old = _get_saved(saved_id)
    try:
        datetime.strptime(run_time, "%H:%M")
    except ValueError:
        return _back("/cafe", "자동 게시 시각 형식이 올바르지 않습니다")
    if not 1 <= every_days <= 60:
        return _back("/cafe", "간격은 1~60일로 입력해 주세요")
    files = [f for f in images if f.filename]
    if len(files) > imgs.max_images():
        return _back("/cafe", f"사진은 최대 {imgs.max_images()}장까지 올릴 수 있습니다")
    new_names = None
    if files:
        try:
            new_names = imgs.store_uploads([(f.filename, await f.read()) for f in files])
        except imgs.ImageError as e:
            return _back("/cafe", str(e))
    names = new_names if new_names is not None else json.loads(old["images"])
    need = _min_images(old["board_id"])
    if auto and len(names) < need:
        if new_names:
            imgs.delete_images(new_names)
        return _back("/cafe", f"사진이 부족해서 자동 게시를 켤 수 없습니다 (최소 {need}장, 지금 {len(names)}장)")

    if auto:
        changed = (not old["auto_enabled"] or old["run_time"] != run_time
                   or old["every_days"] != every_days or not old["next_run"])
        next_run = first_run(datetime.now(), run_time).strftime(FMT) if changed else old["next_run"]
    else:
        next_run = ""
    with get_conn() as conn:
        conn.execute(
            "UPDATE saved_posts SET subject = ?, content = ?, public = ?, images = ?, auto_enabled = ?, "
            "every_days = ?, run_time = ?, next_run = ? WHERE id = ?",
            (subject, content, 1 if public else 0, json.dumps(names), 1 if auto else 0,
             every_days, run_time, next_run, saved_id))
    if new_names is not None:
        imgs.delete_images(json.loads(old["images"]))
    msg = f"저장했습니다 — 자동 게시 켜짐, 다음 실행 {next_run.replace('T', ' ')}" if auto else "저장했습니다"
    return _back("/cafe", msg)


@router.post("/cafe/saved/{saved_id}/run")
def run_saved_now(saved_id: int):
    saved = _get_saved(saved_id)
    need = _min_images(saved["board_id"])
    have = len(json.loads(saved["images"]))
    if have < need:
        return _back("/cafe", f"사진이 부족합니다 (최소 {need}장, 지금 {have}장)")
    try:
        create_post_from_saved(saved, datetime.now())
    except Exception as e:
        return _back("/cafe", f"올리지 못했습니다: {e}")
    return _back("/cafe", "지금 한 번 올리기를 요청했습니다 — 30초 안에 올라갑니다. 아래 목록에서 결과를 확인하세요")


@router.post("/cafe/saved/{saved_id}/delete")
def delete_saved(saved_id: int):
    saved = _get_saved(saved_id)
    with get_conn() as conn:
        conn.execute("DELETE FROM saved_posts WHERE id = ?", (saved_id,))
    imgs.delete_images(json.loads(saved["images"]))
    return _back("/cafe", "저장한 글을 삭제했습니다")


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
                      scheduled_at: str = Form(""), public: str = Form(""), head: str = Form(""),
                      saved_id: str = Form(""), images: List[UploadFile] = File(default=[])):
    with get_conn() as conn:
        board = conn.execute("SELECT id FROM cafe_boards WHERE id = ?", (board_id,)).fetchone()
    when = _normalize_time(scheduled_at)
    if board is None or not subject.strip():
        return _back("/cafe", "게시판과 제목을 확인해 주세요")
    if when is None:
        return _back("/cafe", "게시 시각 형식이 올바르지 않습니다")

    files = [f for f in images if f.filename]
    # 새로 고른 사진이 없으면, 불러온 저장글의 저장된 사진을 쓴다
    reuse = [] if files else _saved_image_names(saved_id)
    have = len(files) or len(reuse)
    min_needed = _min_images(board_id)
    if have > imgs.max_images():
        return _back("/cafe", f"사진은 최대 {imgs.max_images()}장까지 올릴 수 있습니다")
    if have < min_needed:
        return _back("/cafe", f"이 게시판은 사진이 최소 {min_needed}장 필요합니다 (지금 {have}장)")
    try:
        names = imgs.copy_images(reuse) if reuse else imgs.store_uploads(
            [(f.filename, await f.read()) for f in files])
    except imgs.ImageError as e:
        return _back("/cafe", str(e))

    h = _find_head(board_id, head)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO cafe_posts (board_id, subject, content, images, public, scheduled_at, created_at, "
            "head_id, head_name, head_prefix) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (board_id, subject.strip(), content, json.dumps(names),
             1 if public else 0, when, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             h["head_id"], h["name"], h["prefix_title"]),
        )
    if not scheduled_at.strip():
        return _back("/cafe", "바로 올리기를 요청했습니다 — 30초 안에 올라갑니다. 아래 목록에서 결과를 확인하세요")
    return _back("/cafe", "예약했습니다")


def _saved_image_names(saved_id: str) -> list:
    """불러온 저장글(saved_id)의 사진 파일 이름들. 없으면 빈 목록."""
    if not saved_id.strip().isdigit():
        return []
    with get_conn() as conn:
        row = conn.execute("SELECT images FROM saved_posts WHERE id = ?", (int(saved_id),)).fetchone()
    return json.loads(row["images"]) if row else []


def _min_images(board_id: int) -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT min_images FROM cafe_boards WHERE id = ?", (board_id,)).fetchone()
    return row["min_images"] if row else 0


def _find_head(board_id: int, head: str):
    """선택한 말머리(우리 DB의 번호)를 찾는다. 없으면 빈 말머리."""
    empty = {"head_id": "", "name": "", "prefix_title": 0}
    if not head.strip().isdigit():
        return empty
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM board_heads WHERE id = ? AND board_id = ?",
                           (int(head), board_id)).fetchone()
    return dict(row) if row else empty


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
    heads = _heads_by_board().get(post["board_id"], [])
    return templates.TemplateResponse(request, "cafe_post_edit.html",
                                      {"post": post, "boards": boards, "heads": heads})


@router.post("/cafe/posts/{post_id}/edit")
def edit_post(post_id: int, board_id: int = Form(...), subject: str = Form(...), content: str = Form(""),
              scheduled_at: str = Form(""), public: str = Form(""), head: str = Form("")):
    post = _get_post(post_id)
    when = _normalize_time(scheduled_at)
    if post["status"] not in ("pending", "failed") or when is None or not subject.strip():
        return _back("/cafe", "수정할 수 없습니다")
    h = _find_head(board_id, head)
    with get_conn() as conn:
        conn.execute(
            "UPDATE cafe_posts SET board_id = ?, subject = ?, content = ?, scheduled_at = ?, public = ?, "
            "head_id = ?, head_name = ?, head_prefix = ?, status = 'pending', error = '' WHERE id = ?",
            (board_id, subject.strip(), content, when, 1 if public else 0,
             h["head_id"], h["name"], h["prefix_title"], post_id))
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
    imgs.delete_images(json.loads(post["images"]))
    return _back("/cafe")
