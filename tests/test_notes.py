import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_create_and_list(client):
    r = client.post("/notes", data={"title": "장보기", "body": "우유"})
    assert r.status_code == 200  # 리다이렉트 후 목록
    assert "장보기" in r.text and "우유" in r.text


def test_empty_title_ignored(client):
    r = client.post("/notes", data={"title": "   ", "body": "x"})
    assert "메모가 없습니다" in r.text


def test_delete(client):
    client.post("/notes", data={"title": "지울것", "body": ""})
    r = client.post("/notes/1/delete")
    assert "지울것" not in r.text
