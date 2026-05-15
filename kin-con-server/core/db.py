import sqlite3
from contextlib import contextmanager
from typing import Generator

from core import config


def _init(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS request_logs (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            message    TEXT NOT NULL,
            tools_used TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mcp_servers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE,
            url        TEXT NOT NULL,
            enabled    INTEGER NOT NULL DEFAULT 1,
            tools      TEXT,
            created_at TEXT NOT NULL,
            synced_at  TEXT
        );

        CREATE TABLE IF NOT EXISTS rate_limit_config (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            requests_per_minute INTEGER NOT NULL DEFAULT 10,
            updated_at          TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agent_rules (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            content    TEXT NOT NULL,
            priority   INTEGER NOT NULL DEFAULT 0,
            enabled    INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS llm_config (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            host_url   TEXT NOT NULL,
            model_name TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS knowledge_entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            term        TEXT NOT NULL,
            description TEXT NOT NULL,
            source      TEXT,
            created_at  TEXT NOT NULL
        );
    """)
    conn.commit()

    row = conn.execute("SELECT COUNT(*) FROM rate_limit_config").fetchone()
    if row[0] == 0:
        from datetime import datetime
        conn.execute(
            "INSERT INTO rate_limit_config (requests_per_minute, updated_at) VALUES (?, ?)",
            (10, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.LOG_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        _init(conn)
        yield conn
    finally:
        conn.close()
