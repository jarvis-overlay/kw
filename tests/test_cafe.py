import json
import time
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.cafe import naver
from app.cafe.parse import parse_board_url
from app.cafe.service import process_due_posts, to_html
from app.core.db import get_conn
from app.main import app


# ---------- 주소 파서 ----------
@pytest.mark.parametrize("url,expected", [
    ("https://cafe.naver.com/f-e/cafes/12345678/menus/15", ("12345678", "15")),
    ("https://cafe.naver.com/ca-fe/cafes/222/menus/7?viewType=L", ("222", "7")),
    ("https://cafe.naver.com/mycafe?iframe_url=/ArticleList.nhn%3Fsearch.clubid%3D999%26search.menuid%3D3", ("999", "3")),
    ("https://cafe.naver.com/ArticleList.nhn?search.clubid=111&search.menuid=4", ("111", "4")),
    ("https://cafe.naver.com/mycafe", None),
    ("", None),
])
def test_parse_board_url(url, expected):
    assert parse_board_url(url) == expected


def test_to_html_escapes_and_breaks_lines():
    assert to_html("a<b>\nc") == "a&lt;b&gt;<br>c"


# ---------- 설정 화면 ----------
def add_board(client, name="중고", url="https://cafe.naver.com/f-e/cafes/100/menus/5"):
    return client.post("/cafe/boards", data={"name": name, "url": url})


def test_add_board_from_url(client):
    r = add_board(client)
    assert "카페 100 / 게시판 5" in r.text


def test_add_board_bad_url_and_manual_ids(client):
    r = client.post("/cafe/boards", data={"name": "x", "url": "https://cafe.naver.com/foo"})
    assert "찾지 못했습니다" in r.text
    r = client.post("/cafe/boards", data={"name": "수동", "club_id": "12", "menu_id": "34"})
    assert "카페 12 / 게시판 34" in r.text


# ---------- OAuth ----------
def test_login_redirects_with_state_cookie(client):
    r = client.get("/naver/login", follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith(naver.AUTH_URL) and "client_id=test-id" in loc and "auth_type" not in loc
    assert "naver_state" in r.headers["set-cookie"]
    r2 = client.get("/naver/login?reprompt=1", follow_redirects=False)
    assert "auth_type=reprompt" in r2.headers["location"]


def test_login_without_keys_shows_notice(client, monkeypatch):
    monkeypatch.setenv("NAVER_CLIENT_ID", "")
    r = client.get("/naver/login")
    assert "NAVER_CLIENT_ID" in r.text


def test_callback_rejects_bad_state(client):
    assert client.get("/naver/callback?code=abc&state=x").status_code == 400
    client.cookies.set("naver_state", "good")
    assert client.get("/naver/callback?code=abc&state=bad").status_code == 400


def test_callback_stores_token(client, monkeypatch):
    class Resp:
        status_code = 200
        def json(self):
            return {"access_token": "AT", "refresh_token": "RT", "expires_in": "3600"}
    calls = []
    monkeypatch.setattr(naver.requests, "post", lambda url, **kw: calls.append((url, kw)) or Resp())
    client.cookies.set("naver_state", "good")
    r = client.get("/naver/callback?code=abc&state=good")
    assert "연결되었습니다" in r.text and "연결됨" in r.text
    assert calls[0][0] == naver.TOKEN_URL and calls[0][1]["data"]["grant_type"] == "authorization_code"
    assert naver.get_access_token() == "AT"
    assert "연결 안 됨" in client.post("/naver/disconnect").text


def test_token_refresh_keeps_refresh_token(client, monkeypatch):
    naver._save_token({"access_token": "OLD", "refresh_token": "RT", "expires_in": 10}, now=time.time())

    class Resp:
        status_code = 200
        def json(self):
            return {"access_token": "NEW", "expires_in": "3600"}  # refresh_token 은 안 옴
    seen = {}
    monkeypatch.setattr(naver.requests, "post", lambda url, **kw: seen.update(kw) or Resp())
    assert naver.get_access_token() == "NEW"
    assert seen["data"]["grant_type"] == "refresh_token" and seen["data"]["refresh_token"] == "RT"
    with get_conn() as c:
        assert c.execute("SELECT refresh_token FROM naver_tokens").fetchone()[0] == "RT"


def test_no_token_raises(client):
    with pytest.raises(naver.NaverError):
        naver.get_access_token()


# ---------- 글쓰기 호출 ----------
def test_post_article_dry_run_never_calls_network(client, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("네트워크 호출 금지")
    monkeypatch.setattr(naver.requests, "post", boom)
    assert naver.post_article("1", "2", "제목", "본문", []) == naver.DRY_RUN_RESULT


def test_post_article_real_request_shape(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DRY_RUN", "0")
    naver._save_token({"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    img = tmp_path / "a.jpg"
    img.write_bytes(b"\xff\xd8\xff")

    class Resp:
        status_code = 200
        text = "ok"
        def json(self):
            return {"message": {"result": {"articleUrl": "https://cafe.naver.com/x/1"}}}
    seen = {}
    def fake_post(url, **kw):
        seen["url"], seen["kw"] = url, kw
        return Resp()
    monkeypatch.setattr(naver.requests, "post", fake_post)
    url = naver.post_article("100", "5", "한글 제목", '본문 "따옴표"', [img], public=False)
    assert url == "https://cafe.naver.com/x/1"
    assert seen["url"] == "https://openapi.naver.com/v1/cafe/100/menu/5/articles"
    assert seen["kw"]["headers"]["Authorization"] == "Bearer AT"
    parts = dict((k, v) for k, v in seen["kw"]["files"] if k != "image")
    assert parts["subject"][1] == "%ED%95%9C%EA%B8%80%20%EC%A0%9C%EB%AA%A9"
    assert "%22" not in parts["content"][1] and parts["openyn"][1] == "false"
    assert [k for k, _ in seen["kw"]["files"]].count("image") == 1
    # 사진은 본문 뒤에 놓이도록 <img src='#0' /> 가 본문 끝에 붙는다
    from urllib.parse import unquote
    body = unquote(parts["content"][1])
    assert body.startswith("본문 '따옴표'") and body.endswith("<img src='#0' />")


def test_post_article_places_all_images_after_text_in_order(client, monkeypatch, tmp_path):
    from urllib.parse import unquote
    monkeypatch.setenv("DRY_RUN", "0")
    naver._save_token({"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    imgs = []
    for i in range(3):
        p = tmp_path / f"{i}.jpg"
        p.write_bytes(b"\xff\xd8\xff")
        imgs.append(p)
    seen = {}

    class Resp:
        status_code = 200
        text = "ok"
        def json(self):
            return {"message": {"result": {"articleUrl": "u"}}}
    monkeypatch.setattr(naver.requests, "post", lambda url, **kw: seen.update(kw=kw) or Resp())
    naver.post_article("1", "2", "s", "글", imgs)
    body = unquote(dict((k, v) for k, v in seen["kw"]["files"] if k == "content")["content"][1])
    assert body.index("글") < body.index("#0") < body.index("#1") < body.index("#2")
    # 끄면 네이버 기본 동작(본문 그대로)
    monkeypatch.setenv("IMAGES_AFTER_TEXT", "0")
    naver.post_article("1", "2", "s", "글", imgs)
    body = unquote(dict((k, v) for k, v in seen["kw"]["files"] if k == "content")["content"][1])
    assert "<img" not in body



def test_post_article_http_error(client, monkeypatch):
    monkeypatch.setenv("DRY_RUN", "0")
    naver._save_token({"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})

    class Resp:
        status_code = 403
        text = "error 999"
    monkeypatch.setattr(naver.requests, "post", lambda *a, **k: Resp())
    with pytest.raises(naver.NaverError, match="403"):
        naver.post_article("1", "2", "s", "c", [])


# ---------- 예약 글 ----------
def make_post(client, **extra):
    add_board(client)
    data = {"board_id": "1", "subject": "판매합니다", "content": "줄1\n줄2", "scheduled_at": "2020-01-01T09:00", "public": "1"}
    data.update(extra)
    return client.post("/cafe/posts", data=data)


def test_create_post_with_images(client, tmp_path):
    r = client.post("/cafe/boards", data={"name": "b", "url": "https://cafe.naver.com/f-e/cafes/1/menus/2"})
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "사진글", "content": "x",
                                         "scheduled_at": "2030-01-01T09:00"},
                    files=[("images", ("a.jpg", b"\xff\xd8\xff", "image/jpeg")),
                           ("images", ("b.png", b"\x89PNG", "image/png"))])
    assert "예약했습니다" in r.text and "사진 2장" in r.text
    assert len(list((tmp_path / "uploads").iterdir())) == 2
    # 삭제하면 파일도 지운다
    client.post("/cafe/posts/1/delete")
    assert list((tmp_path / "uploads").iterdir()) == []


def test_reject_bad_image_and_too_many(client):
    add_board(client)
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s"},
                    files=[("images", ("a.exe", b"x", "application/octet-stream"))])
    assert "jpg, png, gif" in r.text
    many = [("images", (f"{i}.jpg", b"x", "image/jpeg")) for i in range(21)]
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s"}, files=many)
    assert "최대 20장" in r.text


def test_post_requires_board_and_subject(client):
    r = client.post("/cafe/posts", data={"board_id": "9", "subject": "s"})
    assert "확인해 주세요" in r.text


def test_process_due_posts_success_and_single_per_tick(client):
    make_post(client)
    client.post("/cafe/posts", data={"board_id": "1", "subject": "두번째", "scheduled_at": "2020-01-01T09:01"})
    sent, notes = [], []
    poster = lambda club, menu, subj, html, files, pub, head: sent.append((club, menu, subj, html, pub)) or "https://cafe.naver.com/x/9"
    assert process_due_posts(datetime(2026, 1, 1), poster, lambda t, b: notes.append(t)) == 1
    assert sent == [("100", "5", "판매합니다", "줄1<br>줄2", True)] and notes == ["카페 게시 완료"]
    assert process_due_posts(datetime(2026, 1, 1), poster, lambda t, b: None) == 1  # 다음 주기에 두 번째
    assert len(sent) == 2
    assert process_due_posts(datetime(2026, 1, 1), poster, lambda t, b: None) == 0


def test_future_post_not_sent(client):
    make_post(client, scheduled_at="2099-01-01T09:00")
    assert process_due_posts(datetime(2026, 1, 1), lambda *a: "u", lambda t, b: None) == 0


def test_failure_is_recorded_and_not_retried_automatically(client):
    make_post(client)
    def boom(*a):
        raise naver.NaverError("HTTP 403: error 999")
    assert process_due_posts(datetime(2026, 1, 1), boom, lambda t, b: None) == 1
    page = client.get("/cafe").text
    assert "실패" in page and "error 999" in page
    assert process_due_posts(datetime(2026, 1, 1), boom, lambda t, b: None) == 0  # 자동 재시도 없음
    r = client.post("/cafe/posts/1/retry")
    assert "예약됨" in r.text


def test_dry_run_status(client):
    make_post(client)
    process_due_posts(datetime(2026, 1, 1), naver.post_article, lambda t, b: None)
    assert "시험(미게시)" in client.get("/cafe").text


def test_edit_post(client):
    make_post(client, scheduled_at="2099-01-01T09:00")
    assert "판매합니다" in client.get("/cafe/posts/1/edit").text
    r = client.post("/cafe/posts/1/edit", data={"board_id": "1", "subject": "수정됨", "content": "c",
                                                "scheduled_at": "2099-02-02T10:00"})
    assert "수정됨" in r.text and "2099-02-02 10:00" in r.text


def test_cannot_edit_finished_post(client):
    make_post(client)
    process_due_posts(datetime(2026, 1, 1), lambda *a: "https://cafe.naver.com/x/1", lambda t, b: None)
    assert "수정할 수 없습니다" in client.get("/cafe/posts/1/edit").text


# ---------- 말머리·게시판 양식 ----------
def add_head(client, board=1, name="서울", head_id="3", prefix=""):
    data = {"name": name, "head_id": head_id}
    if prefix:
        data["prefix_title"] = "1"
    return client.post(f"/cafe/boards/{board}/heads", data=data)


def test_head_crud_and_validation(client):
    add_board(client)
    r = add_head(client)
    assert "서울" in r.text and "말머리를 추가했습니다" in r.text
    assert "확인해 주세요" in add_head(client, head_id="abc").text
    assert client.post("/cafe/heads/1/delete").status_code == 200
    assert client.post("/cafe/boards/99/heads", data={"name": "x", "head_id": "1"}).status_code == 404


def test_board_form_text_saved_and_exposed_to_page(client):
    client.post("/cafe/boards", data={"name": "장터", "url": "https://cafe.naver.com/f-e/cafes/1/menus/2",
                                      "form_text": "1. 판매지역:\n2. 가격:"})
    add_head(client)
    page = client.get("/cafe").text
    assert "BOARDS" in page and "\\ud310\\ub9e4\\uc9c0\\uc5ed" in page  # '판매지역' 이 JSON 에 들어감
    assert "말머리" in page
    r = client.post("/cafe/boards/1/form", data={"form_text": "새 양식"})
    assert "저장했습니다" in r.text


def test_post_with_head_sends_head_id_and_prefix(client):
    add_board(client)
    add_head(client, name="서울", head_id="7", prefix="1")
    client.post("/cafe/posts", data={"board_id": "1", "head": "1", "subject": "윈터테스트 판매",
                                     "scheduled_at": "2020-01-01T09:00", "public": "1"})
    assert "말머리 서울" in client.get("/cafe").text
    seen = []
    poster = lambda club, menu, subj, html, files, pub, head: seen.append((subj, head)) or "https://cafe.naver.com/x/1"
    process_due_posts(datetime(2026, 1, 1), poster, lambda t, b: None)
    assert seen == [("[서울] 윈터테스트 판매", "7")]


def test_head_without_prefix_keeps_subject(client):
    add_board(client)
    add_head(client, name="서울", head_id="7")
    client.post("/cafe/posts", data={"board_id": "1", "head": "1", "subject": "그대로",
                                     "scheduled_at": "2020-01-01T09:00"})
    seen = []
    process_due_posts(datetime(2026, 1, 1),
                      lambda c, m, s, h, f, p, hd: seen.append((s, hd)) or "u", lambda t, b: None)
    assert seen == [("그대로", "7")]


def test_prefix_not_duplicated_if_already_in_title(client):
    add_board(client)
    add_head(client, name="서울", head_id="7", prefix="1")
    client.post("/cafe/posts", data={"board_id": "1", "head": "1", "subject": "[서울] 이미 있음",
                                     "scheduled_at": "2020-01-01T09:00"})
    seen = []
    process_due_posts(datetime(2026, 1, 1), lambda c, m, s, h, f, p, hd: seen.append(s) or "u", lambda t, b: None)
    assert seen == ["[서울] 이미 있음"]


def test_head_from_other_board_is_ignored(client):
    add_board(client)
    client.post("/cafe/boards", data={"name": "다른", "url": "https://cafe.naver.com/f-e/cafes/9/menus/9"})
    add_head(client, board=2, name="부산", head_id="8")
    client.post("/cafe/posts", data={"board_id": "1", "head": "1", "subject": "s",
                                     "scheduled_at": "2020-01-01T09:00"})
    seen = []
    process_due_posts(datetime(2026, 1, 1), lambda c, m, s, h, f, p, hd: seen.append(hd) or "u", lambda t, b: None)
    assert seen == [""]


def test_real_request_includes_headid(client, monkeypatch):
    monkeypatch.setenv("DRY_RUN", "0")
    naver._save_token({"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})

    class Resp:
        status_code = 200
        def json(self):
            return {"message": {"result": {"articleUrl": "u"}}}
    seen = {}
    monkeypatch.setattr(naver.requests, "post", lambda url, **kw: seen.update(kw) or Resp())
    naver.post_article("1", "2", "s", "c", [], head_id="7")
    assert ("headid", (None, "7")) in seen["files"]
    seen.clear()
    naver.post_article("1", "2", "s", "c", [])
    assert not any(k == "headid" for k, _ in seen["files"])


def test_deleting_board_removes_heads(client):
    add_board(client)
    add_head(client)
    client.post("/cafe/boards/1/delete")
    with get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM board_heads").fetchone()[0] == 0


def test_edit_post_changes_head(client):
    add_board(client)
    add_head(client, name="서울", head_id="3")
    add_head(client, name="부산", head_id="4")
    client.post("/cafe/posts", data={"board_id": "1", "head": "1", "subject": "s",
                                     "scheduled_at": "2099-01-01T09:00"})
    page = client.get("/cafe/posts/1/edit").text
    assert "서울" in page and "부산" in page
    r = client.post("/cafe/posts/1/edit", data={"board_id": "1", "head": "2", "subject": "s",
                                                "scheduled_at": "2099-01-01T09:00"})
    assert "말머리 부산" in r.text


# ---------- 저장한 글 (내 템플릿) ----------
def test_saved_post_template_roundtrip(client):
    add_board(client)
    add_head(client, name="서울", head_id="3")
    r = client.post("/cafe/saved", data={"name": "헬멧 판매", "board_id": "1", "head": "1",
                                         "subject": "AGV 헬멧 판매", "content": "S사이즈"})
    assert r.json() == {"ok": True}
    page = client.get("/cafe").text
    assert "저장한 글 불러오기" in page and "헬멧 판매" in page and "SAVED" in page
    r = client.post("/cafe/saved/1/delete")
    assert "삭제했습니다" in r.text and "저장한 글이 없습니다" in r.text


def test_saved_post_validation(client):
    add_board(client)
    assert client.post("/cafe/saved", data={"name": "  ", "board_id": "1"}).status_code == 400
    assert client.post("/cafe/saved", data={"name": "x", "board_id": "99"}).status_code == 404


def test_deleting_board_removes_saved_posts(client):
    add_board(client)
    client.post("/cafe/saved", data={"name": "x", "board_id": "1", "subject": "s"})
    client.post("/cafe/boards/1/delete")
    with get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM saved_posts").fetchone()[0] == 0


def test_post_page_has_now_or_later_controls(client):
    add_board(client)
    page = client.get("/cafe").text
    assert "지금 올리기" in page and "예약하기" in page and 'name="scheduled_at"' in page


# ---------- 사진 (최소 장수·저장·최적화) ----------
def jpg(n=1):
    return [("images", (f"{i}.jpg", b"\xff\xd8\xff", "image/jpeg")) for i in range(n)]


def test_min_images_blocks_post(client, tmp_path):
    add_board(client)
    assert "최소 사진 수를 10장" in client.post("/cafe/boards/1/min_images", data={"min_images": "10"}).text
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s"}, files=jpg(3))
    assert "최소 10장 필요합니다 (지금 3장)" in r.text
    assert not (tmp_path / "uploads").exists() or list((tmp_path / "uploads").iterdir()) == []
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s"}, files=jpg(10))
    assert "바로 올리기를 요청했습니다" in r.text and "사진 10장" in r.text


def test_twenty_images_allowed(client):
    add_board(client)
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s"}, files=jpg(20))
    assert "사진 20장" in r.text


def test_large_image_is_downscaled(tmp_path, monkeypatch):
    import io
    from PIL import Image
    from app.cafe import images as imgs
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    big = Image.effect_noise((3000, 2500), 80).convert("RGB")
    buf = io.BytesIO()
    big.save(buf, "JPEG", quality=95)
    assert len(buf.getvalue()) > imgs.RESIZE_ABOVE
    name = imgs.store_uploads([("big.jpg", buf.getvalue())])[0]
    out = Image.open(tmp_path / name)
    assert max(out.size) <= imgs.MAX_SIDE


def test_corrupt_big_image_rejected(tmp_path, monkeypatch):
    from app.cafe import images as imgs
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    with pytest.raises(imgs.ImageError):
        imgs.store_uploads([("bad.jpg", b"x" * (imgs.RESIZE_ABOVE + 10))])


# ---------- 자동 게시 ----------
def save_template(client, n_images=2, **extra):
    add_board(client)
    data = {"name": "헬멧", "board_id": "1", "subject": "AGV 헬멧", "content": "S사이즈"}
    data.update(extra)
    r = client.post("/cafe/saved", data=data, files=jpg(n_images) or None)
    assert r.status_code == 200
    return r


def enable_auto(client, saved_id=1, every="1", time_="09:00", **extra):
    data = {"subject": "AGV 헬멧", "content": "S사이즈", "auto": "1", "every_days": every,
            "run_time": time_, "public": "1"}
    data.update(extra)
    return client.post(f"/cafe/saved/{saved_id}/update", data=data)


def test_saved_keeps_images_and_enable_auto(client, tmp_path):
    save_template(client, 3)
    page = client.get("/cafe").text
    assert "사진 3장" in page and "자동 꺼짐" in page
    r = enable_auto(client)
    assert "자동 게시 켜짐" in r.text and "자동 켜짐" in r.text and "1일마다 09:00" in r.text
    assert len(list((tmp_path / "uploads").iterdir())) == 3


def test_auto_post_generated_when_due_and_next_run_advances(client, tmp_path):
    from app.cafe.service import generate_auto_posts
    save_template(client, 2)
    enable_auto(client, every="2", time_="09:00")
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    assert generate_auto_posts(datetime(2026, 1, 1, 9, 5), lambda t, b: None) == 1
    page = client.get("/cafe").text
    assert "AGV 헬멧" in page and "2026-01-03 09:00" in page      # 다음 실행: 2일 뒤
    with get_conn() as c:
        row = c.execute("SELECT run_count, next_run FROM saved_posts").fetchone()
        post = c.execute("SELECT saved_id, images, status FROM cafe_posts").fetchone()
    assert row["run_count"] == 1 and post["saved_id"] == 1 and post["status"] == "pending"
    # 사진은 복사본이라 원본과 다른 파일이다 (2 원본 + 2 복사)
    assert len(list((tmp_path / "uploads").iterdir())) == 4
    # 게시 글을 지워도 저장한 글의 사진은 남는다
    client.post("/cafe/posts/1/delete")
    assert len(list((tmp_path / "uploads").iterdir())) == 2
    # 아직 시각 전이면 만들지 않는다
    assert generate_auto_posts(datetime(2026, 1, 1, 9, 6), lambda t, b: None) == 0


def test_auto_skips_missed_runs(client):
    from app.cafe.service import generate_auto_posts
    save_template(client, 1)
    enable_auto(client)
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    assert generate_auto_posts(datetime(2026, 1, 10, 12, 0), lambda t, b: None) == 1  # 밀린 9번을 한꺼번에 올리지 않음
    with get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM cafe_posts").fetchone()[0] == 1
        assert c.execute("SELECT next_run FROM saved_posts").fetchone()[0] == "2026-01-11T09:00"


def test_auto_waits_while_previous_post_pending(client):
    from app.cafe.service import generate_auto_posts
    save_template(client, 1)
    enable_auto(client)
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    assert generate_auto_posts(datetime(2026, 1, 1, 9, 5), lambda t, b: None) == 1
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    assert generate_auto_posts(datetime(2026, 1, 1, 9, 6), lambda t, b: None) == 0  # 이전 글이 아직 대기 중


def test_auto_failure_pauses_template(client):
    from app.cafe.service import generate_auto_posts
    save_template(client, 1)
    enable_auto(client)
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    generate_auto_posts(datetime(2026, 1, 1, 9, 5), lambda t, b: None)
    notes = []
    def boom(*a):
        raise naver.NaverError("HTTP 403: error 999")
    process_due_posts(datetime(2026, 1, 1, 9, 6), boom, lambda t, b: notes.append((t, b)))
    page = client.get("/cafe").text
    assert "자동 꺼짐" in page and "error 999" in page
    assert "자동 게시를 멈췄습니다" in notes[0][1]


def test_auto_pauses_when_board_deleted_images_missing(client, tmp_path):
    from app.cafe.service import generate_auto_posts
    save_template(client, 2)
    enable_auto(client)
    for f in (tmp_path / "uploads").iterdir():
        f.unlink()
    with get_conn() as c:
        c.execute("UPDATE saved_posts SET next_run = '2026-01-01T09:00'")
    notes = []
    assert generate_auto_posts(datetime(2026, 1, 1, 9, 5), lambda t, b: notes.append(t)) == 0
    assert "자동 꺼짐" in client.get("/cafe").text and notes == ["자동 게시를 멈췄습니다"]


def test_cannot_enable_auto_without_enough_images(client):
    save_template(client, 3)
    client.post("/cafe/boards/1/min_images", data={"min_images": "10"})
    r = enable_auto(client)
    assert "자동 게시를 켤 수 없습니다 (최소 10장, 지금 3장)" in r.text
    assert "자동 꺼짐" in r.text
    assert "사진이 부족합니다" in client.post("/cafe/saved/1/run").text


def test_replace_images_on_update(client, tmp_path):
    save_template(client, 2)
    client.post("/cafe/saved/1/update", data={"subject": "s", "content": "c", "every_days": "1", "run_time": "09:00"},
                files=jpg(5))
    assert "사진 5장" in client.get("/cafe").text
    assert len(list((tmp_path / "uploads").iterdir())) == 5   # 기존 2장은 지워짐


def test_update_validation(client):
    save_template(client, 1)
    assert "시각 형식" in client.post("/cafe/saved/1/update", data={"run_time": "25:99", "every_days": "1"}).text
    assert "1~60일" in client.post("/cafe/saved/1/update", data={"run_time": "09:00", "every_days": "0"}).text


def test_run_now_creates_pending_post(client):
    save_template(client, 1)
    r = client.post("/cafe/saved/1/run")
    assert "예약" in r.text
    with get_conn() as c:
        assert c.execute("SELECT status, saved_id FROM cafe_posts").fetchone()[:] == ("pending", 1)


def test_delete_saved_removes_images(client, tmp_path):
    save_template(client, 2)
    client.post("/cafe/saved/1/delete")
    assert list((tmp_path / "uploads").iterdir()) == []


def test_daily_cap_postpones(client, monkeypatch):
    monkeypatch.setenv("MAX_POSTS_PER_DAY", "1")
    make_post(client, scheduled_at="2026-01-01T09:00")
    client.post("/cafe/posts", data={"board_id": "1", "subject": "둘째", "scheduled_at": "2026-01-01T09:01"})
    ok = lambda *a: "https://cafe.naver.com/x/1"
    assert process_due_posts(datetime(2026, 1, 1, 10, 0), ok, lambda t, b: None) == 1
    assert process_due_posts(datetime(2026, 1, 1, 10, 1), ok, lambda t, b: None) == 0   # 상한
    assert process_due_posts(datetime(2026, 1, 2, 10, 0), ok, lambda t, b: None) == 1   # 다음 날


# ---------- 불러온 저장글의 사진 재사용 ----------
def test_post_from_loaded_saved_reuses_saved_images(client, tmp_path):
    save_template(client, 10)
    client.post("/cafe/boards/1/min_images", data={"min_images": "10"})
    # 새 사진 없이, 불러온 저장글(saved_id=1)로 올린다 → 저장된 사진 10장이 복사되어 붙는다
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "불러온 글", "saved_id": "1"})
    assert "바로 올리기를 요청했습니다" in r.text and "사진 10장" in r.text
    assert len(list((tmp_path / "uploads").iterdir())) == 20          # 원본 10 + 복사본 10
    client.post("/cafe/posts/1/delete")                                # 게시 글을 지워도 원본은 남는다
    assert len(list((tmp_path / "uploads").iterdir())) == 10


def test_new_files_override_saved_images(client):
    save_template(client, 10)
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s", "saved_id": "1"}, files=jpg(2))
    assert "사진 2장" in r.text


def test_loaded_saved_without_enough_images_blocked(client):
    save_template(client, 3)
    client.post("/cafe/boards/1/min_images", data={"min_images": "10"})
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s", "saved_id": "1"})
    assert "최소 10장 필요합니다 (지금 3장)" in r.text


def test_unknown_saved_id_means_no_images(client):
    add_board(client)
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "s", "saved_id": "999"})
    assert "바로 올리기를 요청했습니다" in r.text
    with get_conn() as c:
        assert c.execute("SELECT images FROM cafe_posts").fetchone()[0] == "[]"


def test_save_template_from_loaded_saved_copies_images(client, tmp_path):
    save_template(client, 4)
    r = client.post("/cafe/saved", data={"name": "복제", "board_id": "1", "subject": "s", "saved_id": "1"})
    assert r.json() == {"ok": True}
    assert client.get("/cafe").text.count("사진 4장") >= 2
    assert len(list((tmp_path / "uploads").iterdir())) == 8


# ---------- 바로 올리기 안내·목록 자동 갱신 ----------
def test_now_vs_scheduled_messages(client):
    add_board(client)
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "바로"})
    assert "바로 올리기를 요청했습니다" in r.text and "30초 안에" in r.text
    r = client.post("/cafe/posts", data={"board_id": "1", "subject": "예약", "scheduled_at": "2099-01-01T09:00"})
    assert "예약했습니다" in r.text and "바로 올리기를 요청했습니다" not in r.text.split("<h2")[0].split("banner")[-1]


def test_list_polls_only_when_pending(client):
    add_board(client)
    assert "pollList" not in client.get("/cafe").text            # 대기 글이 없으면 갱신 스크립트 없음
    client.post("/cafe/posts", data={"board_id": "1", "subject": "대기", "scheduled_at": "2099-01-01T09:00"})
    page = client.get("/cafe").text
    assert "pollList" in page and 'id="postlist"' in page


def test_run_saved_now_message(client):
    save_template(client, 1)
    assert "30초 안에 올라갑니다" in client.post("/cafe/saved/1/run").text


# ---------- 하루 상한은 실제로 올린 날 기준 ----------
def test_daily_cap_counts_actual_post_day_not_scheduled_day(client, monkeypatch):
    # 서버가 며칠 꺼져 있다 켜져 지난 날짜의 예약 글이 밀려 있어도 상한을 넘지 않는다
    monkeypatch.setenv("MAX_POSTS_PER_DAY", "2")
    make_post(client, scheduled_at="2026-01-01T09:00")
    for i in range(1, 4):
        client.post("/cafe/posts", data={"board_id": "1", "subject": f"밀린 글{i}",
                                         "scheduled_at": f"2026-01-01T09:0{i}"})
    ok = lambda *a: "https://cafe.naver.com/x/1"
    sent = [process_due_posts(datetime(2026, 1, 10, 10, i), ok, lambda t, b: None) for i in range(4)]
    assert sent == [1, 1, 0, 0]
    assert process_due_posts(datetime(2026, 1, 11, 10, 0), ok, lambda t, b: None) == 1


def test_daily_cap_counts_posts_from_before_upgrade(client, monkeypatch):
    # posted_at 이 비어 있는 기존 기록은 예약 날짜로 센다
    monkeypatch.setenv("MAX_POSTS_PER_DAY", "1")
    make_post(client, scheduled_at="2026-01-01T09:00")
    client.post("/cafe/posts", data={"board_id": "1", "subject": "둘째", "scheduled_at": "2026-01-01T09:01"})
    with get_conn() as c:
        c.execute("UPDATE cafe_posts SET status = 'posted', posted_at = '' WHERE id = 1")
    assert process_due_posts(datetime(2026, 1, 1, 10, 0), lambda *a: "u", lambda t, b: None) == 0


# ---------- 게시 중에 서버가 꺼진 글 ----------
def _leave_auto_post_in_posting(client):
    save_template(client, 1)
    enable_auto(client)
    client.post("/cafe/saved/1/run")
    with get_conn() as c:
        c.execute("UPDATE cafe_posts SET status = 'posting'")


def test_interrupted_post_becomes_failed_and_is_not_resent(client):
    from app.cafe.service import recover_interrupted_posts
    _leave_auto_post_in_posting(client)
    notes = []
    assert recover_interrupted_posts(lambda t, b: notes.append((t, b))) == 1
    with get_conn() as c:
        post = c.execute("SELECT status, error FROM cafe_posts").fetchone()
        assert c.execute("SELECT auto_enabled FROM saved_posts").fetchone()[0] == 0
    assert post["status"] == "failed" and "카페에서 확인" in post["error"]
    assert "자동 게시를 멈췄습니다" in notes[0][1]
    # 중복 게시를 막기 위해 자동으로 다시 올리지 않고, 사용자가 '다시 시도'할 때만 올린다
    ok = lambda *a: "u"
    assert process_due_posts(datetime(2099, 1, 1), ok, lambda t, b: None) == 0
    client.post("/cafe/posts/1/retry")
    assert process_due_posts(datetime(2099, 1, 1), ok, lambda t, b: None) == 1
    assert recover_interrupted_posts(lambda t, b: None) == 0


def test_server_start_recovers_interrupted_post(client, monkeypatch):
    _leave_auto_post_in_posting(client)
    with TestClient(app):          # 스케줄러를 끈 서버는 건드리지 않는다
        pass
    with get_conn() as c:
        assert c.execute("SELECT status FROM cafe_posts").fetchone()[0] == "posting"
    monkeypatch.delenv("DISABLE_SCHEDULER")
    with TestClient(app):
        pass
    with get_conn() as c:
        assert c.execute("SELECT status FROM cafe_posts").fetchone()[0] == "failed"
