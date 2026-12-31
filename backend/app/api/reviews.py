"""日月复盘 API：生成、查看版本、手改、导出、建议转日程。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import Response

from ..core import AppError
from ..services import reviews as svc
from .deps import get_db

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


@router.get("")
def list_reviews(kind: str | None = None, period: str | None = None, scope: str='real',
                 conn: sqlite3.Connection = Depends(get_db)):
    if scope == 'sample':
        return {'items': []}
    return {"items": svc.list_reviews(conn, kind=kind, period=period)}


@router.post("/generate")
def generate(body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    if body.get('scope','real') != 'real':
        raise AppError('示例只供浏览，请切回我的数据生成复盘')
    kind = body.get("kind") or "daily"
    period = body.get("period") or ""
    if not period:
        raise AppError("period 不能为空（日报 YYYY-MM-DD，月报 YYYY-MM）")
    return svc.generate_review(conn, kind, period)


@router.post("/suggestions/{sid}/confirm")
@router.post("/{rid}/suggestions/{sid}/confirm")
def confirm_suggestion(sid: str, body: dict | None = Body(None), conn: sqlite3.Connection = Depends(get_db)):
    return svc.confirm_suggestion(conn, sid, (body or {}).get("date"))


@router.post("/suggestions/{sid}/dismiss")
@router.post("/{rid}/suggestions/{sid}/dismiss")
def dismiss_suggestion(sid: str, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM review_suggestions WHERE id = ?", (sid,)).fetchone()
    if not row:
        raise AppError("复盘建议不存在", 404, "not_found")
    if row["status"] == "pending":
        conn.execute("UPDATE review_suggestions SET status='dismissed', updated_at=datetime('now') WHERE id = ? AND status='pending'", (sid,))
        conn.commit()
    return {"ok": True, "suggestion": svc.suggestion_out(conn.execute(
        "SELECT * FROM review_suggestions WHERE id = ?", (sid,)).fetchone())}


@router.get("/{rid}/export")
def export_review(rid: str, conn: sqlite3.Connection = Depends(get_db)):
    text = svc.export_text(conn, rid)
    return Response(content=text, media_type="text/plain; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="review-{rid}.md"'})


@router.get("/{rid}/versions/{version_no}")
def get_version(rid: str, version_no: int, conn: sqlite3.Connection = Depends(get_db)):
    return svc.get_version(conn, rid, version_no)


@router.post("/{rid}/regenerate")
def regenerate(rid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.regenerate_review(conn, rid)


@router.patch("/{rid}")
def update_review(rid: str, body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return svc.update_review(conn, rid, body)


@router.get("/{rid}")
def get_review(rid: str, version: int | None = Query(None), conn: sqlite3.Connection = Depends(get_db)):
    return svc.get_review(conn, rid, version=version)
