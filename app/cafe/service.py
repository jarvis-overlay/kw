import html
import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from app.cafe import images as imgs
from app.cafe import naver
from app.core.db import get_conn
from app.notify.push import send_to_all

log = logging.getLogger(__name__)
FMT = "%Y-%m-%dT%H:%M"


def max_posts_per_day() -> int:
    """하루 게시 상한 (자동 게시가 잘못 반복되는 사고를 막는 안전장치)."""
    return int(os.environ.get("MAX_POSTS_PER_DAY", "10"))


def to_html(text: str) -> str:
    """사용자가 쓴 일반 글을 카페 본문(HTML)으로 바꾼다."""
    return html.escape(text, quote=False).replace("\r\n", "\n").replace("\n", "<br>")


def _safe_notify(notifier, title: str, body: str) -> None:
    try:
        notifier(title, body)
    except Exception:
        log.exception("알림 전송 실패")


def _pause_auto(conn, saved_id: int) -> bool:
    """자동 게시로 만들어진 글이면 그 저장글의 자동 게시를 끈다."""
    if not saved_id:
        return False
    conn.execute("UPDATE saved_posts SET auto_enabled = 0 WHERE id = ? AND auto_enabled = 1", (saved_id,))
    return True


# ---------- 예약 글 처리 ----------
def recover_interrupted_posts(notifier: Optional[Callable[[str, str], object]] = None) -> int:
    """게시 중에 서버가 꺼져 'posting' 으로 남은 글을 '실패'로 바꾼다. 서버를 켤 때 한 번 부른다.

    카페에는 이미 올라갔을 수 있으므로 자동으로 다시 올리지 않는다.
    """
    notifier = notifier or send_to_all
    error = "게시 중에 서버가 꺼졌습니다. 이미 올라갔을 수 있으니 카페에서 확인한 뒤 다시 시도해 주세요"
    with get_conn() as conn:
        rows = conn.execute("SELECT id, subject, saved_id FROM cafe_posts WHERE status = 'posting'").fetchall()
        paused = []
        for row in rows:
            conn.execute("UPDATE cafe_posts SET status = 'failed', error = ? WHERE id = ?", (error, row["id"]))
            paused.append(_pause_auto(conn, row["saved_id"]))
    for row, stopped in zip(rows, paused):
        _safe_notify(notifier, "카페 게시 확인 필요",
                     row["subject"] + (" — 자동 게시를 멈췄습니다" if stopped else ""))
    return len(rows)


def process_due_posts(now: Optional[datetime] = None,
                      poster: Optional[Callable] = None,
                      notifier: Optional[Callable[[str, str], object]] = None) -> int:
    """시각이 된 예약 글을 한 번에 최대 1개 올린다 (연달아 올리는 것을 막기 위해).

    실패한 글은 자동으로 다시 시도하지 않는다 (중복 게시 방지). 화면에서 '다시 시도'를 누른다.
    자동 게시로 만들어진 글이 실패하면 그 자동 게시를 멈춘다.
    """
    now = now or datetime.now()
    poster = poster or naver.post_article
    notifier = notifier or send_to_all
    with get_conn() as conn:
        today = now.strftime("%Y-%m-%d")
        done_today = conn.execute(
            # 예약 날짜가 아니라 실제로 올린 날로 센다 (posted_at 이 없는 기존 기록만 예약 날짜)
            "SELECT COUNT(*) FROM cafe_posts WHERE status IN ('posted','posting') "
            "AND substr(COALESCE(NULLIF(posted_at, ''), scheduled_at), 1, 10) = ?",
            (today,)).fetchone()[0]
        if done_today >= max_posts_per_day():
            return 0  # 오늘 상한에 도달: 내일로 미룬다
        row = conn.execute(
            "SELECT p.*, b.club_id AS club_id, b.menu_id AS menu_id FROM cafe_posts p "
            "LEFT JOIN cafe_boards b ON b.id = p.board_id "
            "WHERE p.status = 'pending' AND p.scheduled_at <= ? ORDER BY p.scheduled_at LIMIT 1",
            (now.strftime(FMT),),
        ).fetchone()
        if row is None:
            return 0
        conn.execute("UPDATE cafe_posts SET status = 'posting', posted_at = ? WHERE id = ?",
                     (now.strftime(FMT), row["id"]))

    status, result, error = "posted", "", ""
    try:
        if row["club_id"] is None:
            raise naver.NaverError("등록된 게시판이 삭제되었습니다")
        files = [imgs.upload_dir() / n for n in json.loads(row["images"])]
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
        paused = status == "failed" and _pause_auto(conn, row["saved_id"])
    label = {"posted": "게시 완료", "dryrun": "시험 모드(올리지 않음)", "failed": "게시 실패"}[status]
    _safe_notify(notifier, f"카페 {label}", row["subject"] + (" — 자동 게시를 멈췄습니다" if paused else ""))
    return 1


# ---------- 저장한 글 → 자동 게시 ----------
def first_run(now: datetime, run_time: str) -> datetime:
    """다음에 오는 run_time(HH:MM) 시각. 오늘 그 시각이 아직 안 지났으면 오늘."""
    h, m = (int(x) for x in run_time.split(":"))
    cand = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return cand if cand > now else cand + timedelta(days=1)


def create_post_from_saved(saved, when: datetime) -> int:
    """저장한 글로 새 게시 글(예약)을 만든다. 사진은 복사해서 쓴다. 만든 글의 id를 돌려준다."""
    with get_conn() as conn:
        board = conn.execute("SELECT id FROM cafe_boards WHERE id = ?", (saved["board_id"],)).fetchone()
        if board is None:
            raise naver.NaverError("등록된 게시판이 삭제되었습니다")
        head = None
        if str(saved["head_pk"]).isdigit():
            head = conn.execute("SELECT * FROM board_heads WHERE id = ? AND board_id = ?",
                                (int(saved["head_pk"]), saved["board_id"])).fetchone()
    names = imgs.copy_images(json.loads(saved["images"]))
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO cafe_posts (board_id, subject, content, images, public, scheduled_at, created_at, "
            "head_id, head_name, head_prefix, saved_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (saved["board_id"], saved["subject"], saved["content"], json.dumps(names), saved["public"],
             when.strftime(FMT), datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             head["head_id"] if head else "", head["name"] if head else "",
             head["prefix_title"] if head else 0, saved["id"]),
        )
        return cur.lastrowid


def generate_auto_posts(now: Optional[datetime] = None,
                        notifier: Optional[Callable[[str, str], object]] = None) -> int:
    """시각이 된 자동 게시 설정마다 게시 글을 하나씩 만든다 (밀린 횟수는 건너뜀).

    앞서 만든 글이 아직 대기·게시 중이면 만들지 않는다. 만들 수 없으면 자동 게시를 멈추고 알린다.
    """
    now = now or datetime.now()
    notifier = notifier or send_to_all
    made = 0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM saved_posts WHERE auto_enabled = 1 AND next_run != '' AND next_run <= ?",
            (now.strftime(FMT),)).fetchall()
    for r in rows:
        with get_conn() as conn:
            busy = conn.execute(
                "SELECT 1 FROM cafe_posts WHERE saved_id = ? AND status IN ('pending','posting') LIMIT 1",
                (r["id"],)).fetchone()
        if busy:
            continue
        try:
            create_post_from_saved(r, now)
        except Exception as e:
            log.exception("자동 게시 글 생성 실패 (saved=%s)", r["id"])
            with get_conn() as conn:
                conn.execute("UPDATE saved_posts SET auto_enabled = 0 WHERE id = ?", (r["id"],))
            _safe_notify(notifier, "자동 게시를 멈췄습니다", f"{r['name']}: {str(e)[:100]}")
            continue
        nxt = datetime.strptime(r["next_run"], FMT) + timedelta(days=r["every_days"])
        while nxt <= now:
            nxt += timedelta(days=r["every_days"])
        with get_conn() as conn:
            conn.execute("UPDATE saved_posts SET next_run = ?, last_run = ?, run_count = run_count + 1 "
                         "WHERE id = ?", (nxt.strftime(FMT), now.strftime(FMT), r["id"]))
        made += 1
    return made
