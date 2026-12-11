# Personal Hub (개인용 웹앱, 저장소 이름 kw)

> 새 세션은 **`HANDOFF.md`를 먼저 읽는다** (현재 상태·미검증 항목·다음 할 일).

## 1. 프로젝트 설명
개인용 웹앱. ① 메모·스케줄·알림·자주 쓰는 AI 질문 프리셋 관리, ② 네이버 카페 판매글(사진·양식)을
지정 시각에 자동 게시. 개인 1인 사용, 맥북 서버에서 자체 호스팅.

## 2. 실행 방법
- 가상환경: `python -m venv .venv` → `pip install -r requirements.txt`
- 로컬 실행: `.venv\Scripts\uvicorn app.main:app --reload` (http://127.0.0.1:8000)
- 기술 스택(확정): Python 3.11, FastAPI + Jinja2, SQLite, APScheduler, pywebpush, Pillow, 네이버 카페 **공식 API**(OAuth). Playwright(브라우저 자동화)는 쓰지 않음. 환경변수 표는 README 참고.

## 3. 시험·검사 명령
- `.venv\Scripts\python -m pytest` (임시 SQLite 사용, 현재 84개 통과)
- 안전 실행 규칙: 시험은 임시 SQLite 파일만 사용하고, 네이버 카페·AI API는 mock으로 대체한다.
  카페 게시 기능은 `DRY_RUN=1`이면 실제 게시 없이 로그만 남긴다. 개발·시험 중 기본값은 DRY_RUN=1.
- 카페 시험은 requests를 mock으로 대체한다. 실제 카페 게시/실제 AI 호출을 하는 시험은 없음. 필요하면 사용자 승인 후 수동 1회.

## 4. 금지 사항
- `.env`, 네이버 로그인 정보·세션 쿠키, API 키는 커밋 금지. 이름과 위치만 문서에 적는다(`.env.example` 사용).
- `data/`(SQLite, 업로드 사진, 브라우저 세션)는 `.gitignore` 처리.
- 운영 맥북(/Users/wook/...)에 AI가 직접 접속·명령 실행 금지. SSH는 사람이 인증하며,
  sudo가 필요한 작업은 스크립트 파일로 만들어 사용자가 실행한다.
- 맥북 프로젝트 경로는 홈 바로 아래(Desktop/Documents/Downloads 밑 금지, macOS TCC 문제).
- 네이버 약관·이용 제한을 지킨다(과도한 빈도 게시 금지, 소량·간격 두고 게시).
- VAPID 개인키는 `.env`에만 둔다(`scripts/gen_vapid.py`가 생성, 출력·커밋 금지). `DRY_RUN=0`일 때만 실제 푸시가 나간다.
- 네이버 토큰은 DB(`naver_tokens`)에 저장된다. Client Secret은 `.env`에만 둔다. 로그인 보호 없이 외부에 공개하지 않는다(배포 전 로그인 보호 필수).
- 실제 카페 게시(`DRY_RUN=0`)는 사용자가 지시했을 때만 켠다. AI가 임의로 실제 글을 올리지 않는다.
- 자동 게시(반복)는 하루 상한(`MAX_POSTS_PER_DAY`)·1건씩 처리·실패 시 정지 안전장치를 유지한다. 이 장치를 없애거나 완화하지 않는다.
- 그 외 별도로 건드리면 안 되는 파일: 없음(사용자 확인).

## 5. 영역 지도
- 메모: app/notes
- 스케줄(일정·주기 확인): app/schedule, 웹 푸시: app/notify, 서비스워커·스타일: app/static/, 화면 틀: app/templates/base.html
- AI 프리셋: app/ai_presets (사용할 AI: 확인 필요)
- 카페 자동 게시: app/cafe (parse=주소→ID, naver=OAuth·글쓰기 API, images=사진 저장·축소, service=예약·자동 게시 처리, router=화면)
- 공통(설정·DB·스케줄러): app/core
- 배포 스크립트: scripts/

## 6. 문서 규칙
- 기능 추가/변경 시 README의 기능 목록 갱신
- 환경변수 추가 시 `.env.example` + README 갱신
- 배포·서버 설정 변경 시 `scripts/DEPLOY.md` 갱신

## 7. 브랜치·배포 규칙
- 혼자 개발, main 직접 푸시 허용 (`.claude/dev-system.json` 참고). GitHub 저장소: https://github.com/jarvis-overlay/kw.git (origin, 기본 브랜치 main).
- 배포 대상: 자체 운영 맥북(pm2 + Cloudflare Tunnel). 기존 hion 서버와 같은 구조를 참고한다
  (main push → 90초 주기 자동 pull·build·재시작, 실패 시 롤백).
- 확인 필요: 이 프로젝트에 자동배포 적용 여부(또는 처음엔 수동), 도메인/하위 주소, 맥북 Python 설치 방식, 맥북 폴더 이름.
