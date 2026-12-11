import calendar
import logging
from datetime import datetime, timedelta
from typing import Callable, Optional

from app.core.db import get_conn
from app.notify.push import send_to_all

log = logging.getLogger(__name__)
FMT = "%Y-%m-%dT%H:%M"
REPEATS = {"none": "반복 없음", "daily": "매일", "weekly": "매주", "monthly": "매월"}


def _add_months(dt: datetime, n: int) -> datetime:
    y = dt.year + (dt.month - 1 + n) // 12
    m = (dt.month - 1 + n) % 12 + 1
    d = min(dt.day, calendar.monthrange(y, m)[1])
    return dt.replace(year=y, month=m, day=d)


def next_time(dt: datetime, repeat: str, now: datetime) -> datetime:
    """dt 이후 반복 주기에 맞는, now 보다 뒤인 가장 가까운 시각."""
    now = now.replace(second=0, microsecond=0)
    i = 0
    nxt = dt
    while nxt <= now:
        i += 1
        if repeat == "daily":
            nxt = dt + timedelta(days=i)
        elif repeat == "weekly":
            nxt = dt + timedelta(weeks=i)
        elif repeat == "monthly":
            nxt = _add_months(dt, i)
        else:
            raise ValueError(repeat)
    return nxt


def check_due(now: Optional[datetime] = None,
              sender: Optional[Callable[[str, str], object]] = None) -> int:
    """시각이 지났고 아직 알리지 않은 일정을 알린다.

    반복 일정은 다음 시각으로 옮기고, 한 번짜리는 처리 표시를 한다.
    """
    now = now or datetime.now()
    sender = sender or send_to_all
    done = 0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, remind_at, repeat_rule FROM schedules "
            "WHERE notified = 0 AND remind_at <= ?",
            (now.strftime(FMT),),
        ).fetchall()
        for r in rows:
            try:
                sender(r["title"], r["remind_at"].replace("T", " "))
            except Exception:
                log.exception("알림 전송 실패 (id=%s), 다음 주기에 재시도", r["id"])
                continue
            if r["repeat_rule"] in ("daily", "weekly", "monthly"):
                nxt = next_time(datetime.strptime(r["remind_at"], FMT), r["repeat_rule"], now)
                conn.execute("UPDATE schedules SET remind_at = ?, notified = 0 WHERE id = ?",
                             (nxt.strftime(FMT), r["id"]))
            else:
                conn.execute("UPDATE schedules SET notified = 1 WHERE id = ?", (r["id"],))
            done += 1
    return done
