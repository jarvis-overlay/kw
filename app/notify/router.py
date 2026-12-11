import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.core import config
from app.core.db import get_conn
from app.notify.push import send_to_all

router = APIRouter()
STATIC = Path(__file__).resolve().parent.parent / "static"


@router.get("/sw.js")
def service_worker():
    # 루트 경로에서 제공해야 사이트 전체를 범위로 가진다
    return FileResponse(STATIC / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


@router.get("/push/public-key")
def public_key():
    return {"key": config.vapid_public_key()}


@router.post("/push/subscribe")
async def subscribe(request: Request):
    data = await request.json()
    endpoint = data.get("endpoint")
    if not endpoint or "keys" not in data:
        raise HTTPException(400, "invalid subscription")
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO push_subscriptions (endpoint, data) VALUES (?, ?) "
            "ON CONFLICT(endpoint) DO UPDATE SET data = excluded.data",
            (endpoint, json.dumps(data)),
        )
    return {"ok": True}


@router.post("/push/test")
def push_test():
    sent = send_to_all("테스트 알림", "알림이 정상적으로 도착했습니다")
    return {"sent": sent, "dry_run": config.dry_run()}
