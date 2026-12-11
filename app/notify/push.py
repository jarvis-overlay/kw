import json
import logging

from app.core import config
from app.core.db import get_conn

log = logging.getLogger(__name__)


def send_to_all(title: str, body: str = "") -> int:
    """등록된 모든 기기에 웹 푸시를 보낸다. 보낸 기기 수를 돌려준다.

    DRY_RUN=1 이면 실제 전송 없이 로그만 남긴다.
    """
    if config.dry_run():
        log.info("[DRY_RUN] push: %s / %s", title, body)
        return 0
    if not config.vapid_private_key():
        log.warning("VAPID_PRIVATE_KEY 가 없어 푸시를 보내지 못했다")
        return 0

    from pywebpush import WebPushException, webpush

    with get_conn() as conn:
        subs = conn.execute("SELECT id, data FROM push_subscriptions").fetchall()
        sent = 0
        for sub in subs:
            try:
                webpush(
                    subscription_info=json.loads(sub["data"]),
                    data=json.dumps({"title": title, "body": body}, ensure_ascii=False),
                    vapid_private_key=config.vapid_private_key(),
                    vapid_claims={"sub": config.vapid_subject()},
                )
                sent += 1
            except WebPushException as e:
                status = getattr(e.response, "status_code", None)
                if status in (404, 410):  # 만료된 구독 정리
                    conn.execute("DELETE FROM push_subscriptions WHERE id = ?", (sub["id"],))
                else:
                    log.warning("푸시 실패: %s", e)
        return sent
