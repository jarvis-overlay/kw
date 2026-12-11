from datetime import datetime

from app.schedule.service import check_due


def add(client, title, when):
    return client.post("/schedule", data={"title": title, "remind_at": when})


def test_create_list_delete(client):
    r = add(client, "병원", "2030-01-01T15:00")
    assert "병원" in r.text and "2030-01-01 15:00" in r.text
    r = client.post("/schedule/1/delete")
    assert "병원" not in r.text


def test_invalid_input_ignored(client):
    add(client, "  ", "2030-01-01T15:00")
    r = add(client, "잘못", "not-a-date")
    assert "등록된 일정이 없습니다" in r.text


def test_check_due_sends_once(client):
    add(client, "지난일정", "2020-01-01T09:00")
    add(client, "먼미래", "2099-01-01T09:00")
    sent = []
    n = check_due(datetime(2026, 1, 1, 12, 0), sender=lambda t, b: sent.append((t, b)))
    assert n == 1 and sent == [("지난일정", "2020-01-01 09:00")]
    # 두 번째 실행에서는 다시 알리지 않는다
    assert check_due(datetime(2026, 1, 1, 12, 1), sender=lambda t, b: sent.append((t, b))) == 0
    assert len(sent) == 1


def test_failed_send_is_retried(client):
    add(client, "재시도", "2020-01-01T09:00")

    def boom(t, b):
        raise RuntimeError("network")

    assert check_due(datetime(2026, 1, 1), sender=boom) == 0
    ok = []
    assert check_due(datetime(2026, 1, 1), sender=lambda t, b: ok.append(t)) == 1
    assert ok == ["재시도"]


def test_subscribe_and_dry_run_test_push(client):
    bad = client.post("/push/subscribe", json={"endpoint": "x"})
    assert bad.status_code == 400
    sub = {"endpoint": "https://example.test/p/1", "keys": {"p256dh": "a", "auth": "b"}}
    assert client.post("/push/subscribe", json=sub).json() == {"ok": True}
    assert client.post("/push/subscribe", json=sub).json() == {"ok": True}  # 중복 등록 허용
    r = client.post("/push/test").json()
    assert r == {"sent": 0, "dry_run": True}


def test_service_worker_served(client):
    r = client.get("/sw.js")
    assert r.status_code == 200 and "push" in r.text


def test_edit_schedule_rearms(client):
    add(client, "원래", "2020-01-01T09:00")
    check_due(datetime(2026, 1, 1), sender=lambda t, b: None)
    assert "알림 완료" in client.get("/schedule").text
    r = client.post("/schedule/1/edit", data={"title": "바뀜", "remind_at": "2099-01-01T09:00",
                                              "repeat_rule": "none"})
    assert "바뀜" in r.text and "알림 완료" not in r.text


def test_edit_missing_schedule_404(client):
    assert client.get("/schedule/999/edit").status_code == 404


def test_repeat_daily_moves_to_next(client):
    client.post("/schedule", data={"title": "매일", "remind_at": "2026-01-01T09:00", "repeat_rule": "daily"})
    sent = []
    n = check_due(datetime(2026, 1, 3, 10, 0), sender=lambda t, b: sent.append(b))
    assert n == 1 and sent == ["2026-01-01 09:00"]
    page = client.get("/schedule").text
    assert "2026-01-04 09:00" in page and "알림 완료" not in page  # 밀린 날은 건너뜀


def test_next_time_rules():
    from app.schedule.service import next_time
    base = datetime(2026, 1, 31, 9, 0)
    assert next_time(base, "weekly", datetime(2026, 2, 1)) == datetime(2026, 2, 7, 9, 0)
    assert next_time(base, "monthly", datetime(2026, 2, 1)) == datetime(2026, 2, 28, 9, 0)  # 31일 → 말일
    assert next_time(base, "monthly", datetime(2026, 3, 1)) == datetime(2026, 3, 31, 9, 0)


def test_invalid_repeat_ignored(client):
    r = client.post("/schedule", data={"title": "x", "remind_at": "2030-01-01T09:00", "repeat_rule": "hourly"})
    assert "등록된 일정이 없습니다" in r.text
