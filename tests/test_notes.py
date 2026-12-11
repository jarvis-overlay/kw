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


def test_edit_note(client):
    client.post("/notes", data={"title": "옛제목", "body": "옛내용"})
    page = client.get("/notes/1/edit")
    assert "옛제목" in page.text
    r = client.post("/notes/1/edit", data={"title": "새제목", "body": "새내용"})
    assert "새제목" in r.text and "옛제목" not in r.text


def test_edit_missing_note_404(client):
    assert client.get("/notes/999/edit").status_code == 404
    assert client.post("/notes/999/edit", data={"title": "x"}).status_code == 404


def test_pin_orders_first(client):
    client.post("/notes", data={"title": "AAA", "body": ""})
    client.post("/notes", data={"title": "BBB", "body": ""})
    r = client.get("/")
    assert r.text.index("BBB") < r.text.index("AAA")  # 최신순
    r = client.post("/notes/1/pin")
    assert r.text.index("AAA") < r.text.index("BBB") and "고정 해제" in r.text


def test_search(client):
    client.post("/notes", data={"title": "장보기", "body": "우유"})
    client.post("/notes", data={"title": "회의", "body": "자료"})
    r = client.get("/", params={"q": "우유"})
    assert "장보기" in r.text and "회의" not in r.text
    assert "검색 결과가 없습니다" in client.get("/", params={"q": "없는말"}).text
