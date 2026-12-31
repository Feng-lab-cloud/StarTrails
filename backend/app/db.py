"""SQLite 数据层：连接、迁移、事务与通用小工具。

星轨使用单文件 SQLite（默认 data/startrail.db）。
所有记录共享一张 records 注册表（稳定编号 + 类型 + 是否示例），
各业务表用同一个编号做主键。迁移按版本号顺序执行。
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
APP_NAME = "星轨"
APP_VERSION = "0.5.0"

# ---------------------------------------------------------------------------
# 迁移：每个元素是 (版本号, SQL)。只追加，不改旧版本。
# ---------------------------------------------------------------------------
MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS counters (
            prefix TEXT PRIMARY KEY,
            next_value INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS records (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            is_sample INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_records_kind ON records(kind, is_sample);

        CREATE TABLE IF NOT EXISTS grades (
            id TEXT PRIMARY KEY,
            subject TEXT NOT NULL,
            exam_name TEXT NOT NULL,
            exam_date TEXT NOT NULL,
            score REAL,
            full_score REAL NOT NULL DEFAULT 100,
            status TEXT NOT NULL DEFAULT 'normal',
            tags TEXT NOT NULL DEFAULT '[]',
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_grades_date ON grades(exam_date);

        CREATE TABLE IF NOT EXISTS grade_goals (
            subject TEXT NOT NULL,
            term TEXT NOT NULL,
            target_rate REAL NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (subject, term)
        );

        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL DEFAULT 'event',
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT,
            end_time TEXT,
            planned_minutes INTEGER,
            actual_minutes INTEGER,
            status TEXT NOT NULL DEFAULT 'planned',
            subject TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            note TEXT NOT NULL DEFAULT '',
            completed_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_events_date ON events(date);

        CREATE TABLE IF NOT EXISTS people (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            relation TEXT NOT NULL DEFAULT '',
            relations TEXT NOT NULL DEFAULT '[]',
            next_follow_up TEXT,
            contact TEXT NOT NULL DEFAULT '',
            private_note TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            a_id TEXT NOT NULL,
            b_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            is_sample INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE (a_id, b_id, kind)
        );
        CREATE INDEX IF NOT EXISTS idx_links_a ON links(a_id);
        CREATE INDEX IF NOT EXISTS idx_links_b ON links(b_id);

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """,
    ),
    (
        2,
        """
        CREATE TABLE IF NOT EXISTS files (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            mime TEXT NOT NULL DEFAULT '',
            size INTEGER NOT NULL DEFAULT 0,
            subject TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_files_subject ON files(subject);

        CREATE TABLE IF NOT EXISTS file_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id TEXT NOT NULL,
            version_no INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            size INTEGER NOT NULL,
            mime TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            error TEXT NOT NULL DEFAULT '',
            remote_path TEXT NOT NULL DEFAULT '',
            local_path TEXT NOT NULL DEFAULT '',
            uploaded_at TEXT,
            verified_at TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (file_id, version_no)
        );
        CREATE INDEX IF NOT EXISTS idx_file_versions_file ON file_versions(file_id);

        CREATE TABLE IF NOT EXISTS transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id TEXT NOT NULL,
            version_id INTEGER NOT NULL,
            state TEXT NOT NULL,
            message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_transfers_version ON transfers(version_id);

        CREATE TABLE IF NOT EXISTS reviews (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            period TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            snapshot TEXT NOT NULL DEFAULT '{}',
            content TEXT NOT NULL DEFAULT '',
            user_text TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (kind, period)
        );

        CREATE TABLE IF NOT EXISTS review_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            review_id TEXT NOT NULL,
            version_no INTEGER NOT NULL,
            snapshot TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (review_id, version_no)
        );

        CREATE TABLE IF NOT EXISTS review_suggestions (
            id TEXT PRIMARY KEY,
            review_id TEXT NOT NULL,
            text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            event_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ai_previews (
            id TEXT PRIMARY KEY,
            review_id TEXT NOT NULL DEFAULT '',
            purpose TEXT NOT NULL DEFAULT 'review_summary',
            payload_json TEXT NOT NULL,
            endpoint TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            response_json TEXT NOT NULL DEFAULT '',
            error TEXT NOT NULL DEFAULT '',
            privacy_json TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS integration_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            vault_url TEXT NOT NULL DEFAULT '',
            vault_user TEXT NOT NULL DEFAULT '',
            vault_password TEXT NOT NULL DEFAULT '',
            ai_url TEXT NOT NULL DEFAULT '',
            ai_key TEXT NOT NULL DEFAULT '',
            ai_model TEXT NOT NULL DEFAULT '',
            ai_confirmed_url TEXT NOT NULL DEFAULT '',
            ai_confirmed_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS mcp_clients (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            scopes TEXT NOT NULL DEFAULT '[]',
            expires_at TEXT NOT NULL DEFAULT '',
            revoked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            last_used_at TEXT
        );

        CREATE TABLE IF NOT EXISTS mcp_pending (
            id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL DEFAULT '',
            tool TEXT NOT NULL,
            args TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'pending',
            expires_at TEXT NOT NULL DEFAULT '',
            result_json TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            decided_at TEXT
        );

        CREATE TABLE IF NOT EXISTS mcp_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at TEXT NOT NULL,
            client_id TEXT NOT NULL DEFAULT '',
            tool TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            result TEXT NOT NULL DEFAULT ''
        );
        """,
    ),
    (
        3,
        """
        CREATE TABLE IF NOT EXISTS auth_owner (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            username TEXT NOT NULL,
            salt BLOB NOT NULL,
            rounds INTEGER NOT NULL,
            password_hash BLOB NOT NULL,
            failures INTEGER NOT NULL DEFAULT 0,
            last_failure INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash BLOB PRIMARY KEY NOT NULL,
            expires_at INTEGER NOT NULL
        );
        """,
    ),
    (
        4,
        """
        -- 档案馆是独立的私密存储域：不注册 records，不写入 files / file_versions，
        -- 也不进入全局检索、AI 快照或 WebDAV 同步。
        CREATE TABLE IF NOT EXISTS archive_vaults (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('personal', 'class')),
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (kind, name)
        );
        CREATE TABLE IF NOT EXISTS archive_documents (
            id TEXT PRIMARY KEY,
            vault_id TEXT NOT NULL REFERENCES archive_vaults(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            filename TEXT NOT NULL,
            ext TEXT NOT NULL,
            mime TEXT NOT NULL,
            size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            storage_rel TEXT NOT NULL,
            preview_rel TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'other',
            tags TEXT NOT NULL DEFAULT '[]',
            note TEXT NOT NULL DEFAULT '',
            preview_kind TEXT NOT NULL DEFAULT 'none',
            page_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_archive_documents_vault ON archive_documents(vault_id, created_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_archive_documents_hash ON archive_documents(vault_id, sha256);
        CREATE TABLE IF NOT EXISTS archive_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at TEXT NOT NULL,
            action TEXT NOT NULL,
            vault_id TEXT NOT NULL DEFAULT '',
            document_id TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT ''
        );
        """,
    ),
]

LATEST_SCHEMA_VERSION = MIGRATIONS[-1][0]

DEFAULT_SETTINGS: dict[str, str] = {
    "timezone": "Asia/Shanghai",
    "reduce_motion": "0",
    "test_clock": "",
}


def get_data_dir(explicit: str | os.PathLike | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("STARTRAIL_DATA_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_DATA_DIR


def db_path_for(data_dir: str | os.PathLike) -> Path:
    return Path(data_dir) / "startrail.db"


def connect(db_path: str | os.PathLike) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _ensure_meta(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")


def get_schema_version(conn: sqlite3.Connection) -> int:
    _ensure_meta(conn)
    row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    try:
        return int(row["value"]) if row else 0
    except (TypeError, ValueError):
        return 0


def init_db(conn: sqlite3.Connection) -> int:
    """按版本运行迁移，返回当前 schema 版本。可重复调用。"""
    current = get_schema_version(conn)
    for version, sql in MIGRATIONS:
        if version > current:
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(version),),
            )
            conn.commit()
            current = version
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
    conn.commit()
    from .credentials import migrate
    migrate(conn)
    return current


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row is not None else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def table_counts(conn: sqlite3.Connection, is_sample: int | None = None) -> dict:
    """各实体计数。is_sample=None 不加过滤。"""
    where = "" if is_sample is None else " WHERE is_sample = %d" % (1 if is_sample else 0)
    out = {}
    for kind, table in (
        ("grades", "grades"),
        ("events", "events"),
        ("people", "people"),
        ("files", "files"),
        ("reviews", "reviews"),
    ):
        if is_sample is None:
            n = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
        else:
            n = conn.execute(
                f"SELECT COUNT(*) AS n FROM {table} t JOIN records r ON r.id = t.id WHERE r.is_sample = ?",
                (1 if is_sample else 0,),
            ).fetchone()["n"]
        out[kind] = n
    return out


# 备份白名单：只含用户数据。凭据、授权、审计与待确认 AI/MCP 操作永不进入备份。
BACKUP_TABLES = (
    "meta", "counters", "records", "settings",
    "grades", "grade_goals", "events", "people", "links",
    "files", "file_versions", "transfers",
    "reviews", "review_versions", "review_suggestions",
)

# 不导出、不导入。恢复时取消待确认候选并移除与旧库绑定的 AI 请求记录。
PROTECTED_TABLES = (
    "auth_owner", "auth_sessions",
    "integration_config", "mcp_clients", "mcp_pending", "mcp_audit", "ai_previews",
)
