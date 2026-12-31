"""今日视图与月历 API。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..core import app_now
from ..services import events as svc
from .deps import get_db

router = APIRouter(prefix="/api", tags=["calendar"])


@router.get("/today")
def today(date: str = "", scope: str = "real", conn: sqlite3.Connection = Depends(get_db)):
    return svc.today_view(conn, date or None, scope)


@router.get("/dashboard")
def dashboard(date: str = "", scope: str = "real", conn: sqlite3.Connection = Depends(get_db)):
    return svc.today_view(conn, date or None, scope)


@router.get("/calendar/month")
def month(year: int = 0, month: int = 0, scope: str = "real", conn: sqlite3.Connection = Depends(get_db)):
    now = app_now(conn)
    y = year or now.year
    m = month or now.month
    return svc.month_view(conn, y, m, scope)
