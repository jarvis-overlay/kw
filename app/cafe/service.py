import html
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from app.cafe import naver
from app.core import config
from app.core.db import get_conn
from app.notify.push import send_to_all

log = logging.getLogger(__name__)
FMT = "%Y-%m-%dT%H:%M"


def to_html(text: str) -> str:
    """사용자가 쓴 일반 글을 카페 본문(HTML)으로 바꾼다."""
    return html.escape(text, quote=False).replace("\r\n", "\n").replace("\n", "<br>")


def process_due_posts(now: Optional[datetime] = None,
                      poster: Optional[Callable] = None,
                      notifier: Optional[Callable[[str, str], object]] = None) -> int:
    """시각이 된 예약 글을 한 번에 최대 1개 올린다 (연달아 올리는 것을 막기 위해).

    실패한 글은 자동으로 다시 시도하지 않는다 (중복 게시 방지). 화면에서 '다시 시도'를 누른다.
    """
    now = now or datetime.now()
    poster = poster or naver.post_article
    notifier = notifier or send_to_all
    with get_conn() as conn:
        row = conn.execute(
            "SELECT p.*, b.club_id AS club_id, b.menu_id AS menu_id FROM cafe_posts p "
            "LEFT JOIN cafe_boards b ON b.id = p.board_id "
            "WHERE p.status = 'pending' AND p.scheduled_at <= ? ORDER BY p.scheduled_at LIMIT 1",
            (now.strftime(FMT),),
        ).fetchone()
        if row is None:
            return 0
        conn.execute("UPDATE cafe_posts SET status = 'posting' WHERE id = ?", (row["id"],))

    status, result, error = "posted", "", ""
    try:
        if row["club_id"] is None:
            raise naver.NaverError("등록된 게시판이 삭제되었습니다")
        files = [Path(config.upload_dir()) / n for n in json.loads(row["images"])]
        subject = row["subject"]
        tag = f"[{row['head_name']}]"
        if row["head_prefix"] and row["head_name"] and not subject.startswith(tag):
            subject = f"{tag} {subject}"
        result = poster(row["club_id"], row["menu_id"], subject, to_html(row["content"]),
                        files, bool(row["public"]), row["head_id"])
        if result == naver.DRY_RUN_RESULT:
            status = "dryrun"
    except Exception as e:  # 네트워크·인증·파일 문제 모두 기록
        log.exception("카페 게시 실패 (id=%s)", row["id"])
        status, error = "failed", str(e)[:300]

    with get_conn() as conn:
        conn.execute("UPDATE cafe_posts SET status = ?, result_url = ?, error = ? WHERE id = ?",
                     (status, result if status != "failed" else "", error, row["id"]))
    try:
        label = {"posted": "게시 완료", "dryrun": "시험 모드(올리지 않음)", "failed": "게시 실패"}[status]
        notifier(f"카페 {label}", row["subject"])
    except Exception:
        log.exception("알림 전송 실패")
    return 1
