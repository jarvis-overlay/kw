# HANDOFF

**마지막 업데이트**: 2026-12-12 — 네이버 카페 자동 게시(사진 10장+·저장글 반복 게시)까지 구현, 실제 1회 게시 성공. 사진 위치(글 뒤) 수정은 **실제 카페에서 미검증**. 맥북 배포·로그인 보호는 **아직 안 함**.
**브랜치/PR**: `main` 직접 푸시(혼자 개발, `.claude/dev-system.json`). PR 없음. 최신 커밋 `ec0c8da`. 저장소 https://github.com/jarvis-overlay/kw.git

> 이 파일은 "다음 세션은 이 대화를 못 본다"는 전제로 쓴다. 사용자는 한국어로 소통한다(항상 한국어로 답할 것).

## 한눈에 보는 현재 상태
- 앱 이름 Personal Hub. 메모 / 스케줄·웹푸시 / 네이버 카페 자동 게시가 동작한다. **AI 프리셋은 미구현**(사용할 AI·API 키 미정).
- 시험: `.venv\Scripts\python -m pytest -q` → **84개 통과** (임시 SQLite, 네이버·AI는 mock).
- 이 PC(Windows, `C:\Users\user\Desktop\py\wook`)에서 `uvicorn app.main:app --host 127.0.0.1 --port 8000`로 돌리고 있다. **이 PC의 서버가 켜져 있는 동안만 자동 게시가 돈다.** 맥북에는 아무것도 배포되지 않았다.
- 사용자 `.env`는 `DRY_RUN=0` → **실제 카페에 게시되는 상태**. 서버 시작 시 대기 글이 없는지 확인할 것.

## 이번 세션 작업 요약 (2026-12-12 기준 마지막 세션)
시간순 커밋 (모두 push 완료):
- `475a295` FastAPI 메모 앱 골격·프로젝트 설정 / `bcab23c` 스케줄·웹푸시 / `034d2a1` 모바일 우선 UI 재디자인, 메모 수정·고정·검색, 스케줄 반복
- `34c6a38` 네이버 카페 자동 게시(OAuth, 게시판 등록, 예약 게시) / `d8d627a` 말머리·게시판별 양식 / `09d3961` 중복 양식 제거
- `d51ea94` 저장한 글(템플릿) + "지금 올리기/예약하기"
- `b43d7c2` **저장글 자동 게시**(N일마다 HH:MM), 게시판별 최소 사진 수, 사진 최대 20장(`MAX_IMAGES`), 큰 사진 자동 축소(`app/cafe/images.py`)
- `704faed` 저장글을 불러오면 저장된 사진도 함께 올라가게 수정 (브라우저는 파일 입력칸을 프로그램이 못 채움 → 폼에 `saved_id` hidden으로 서버가 저장 사진 복사)
- `ddb4eae` "바로 올리기" 안내문 수정(30초 안에 처리), 처리 중이면 목록 5초마다 자동 갱신
- `ec0c8da` 사진을 **본문 글 뒤**에 놓기 (본문 끝에 `<img src='#0' />`… 추가, `IMAGES_AFTER_TEXT=0`이면 이전 동작)
- (이 인수인계 커밋) `CLAUDE.md`·README·`.env.example` 정리, 이 파일 추가

**확인한 것 (실제로 본 것)**
- 시험 84개 통과. 임시 서버(포트 8001, 임시 DB, `DISABLE_SCHEDULER=1` 또는 `DRY_RUN=1`)에서 저장·자동 게시 켜기·저장글 불러와 올리기·목록 자동 갱신을 브라우저로 확인.
- **실제 네이버 카페에 사진 10장 포함 글 1건 게시 성공**(cafe_posts id 4, 상태 posted, `https://cafe.naver.com/joonggonara/1139483504`). 사진 10장에서 403/999 오류는 나지 않음. 말머리 없는 게시판("오토바이 용품")이었다.

**확인하지 못한 것 (다음 사람이 "끝난 일"로 착각하면 안 됨)**
1. **사진이 글 뒤에 놓이는지 — 미검증.** 첫 실제 게시에서는 사진이 글 위에 붙었다(네이버 기본 동작). `ec0c8da`의 `<img src='#N' />` 방식은 공식 문서가 아니라 제3자 사례 기억에 근거한다(developers.naver.com 문서는 접근이 막혀 읽지 못함). 안 되면 사진이 깨진 그림으로 나오거나 여전히 위에 붙을 수 있다. 사용자가 실제로 올려 보고 결과를 알려주기로 했다. 대안: 안 먹히면 `IMAGES_AFTER_TEXT=0`으로 되돌린 뒤 다른 방법(본문에 사진 URL 삽입은 불가 → 브라우저 자동화 등) 검토.
2. 말머리(`headid`) 전송 — 미검증(말머리가 있는 게시판 "안전장비.물건팝니다" 실제 게시 안 해 봄).
3. **자동 게시(반복)를 실제로 켜서 돌려 본 적 없음.** 시험 코드와 임시 서버 모의로만 확인. 켜기 전 "지금 한 번 올리기"로 정상 확인 권장.
4. 웹푸시(폰 알림) 미검증 — `VAPID_*`가 비어 있다(`scripts/gen_vapid.py` 미실행). 게시 성공/실패 알림이 지금은 안 간다(로그에 "푸시 키가 없어…").
5. 맥북 배포 전체, 로그인 보호, PWA 설치(manifest) — 미구현.
6. 사진 20장·큰 용량 사진에서의 실제 네이버 응답 — 10장만 성공 확인.

## 직전 세션
- 해당 없음 (이 파일은 이번 세션에 처음 작성). 이전 대화 맥락은 위 커밋 목록으로 갈음.

## 다음 세션 최우선 할 일
1. **사진 위치 결과 확인**: 사용자가 실제 올려 본 결과(글 위/아래, 깨진 그림 여부)를 묻고 필요하면 `app/cafe/naver.py`의 `post_article`(사진 `<img src='#N'>` 추가 부분)을 고친다. 실제 게시는 사용자가 지시할 때만(CLAUDE.md §4).
2. **로그인 보호 만들기** — 맥북·외부 공개 전 **필수**. 앱에 네이버 토큰(`naver_tokens` 테이블)과 게시 권한이 있어 누구나 접속하면 글을 올릴 수 있다. 관련: `app/main.py`(미들웨어/세션), 모든 라우터 보호, 시험 추가. 방식(비밀번호 1개+세션 쿠키 등)은 사용자와 정한다.
3. **맥북 배포**: pm2 + Cloudflare Tunnel, 프로젝트는 `/Users/wook/` 바로 아래(Desktop/Documents/Downloads 밑 금지). main push→90초 주기 자동 pull·재시작(hion 서버 구조 참고). **AI는 맥북에 직접 접속하지 않는다** — SSH는 사람이, sudo 작업은 스크립트 파일(`scripts/`)로 만들어 사용자가 실행. `scripts/DEPLOY.md` 작성. 결정 필요: 자동배포 여부, 도메인/하위 주소, 맥북 Python 설치 방식, 폴더 이름. 배포 시 네이버 개발자센터의 서비스 URL·Callback URL에 실제 도메인 추가 + `NAVER_REDIRECT_URI` 설정.
4. 게시판 양식 자동 가져오기(양식이 가끔 바뀜): A=Playwright로 사용자 로그인 프로필 재사용해 확인·바뀌면 게시 보류+알림 / B=수동 붙여넣기(현재). 사용자가 아직 A/B를 고르지 않았다. 실제 게시가 안정된 뒤 제안.
5. 폰 알림: `.venv\Scripts\python scripts/gen_vapid.py` 실행 후 서버 재시작, 스케줄 화면에서 "이 기기에서 알림 켜기". PWA 설치 설정(manifest 등).
6. AI 질문 프리셋(`app/ai_presets` 미생성): 사용할 AI·API 키 방식을 먼저 사용자와 정한다.

## 백로그
- [ ] 자동 게시 첫 실제 가동 검증(켜기 전 "지금 한 번 올리기" 확인, 중복 게시·카페 규칙 간격 주의)
- [ ] 말머리 있는 게시판 실제 게시 검증(`headid`)
- [ ] 메모 태그/체크리스트, 스케줄 사전 알림, 달력 보기(선택 기능)
- [ ] `CLAUDE.md`의 `(확인 필요)` 정리: AI 프리셋 사용 AI, 배포 여부·도메인·맥북 Python·폴더
- [ ] 게시 결과 알림 외에 일일 게시 상한 도달 시 알림 여부 검토

## 알려진 이슈
- 첫 실제 게시는 사진이 글 위에 붙었다(→ `ec0c8da`로 수정 시도, 미검증). 해당 글은 사용자가 카페에서 직접 지우기로 함(앱은 카페 글을 못 지움).
- Naver 카페 글쓰기는 "카페 글쓰기" 동의항목(선택)이 필요하다(`auth_type=reprompt`). 사진 여러 장에서 403/999 보고 사례가 있다(27장 사례, 이번엔 10장 성공).
- 네이버 로그인은 반드시 `http://localhost:8000`으로 접속(`127.0.0.1`이면 콜백/쿠키 불일치). 개발자센터에 서비스 URL `http://localhost:8000`, Callback `http://localhost:8000/naver/callback` 등록 필요.
- Windows에서 `curl`로 한글 인자를 보내면 깨진다 → 시험 데이터는 Python `requests`로 넣을 것.
- 개발 서버를 백그라운드로 종료하면 "exit code 127 failed" 알림이 뜨는데 정상이다.
- `.env` 변경은 서버 재시작 후 적용.

## 환경 정보
- **다른 PC에서 이어갈 때**: `git clone https://github.com/jarvis-overlay/kw.git` → `python -m venv .venv` → `.venv\Scripts\pip install -r requirements.txt` → `copy .env.example .env` 후 값 입력 → `.venv\Scripts\python -m pytest -q`.
  **git에 없는 것**: `.env`(네이버 Client ID/Secret, `DRY_RUN`, VAPID), `data/`(SQLite DB: **네이버 로그인 토큰**·등록 게시판·말머리·양식·저장글·예약 글, 업로드 사진). 새 PC에서는 네이버 재연결·게시판 재등록·저장글 재저장이 필요하거나 `data/`를 USB로 복사(토큰 포함이므로 GitHub·메신저 전송 금지).
- 이 PC의 `data/app.db` 상태(참고): `naver_tokens` 1행(연결됨), cafe_posts 4건(dryrun 3 + posted 1), 저장글/게시판 등록 있음. `.env`에 `DRY_RUN=0`, 네이버 키 설정됨, VAPID 비어 있음.
- 서버: 포트 8000(운영 시험용), 시험 UI 확인은 임시 서버 8001 + `DB_PATH`/`UPLOAD_DIR`을 임시 폴더로 + `DISABLE_SCHEDULER=1` 또는 `DRY_RUN=1`. 내가 시작한 프로세스만 종료할 것(명령줄에 `uvicorn app.main:app` 확인).
- 스케줄러: 30초마다 `check_due`(일정 알림), `generate_auto_posts`(저장글→예약 글 생성), `process_due_posts`(1건 게시). 안전장치(CLAUDE.md §4): 하루 `MAX_POSTS_PER_DAY`(10), 한 번에 1건, 실패 글 자동 재시도 없음·자동 게시 글이 실패하면 그 글의 자동 게시 정지, 서버 중단 중 밀린 횟수는 건너뜀. **이 장치를 없애거나 완화하지 말 것.**
- 보안 규칙: `.env`·`data/`·`.venv/` 커밋 금지(`.gitignore` 처리, 추적 파일에 시크릿 없음 확인함). 네이버 Client ID/Secret·비밀번호를 채팅으로 받지 않는다(`.env`에만). VAPID 개인키 출력 금지. 사용자 승인 없이 커밋·푸시하지 않는다(매번 질문, 이전엔 모두 승인됨). 프로젝트 훅이 `git add -A`/`.`/`*`를 막으므로 파일명을 명시해 스테이징. 커밋 끝에 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- 네이버 약관·카페 규칙 준수(과도한 빈도·중복 도배 금지). 탐지 회피 기능은 만들지 않는다.
- 코드 지도: `app/notes`, `app/schedule`, `app/notify`(웹푸시, `/sw.js`), `app/cafe`(`parse`=주소→ID, `naver`=OAuth·글쓰기 API, `images`=사진 저장·축소, `service`=예약·자동 게시 처리, `router`=화면), `app/core`(config·db), `app/templates`, `app/static`, `tests/`.
