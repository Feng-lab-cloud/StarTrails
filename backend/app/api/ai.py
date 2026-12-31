"""云端 AI API：状态、配置、确认、测试、预览/取消/确认（全部经预览才外发）。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Body, Depends, Query

from ..services import ai as svc
from .deps import get_db

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/status")
def status(conn: sqlite3.Connection = Depends(get_db)):
    return svc.ai_public(conn)


@router.post("/config")
@router.put("/config")
@router.patch("/config")
def save_config(body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    endpoint = body.get("endpoint", body.get("base_url", body.get("url")))
    model = body.get("model")
    api_key = body.get("api_key", body.get("key"))
    return svc.save_ai_config(conn, endpoint=endpoint, model=model, api_key=api_key)


@router.post("/confirm")
def confirm(conn: sqlite3.Connection = Depends(get_db)):
    return svc.confirm_ai_credentials(conn)


@router.post("/clear")
def clear(conn: sqlite3.Connection = Depends(get_db)):
    return svc.clear_ai_credentials(conn)


@router.post("/clear-all")
def clear_all(conn: sqlite3.Connection = Depends(get_db)):
    return svc.clear_ai_all(conn)


@router.post("/test")
def test(conn: sqlite3.Connection = Depends(get_db)):
    return svc.test_ai(conn)


@router.get("/previews")
def list_previews(review_id: str | None = Query(None), conn: sqlite3.Connection = Depends(get_db)):
    return {"items": svc.list_previews(conn, review_id)}


@router.post("/previews", status_code=201)
def create_preview(body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_preview(conn, body.get("review_id", ""), body.get('fields'))


@router.get("/previews/{pid}")
def get_preview(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.get_preview(conn, pid)


@router.post("/previews/{pid}/cancel")
def cancel_preview(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.cancel_preview(conn, pid)


@router.post("/previews/{pid}/confirm")
def confirm_preview(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.confirm_preview(conn, pid)
