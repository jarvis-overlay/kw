import os

from dotenv import load_dotenv

load_dotenv()  # .env 값 로드 (이미 설정된 환경변수는 덮어쓰지 않음)

DB_PATH = os.environ.get("DB_PATH", "data/app.db")
DRY_RUN = os.environ.get("DRY_RUN", "1") == "1"


def vapid_private_key() -> str:
    return os.environ.get("VAPID_PRIVATE_KEY", "")


def vapid_public_key() -> str:
    return os.environ.get("VAPID_PUBLIC_KEY", "")


def vapid_subject() -> str:
    return os.environ.get("VAPID_SUBJECT", "mailto:admin@example.com")


def dry_run() -> bool:
    return os.environ.get("DRY_RUN", "1") == "1"


def images_after_text() -> bool:
    """1(기본)이면 사진을 본문 글 뒤에 둔다. 0이면 네이버 기본 동작(사진이 맨 위)."""
    return os.environ.get("IMAGES_AFTER_TEXT", "1") == "1"


def naver_client_id() -> str:
    return os.environ.get("NAVER_CLIENT_ID", "")


def naver_client_secret() -> str:
    return os.environ.get("NAVER_CLIENT_SECRET", "")


def naver_redirect_uri() -> str:
    return os.environ.get("NAVER_REDIRECT_URI", "http://localhost:8000/naver/callback")


def upload_dir() -> str:
    return os.environ.get("UPLOAD_DIR", "data/uploads")
