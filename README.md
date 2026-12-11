# Personal Hub

개인용 웹앱 (메모 · 스케줄 · 알림 · AI 프리셋 · 네이버 카페 자동 게시 예정).

## 기능
- [x] 메모 (추가·수정·삭제, 상단 고정, 검색)
- [x] 스케줄·알림 (일정 등록·수정·삭제, 매일/매주/매월 반복, 시각이 되면 웹 푸시)
- [ ] AI 질문 프리셋
- [x] 네이버 카페 자동 게시 (게시판 주소 등록, 글 양식, 사진 첨부, 예약 게시, 실패 시 수동 재시도)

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

## 네이버 카페 자동 게시 설정
1. 네이버 개발자센터에서 앱 등록: 사용 API는 "네이버 로그인" + "카페", 서비스 URL `http://localhost:8000`, Callback URL `http://localhost:8000/naver/callback`
2. `.env`에 `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` 입력 (채팅·커밋 금지)
3. 앱의 **카페 > 설정**에서 "네이버로 로그인·연결" → 게시판 주소를 붙여넣어 게시판 등록 → 게시판마다 **말머리**(이름+번호)와 **글 양식**(카페 글쓰기 화면의 양식 본문을 복사해 붙여넣기) 등록. 글을 쓸 때 게시판을 고르면 양식이 본문에 자동으로 채워집니다.
4. **카페** 화면에서 글·사진·시각을 정해 예약. 기본값 `DRY_RUN=1`에서는 실제로 올리지 않고 "시험(미게시)"로만 표시됩니다. 실제 게시는 `.env`에서 `DRY_RUN=0`
- 한 번에 최대 1개씩(30초 간격) 올리고, 실패한 글은 자동 재시도하지 않습니다(중복 게시 방지). 사진은 최대 10장.
- 배포 시 개발자센터의 서비스 URL·Callback URL에 실제 도메인을 추가하고 `NAVER_REDIRECT_URI`를 맞춥니다.

## 시험
```
.venv\Scripts\python -m pytest
```
임시 SQLite만 사용하며 외부 서비스에 접속하지 않습니다.
