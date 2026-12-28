import os
import sqlite3

from app.core import config


def get_conn() -> sqlite3.Connection:
    path = os.environ.get("DB_PATH", config.DB_PATH)
    if path != ":memory:":
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _add_column(conn, table: str, col: str, ddl: str) -> None:
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                remind_at TEXT NOT NULL,          -- 'YYYY-MM-DDTHH:MM' (서버 로컬 시각)
                notified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS push_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                endpoint TEXT NOT NULL UNIQUE,
                data TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS cafe_boards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                club_id TEXT NOT NULL,
                menu_id TEXT NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS board_heads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                board_id INTEGER NOT NULL,
                name TEXT NOT NULL,                 -- 말머리 이름 (예: 서울)
                head_id TEXT NOT NULL,              -- 네이버 말머리 번호 (headid)
                prefix_title INTEGER NOT NULL DEFAULT 0  -- 제목 앞에 [이름] 붙이기
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS saved_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                board_id INTEGER NOT NULL,
                head_pk TEXT NOT NULL DEFAULT '',   -- board_heads.id
                subject TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL DEFAULT ''
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS cafe_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                board_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                images TEXT NOT NULL DEFAULT '[]',   -- 업로드 파일명 JSON 목록
                public INTEGER NOT NULL DEFAULT 1,
                scheduled_at TEXT NOT NULL,          -- 'YYYY-MM-DDTHH:MM'
                status TEXT NOT NULL DEFAULT 'pending', -- pending/posting/posted/dryrun/failed
                result_url TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS naver_tokens (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                access_token TEXT NOT NULL,
                refresh_token TEXT NOT NULL DEFAULT '',
                expires_at REAL NOT NULL
            )"""
        )
        # 기존 DB 호환을 위한 컬럼 추가
        _add_column(conn, "notes", "pinned", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "schedules", "repeat_rule", "TEXT NOT NULL DEFAULT 'none'")
        _add_column(conn, "cafe_boards", "form_text", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "cafe_boards", "min_images", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "cafe_posts", "saved_id", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "saved_posts", "images", "TEXT NOT NULL DEFAULT '[]'")
        _add_column(conn, "saved_posts", "public", "INTEGER NOT NULL DEFAULT 1")
        _add_column(conn, "saved_posts", "auto_enabled", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "saved_posts", "every_days", "INTEGER NOT NULL DEFAULT 1")
        _add_column(conn, "saved_posts", "run_time", "TEXT NOT NULL DEFAULT '09:00'")
        _add_column(conn, "saved_posts", "next_run", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "saved_posts", "last_run", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "saved_posts", "run_count", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "cafe_posts", "head_id", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "cafe_posts", "head_name", "TEXT NOT NULL DEFAULT ''")
        _add_column(conn, "cafe_posts", "head_prefix", "INTEGER NOT NULL DEFAULT 0")
        _add_column(conn, "cafe_posts", "posted_at", "TEXT NOT NULL DEFAULT ''")  # 게시를 시작한 시각
