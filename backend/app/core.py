"""共用小工具：时间、编号、学期、标签。"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date as date_cls, datetime, timedelta
from zoneinfo import ZoneInfo

from .db import get_setting

WEEKDAY_ZH = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

ID_PREFIX = {
    "grade": "G",
    "event": "E",
    "person": "P",
    "file": "F",
    "review": "R",
}

KIND_LABEL = {
    "grade": "成绩",
    "event": "日程",
    "person": "人物",
    "file": "资料",
    "review": "复盘",
}


class AppError(Exception):
    """业务错误：status_code + 中文消息。"""

    def __init__(self, message: str, status_code: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def jdump(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def jloads(raw, default=None):
    if raw is None or raw == "":
        return default if default is not None else []
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default if default is not None else []


def norm_tags(tags) -> list[str]:
    """去重、去空白，保序。接受 list 或逗号分隔字符串。"""
    if tags is None:
        return []
    if isinstance(tags, str):
        tags = re.split(r"[,，、;；\s]+", tags)
    out: list[str] = []
    seen: set[str] = set()
    for t in tags:
        s = str(t).strip().lstrip("#").strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def term_of(date_str: str) -> str:
    """由日期推导学期标签，例如 2026-09-23 -> 2026-2027 学年 秋季学期。"""
    try:
        y, m = int(date_str[:4]), int(date_str[5:7])
    except (ValueError, IndexError):
        return ""
    if m >= 9:
        start = y
        season = "秋季学期"
    elif m == 1:
        start = y - 1
        season = "秋季学期"
    else:
        start = y - 1
        season = "春季学期"
    return f"{start}-{start + 1} 学年 {season}"


def valid_iso_date(s: str) -> bool:
    try:
        date_cls.fromisoformat(s[:10])
        return len(s) == 10
    except (ValueError, TypeError):
        return False


def valid_hhmm(s: str) -> bool:
    if not isinstance(s, str):
        return False
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", s.strip())
    if not m:
        return False
    h, mi = int(m.group(1)), int(m.group(2))
    return 0 <= h <= 23 and 0 <= mi <= 59


def norm_hhmm(s: str) -> str:
    h, m = s.strip().split(":")
    return f"{int(h):02d}:{int(m):02d}"


def hhmm_minutes(s: str) -> int:
    h, m = s.strip().split(":")
    return int(h) * 60 + int(m)


def norm_date(s: str) -> str:
    """把 2026/9/30 一类的输入规范为 2026-09-30（失败抛 AppError）。"""
    s = (s or "").strip()
    try:
        return date_cls.fromisoformat(s.replace("/", "-")).isoformat()
    except ValueError:
        raise AppError(f"日期格式不正确：{s!r}，应为 YYYY-MM-DD")


# ---------------------------------------------------------------------------
# 「应用现在」：支持设置里的测试时钟（验收时设为 2026-09-30 20:00）
# ---------------------------------------------------------------------------

def app_timezone(conn: sqlite3.Connection):
    name = get_setting(conn, "timezone", "Asia/Shanghai") or "Asia/Shanghai"
    try:
        return ZoneInfo(name)
    except Exception:
        return ZoneInfo("Asia/Shanghai")


def app_now(conn: sqlite3.Connection) -> datetime:
    raw = (get_setting(conn, "test_clock", "") or "").strip()
    tz = app_timezone(conn)
    if raw:
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=tz)
            return dt.astimezone(tz)
        except ValueError:
            pass
    return datetime.now(tz)


def now_iso(conn: sqlite3.Connection | None = None) -> str:
    """记录创建/更新的时间戳（真实时钟，不受测试时钟影响）。"""
    return datetime.now(ZoneInfo("UTC")).astimezone().isoformat(timespec="seconds")


def today_str(conn: sqlite3.Connection) -> str:
    return app_now(conn).date().isoformat()


def shift_date(date_str: str, days: int) -> str:
    return (date_cls.fromisoformat(date_str) + timedelta(days=days)).isoformat()


def weekday_zh(date_str: str) -> str:
    return WEEKDAY_ZH[date_cls.fromisoformat(date_str).weekday()]


# ---------------------------------------------------------------------------
# 稳定编号：G-0001 / E-0001 / P-0001 ...（前缀计数器，永不回收）
# ---------------------------------------------------------------------------

def next_record_id(conn: sqlite3.Connection, kind: str) -> str:
    prefix = ID_PREFIX[kind]
    row = conn.execute("SELECT next_value FROM counters WHERE prefix = ?", (prefix,)).fetchone()
    n = (row["next_value"] if row else 0) + 1
    conn.execute(
        "INSERT INTO counters(prefix, next_value) VALUES(?, ?) "
        "ON CONFLICT(prefix) DO UPDATE SET next_value = excluded.next_value",
        (prefix, n),
    )
    return f"{prefix}-{n:04d}"


def register_record(conn: sqlite3.Connection, rec_id: str, kind: str, is_sample: bool = False) -> None:
    ts = now_iso(conn)
    conn.execute(
        "INSERT INTO records(id, kind, is_sample, created_at, updated_at) VALUES(?,?,?,?,?)",
        (rec_id, kind, 1 if is_sample else 0, ts, ts),
    )


def touch_record(conn: sqlite3.Connection, rec_id: str) -> None:
    conn.execute("UPDATE records SET updated_at = ? WHERE id = ?", (now_iso(conn), rec_id))


def record_kind(conn: sqlite3.Connection, rec_id: str) -> str | None:
    row = conn.execute("SELECT kind FROM records WHERE id = ?", (rec_id,)).fetchone()
    return row["kind"] if row else None


def record_is_sample(conn: sqlite3.Connection, rec_id: str) -> int:
    row = conn.execute("SELECT is_sample FROM records WHERE id = ?", (rec_id,)).fetchone()
    return int(row["is_sample"]) if row else 0


def scope_sql(scope: str, column: str = "r.is_sample") -> str:
    """scope: real（默认，排除示例）| sample | all"""
    if scope == "all":
        return "1=1"
    if scope == "sample":
        return f"{column} = 1"
    return f"{column} = 0"


def normalize_scope(scope: str | None) -> str:
    return scope if scope in ("real", "sample", "all") else "real"
