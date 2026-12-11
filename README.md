# Personal Hub

개인용 웹앱 (메모 · 스케줄 · 알림 · AI 프리셋 · 네이버 카페 자동 게시 예정).

## 기능
- [x] 메모 (추가·수정·삭제, 상단 고정, 검색)
- [x] 스케줄·알림 (일정 등록·수정·삭제, 매일/매주/매월 반복, 시각이 되면 웹 푸시)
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

## 알림(웹 푸시) 설정
1. `.venv\Scripts\python scripts/gen_vapid.py` → `.env`에 VAPID 키 생성(개인키는 출력되지 않음)
2. `.env`에서 `VAPID_SUBJECT`를 본인 메일로, 실제 알림을 보내려면 `DRY_RUN=0`으로 설정
3. 스케줄 화면에서 "이 기기에서 알림 켜기" → 허용 → "테스트 알림"
- 푸시는 HTTPS(또는 localhost)에서만 동작합니다. 일정 시각은 서버 PC의 로컬 시각 기준이며 30초마다 확인합니다.
- 갤럭시: 설치 후 앱 배터리를 "제한 없음"으로 두면 알림이 늦지 않습니다.

## 시험
```
.venv\Scripts\python -m pytest
```
임시 SQLite만 사용하며 외부 서비스에 접속하지 않습니다.
