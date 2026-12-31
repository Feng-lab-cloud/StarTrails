"""FastAPI 依赖：每个请求一个 SQLite 连接。"""
from __future__ import annotations

import sqlite3

from fastapi import Request

from ..db import connect


def get_db(request: Request):
    conn = connect(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


def scope_of(scope: str | None) -> str:
    return scope or "real"
