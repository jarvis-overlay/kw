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
3. 앱의 **카페 > 설정**에서 "네이버로 로그인·연결" → 게시판 주소를 붙여넣어 게시판 등록 → 게시판마다 **말머리**(이름+번호)와 **글 양식**(카페 글쓰기 화면의 양식 본문을 복사해 붙여넣기) 등록. 글을 쓸 때 게시판을 고르면 양식이 본문에 자동으로 채워집니다. 자주 쓰는 판매글은 글쓰기 화면의 "이 글 저장하기"로 저장해 두고 "저장한 글 불러오기"로 다시 씁니다. 게시 시점은 "지금 올리기" 또는 "예약하기"(시각 직접 선택 또는 빠른 버튼)로 정합니다.
4. **카페** 화면에서 글·사진·시각을 정해 예약. 기본값 `DRY_RUN=1`에서는 실제로 올리지 않고 "시험(미게시)"로만 표시됩니다. 실제 게시는 `.env`에서 `DRY_RUN=0`
- 한 번에 최대 1개씩(30초 간격) 올리고, 실패한 글은 자동 재시도하지 않습니다(중복 게시 방지). 사진은 게시판별 "최소 사진 수"를 설정에서 정하며 최대 20장(`MAX_IMAGES`), 큰 사진은 올리기 전에 자동으로 줄입니다. 사진은 본문 글 **뒤**에 차례로 놓입니다(`<img src='#N'>` 방식, `IMAGES_AFTER_TEXT=0`이면 네이버 기본인 글 위 배치).
- **자동 게시**: 글쓰기 화면에서 글과 사진을 채우고 "이 글 저장하기" → **카페 화면 아래 "자동 게시"** 카드에서 "자동 게시 켜기" + N일마다 + 시각을 정하면 계속 올라갑니다. 하루 최대 10개(`MAX_POSTS_PER_DAY`), 서버가 꺼져 있던 동안 밀린 횟수는 건너뛰고, 실패하면 그 글의 자동 게시는 멈추고 알림이 옵니다.
- 배포 시 개발자센터의 서비스 URL·Callback URL에 실제 도메인을 추가하고 `NAVER_REDIRECT_URI`를 맞춥니다.

## 환경변수 (.env)
| 이름 | 기본 | 설명 |
|---|---|---|
| `DRY_RUN` | 1 | 1이면 실제 푸시·카페 게시 없이 로그만. 실제 게시는 0 |
| `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET` | - | 네이버 개발자센터 값 (커밋 금지) |
| `NAVER_REDIRECT_URI` | `http://localhost:8000/naver/callback` | 개발자센터 Callback URL과 같아야 함 |
| `VAPID_*` | - | `scripts/gen_vapid.py`가 생성 |
| `MAX_IMAGES` | 20 | 글 하나의 사진 수 상한 |
| `MAX_POSTS_PER_DAY` | 10 | 하루 게시 상한 (자동 게시 안전장치) |
| `IMAGES_AFTER_TEXT` | 1 | 사진을 글 뒤에 배치. 0이면 네이버 기본(글 위) |
| `DB_PATH` / `UPLOAD_DIR` | `data/app.db` / `data/uploads` | 저장 위치 |

## 다른 PC에서 이어서 작업하기
`git clone` 후 위 "실행"을 따라 하고 `HANDOFF.md`를 먼저 읽습니다. `.env`와 `data/`(DB·네이버 연결·저장한 글·사진)는 git에 없으므로 새로 만들거나 `data/`를 USB 등으로 복사합니다(네이버 토큰이 들어 있어 GitHub·메신저 전송 금지).

## 시험
```
.venv\Scripts\python -m pytest
```
임시 SQLite만 사용하며 외부 서비스에 접속하지 않습니다.
