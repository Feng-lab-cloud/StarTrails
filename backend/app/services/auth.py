"""星轨本机所有者及浏览器会话。认证使用系统时间，独立于可调整的业务时钟。"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from time import time

from ..core import AppError

SESSION_SECONDS = 12 * 60 * 60
MAX_FAILURES = 5
COOLDOWN_SECONDS = 60
PBKDF2_ROUNDS = 600_000
USERNAME = re.compile(r"[A-Za-z0-9\u4e00-\u9fff._-]{2,32}")


def _password_hash(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)


def _session_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


class AuthStore:
    def __init__(self, db_path: Path):
        self.path = db_path

    def status(self, token: str = "") -> dict:
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute(
                "SELECT username, expires_at FROM auth_owner LEFT JOIN auth_sessions "
                "ON token_hash = ? AND expires_at > ?", (_session_hash(token), int(time())),
            ).fetchone()
        if row and row[1] is not None:
            return dict(registered=True, authenticated=True, username=row[0], expires_at=row[1])
        return dict(registered=bool(row), authenticated=False)

    def register(self, username: str, password: str) -> dict:
        if not USERNAME.fullmatch(username):
            raise AppError("账号须为 2–32 位中文、英文字母、数字或 . _ -", 422, "invalid_username")
        if not 8 <= len(password) <= 128 or not password.strip():
            raise AppError("密码须为 8–128 个字符，不能全为空白。", 422, "invalid_password")

        # 先获取写锁，防止多个窗口或服务进程同时抢注或重复计算慢哈希。
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM auth_owner").fetchone():
                raise AppError("本机已注册账号，请直接登录。", 409, "already_registered")
            salt = secrets.token_bytes(16)
            conn.execute(
                "INSERT INTO auth_owner(id,username,salt,rounds,password_hash) VALUES(1,?,?,?,?)",
                (username, salt, PBKDF2_ROUNDS, _password_hash(password, salt, PBKDF2_ROUNDS)),
            )
        return dict(registered=True, authenticated=False)

    def login(self, username: str, password: str, old_token: str) -> tuple[str, dict]:
        # 同一事务内按所有者限速，换用户名、重启进程或并发请求均不能绕过。
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            owner = conn.execute("SELECT * FROM auth_owner").fetchone()
            if not owner:
                raise AppError("账号或密码错误。", 401, "invalid_credentials")
            now = int(time())
            failures = owner["failures"]
            remaining = owner["last_failure"] + COOLDOWN_SECONDS - now
            if remaining <= 0:
                failures = 0
            elif failures >= MAX_FAILURES:
                raise AppError(f"登录尝试过多，请在 {remaining} 秒后重试。", 429, "rate_limited")

            valid = 8 <= len(password) <= 128 and hmac.compare_digest(
                _password_hash(password, owner["salt"], owner["rounds"]), owner["password_hash"]
            )
            if valid and username == owner["username"]:
                token = secrets.token_urlsafe(32)
                expires_at = int(time()) + SESSION_SECONDS
                conn.execute("UPDATE auth_owner SET failures=0, last_failure=0")
                conn.execute("DELETE FROM auth_sessions WHERE expires_at <= ? OR token_hash = ?",
                             (now, _session_hash(old_token)))
                conn.execute("INSERT INTO auth_sessions VALUES (?, ?)", (_session_hash(token), expires_at))
                return token, dict(registered=True, authenticated=True, username=username, expires_at=expires_at)
            conn.execute("UPDATE auth_owner SET failures=?, last_failure=?", (failures + 1, int(time())))
        # 事务提交失败计数后再向接口报告错误。
        raise AppError("账号或密码错误。", 401, "invalid_credentials")

    def logout(self, token: str) -> dict:
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (_session_hash(token),))
            registered = bool(conn.execute("SELECT 1 FROM auth_owner").fetchone())
        return dict(registered=registered, authenticated=False)
