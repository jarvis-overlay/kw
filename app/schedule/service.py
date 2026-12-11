import logging
from datetime import datetime
from typing import Callable, Optional

from app.core.db import get_conn
from app.notify.push import send_to_all

log = logging.getLogger(__name__)
FMT = "%Y-%m-%dT%H:%M"


def check_due(now: Optional[datetime] = None,
              sender: Optional[Callable[[str, str], object]] = None) -> int:
    """시각이 지났고 아직 알리지 않은 일정을 알리고 처리 표시를 한다."""
    now = now or datetime.now()
    sender = sender or send_to_all
    done = 0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, remind_at FROM schedules WHERE notified = 0 AND remind_at <= ?",
            (now.strftime(FMT),),
        ).fetchall()
        for r in rows:
            try:
                sender(r["title"], r["remind_at"].replace("T", " "))
            except Exception:
                log.exception("알림 전송 실패 (id=%s), 다음 주기에 재시도", r["id"])
                continue
            conn.execute("UPDATE schedules SET notified = 1 WHERE id = ?", (r["id"],))
            done += 1
    return done
