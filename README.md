# Personal Hub

개인용 웹앱 (메모 · 스케줄 · 알림 · AI 프리셋 · 네이버 카페 자동 게시 예정).

## 기능
- [x] 메모 (추가/목록/삭제)
- [ ] 스케줄·알림
- [ ] AI 질문 프리셋
- [ ] 네이버 카페 자동 게시

## 실행 (Windows)
```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\uvicorn app.main:app --reload
```
브라우저에서 http://127.0.0.1:8000 접속.

## 시험
```
.venv\Scripts\python -m pytest
```
임시 SQLite만 사용하며 외부 서비스에 접속하지 않습니다.
