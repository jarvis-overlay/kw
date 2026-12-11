"""네이버 로그인(OAuth)과 카페 글쓰기 API 호출.

실제 호출은 DRY_RUN=0 일 때만 한다. 토큰은 DB(naver_tokens)에 저장한다.
"""
import logging
import mimetypes
import time
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote, urlencode

import requests

from app.core import config
from app.core.db import get_conn

log = logging.getLogger(__name__)

AUTH_URL = "https://nid.naver.com/oauth2.0/authorize"
TOKEN_URL = "https://nid.naver.com/oauth2.0/token"
ARTICLE_URL = "https://openapi.naver.com/v1/cafe/{club}/menu/{menu}/articles"
DRY_RUN_RESULT = "DRY_RUN: 실제로 올리지 않음"


class NaverError(Exception):
    pass


def authorize_url(state: str, reprompt: bool = False) -> str:
    params = {
        "response_type": "code",
        "client_id": config.naver_client_id(),
        "redirect_uri": config.naver_redirect_uri(),
        "state": state,
    }
    if reprompt:
        params["auth_type"] = "reprompt"  # 선택 동의 항목(카페 글쓰기) 재동의
    return f"{AUTH_URL}?{urlencode(params)}"


def _token_request(params: dict) -> dict:
    params = {**params, "client_id": config.naver_client_id(),
              "client_secret": config.naver_client_secret()}
    r = requests.post(TOKEN_URL, data=params, timeout=15)
    try:
        data = r.json()
    except ValueError:
        raise NaverError(f"토큰 응답을 읽지 못했습니다 (HTTP {r.status_code})")
    if "access_token" not in data:
        raise NaverError(data.get("error_description") or data.get("error") or "토큰 발급 실패")
    return data


def _save_token(data: dict, old_refresh: str = "", now: Optional[float] = None) -> None:
    now = time.time() if now is None else now
    expires = now + int(data.get("expires_in") or 3600)
    refresh = data.get("refresh_token") or old_refresh
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO naver_tokens (id, access_token, refresh_token, expires_at) VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET access_token = excluded.access_token, "
            "refresh_token = excluded.refresh_token, expires_at = excluded.expires_at",
            (data["access_token"], refresh, expires),
        )


def exchange_code(code: str, state: str) -> None:
    data = _token_request({"grant_type": "authorization_code", "code": code, "state": state})
    _save_token(data)


def token_status() -> Optional[float]:
    """연결돼 있으면 접근 토큰 만료 시각(epoch), 아니면 None."""
    with get_conn() as conn:
        row = conn.execute("SELECT expires_at FROM naver_tokens WHERE id = 1").fetchone()
    return row["expires_at"] if row else None


def disconnect() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM naver_tokens WHERE id = 1")


def get_access_token(now: Optional[float] = None) -> str:
    now = time.time() if now is None else now
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM naver_tokens WHERE id = 1").fetchone()
    if row is None:
        raise NaverError("네이버 로그인이 필요합니다 (카페 설정에서 연결)")
    if row["expires_at"] - 300 > now:
        return row["access_token"]
    if not row["refresh_token"]:
        raise NaverError("토큰이 만료됐고 갱신 정보가 없습니다. 다시 로그인해 주세요")
    data = _token_request({"grant_type": "refresh_token", "refresh_token": row["refresh_token"]})
    _save_token(data, old_refresh=row["refresh_token"], now=now)
    return data["access_token"]


def post_article(club_id: str, menu_id: str, subject: str, content_html: str,
                 image_paths: List[Path], public: bool = True, head_id: str = "") -> str:
    """카페에 글을 올리고 글 주소를 돌려준다. DRY_RUN=1 이면 아무것도 보내지 않는다."""
    if config.dry_run():
        log.info("[DRY_RUN] cafe post: club=%s menu=%s head=%s subject=%s images=%d",
                 club_id, menu_id, head_id, subject, len(image_paths))
        return DRY_RUN_RESULT

    token = get_access_token()
    flag = "true" if public else "false"
    if image_paths and config.images_after_text():
        # 첨부 사진은 따로 위치를 정하지 않으면 본문 맨 위에 붙는다.
        # 본문 안에 <img src='#N' /> (N = 몇 번째 사진, 0부터)를 넣으면 그 자리에 놓인다 → 글 뒤에 차례로 둔다.
        content_html += "<br><br>" + "<br>".join(f"<img src='#{i}' />" for i in range(len(image_paths)))
    # 모든 필드를 multipart 로 보낸다. 제목·본문은 퍼센트 인코딩, 본문의 " 는 ' 로 바꾼다
    # (큰따옴표가 403/999 오류를 일으킨 사례가 보고됨)
    parts = [
        ("subject", (None, quote(subject))),
        ("content", (None, quote(content_html.replace('"', "'")))),
        ("openyn", (None, flag)),
        ("searchopen", (None, flag)),
    ]
    if head_id:
        parts.append(("headid", (None, str(head_id))))  # 말머리 (확인 필요: 실제 호출로 검증)
    handles = []
    try:
        for p in image_paths:
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            f = open(p, "rb")
            handles.append(f)
            parts.append(("image", (p.name, f, ctype)))
        r = requests.post(
            ARTICLE_URL.format(club=club_id, menu=menu_id),
            headers={"Authorization": f"Bearer {token}"},
            files=parts,
            timeout=120,
        )
    finally:
        for f in handles:
            f.close()
    if r.status_code != 200:
        raise NaverError(f"HTTP {r.status_code}: {r.text[:200]}")
    try:
        return r.json()["message"]["result"]["articleUrl"]
    except (ValueError, KeyError, TypeError):
        raise NaverError(f"응답에서 글 주소를 찾지 못했습니다: {r.text[:200]}")
