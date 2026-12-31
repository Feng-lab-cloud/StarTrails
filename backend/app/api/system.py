"""系统 API：设置、全局检索、备份恢复、示例数据、统计。"""
from __future__ import annotations

import json
import sqlite3
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from ..core import AppError, app_now, app_timezone, get_setting
from ..db import APP_NAME, APP_VERSION, get_schema_version, set_setting, table_counts
from ..schemas import ResetIn, RestoreIn, SettingsPatch
from ..services import backup as backup_svc
from ..services import sample as sample_svc
from ..services.search import search as do_search
from .deps import get_db

router = APIRouter(prefix="/api", tags=["system"])


def _settings_out(conn: sqlite3.Connection, request) -> dict:
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "timezone": str(app_timezone(conn)),
        "reduce_motion": get_setting(conn, "reduce_motion", "0") == "1",
        "test_clock": get_setting(conn, "test_clock", ""),
        "data_dir": str(request.app.state.data_dir),
        "schema_version": get_schema_version(conn),
    }


@router.get("/health")
def health(conn: sqlite3.Connection = Depends(get_db)):
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@router.get("/settings")
def get_settings(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    return _settings_out(conn, request)


@router.patch("/settings")
def patch_settings(body: SettingsPatch, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    if body.timezone is not None:
        try:
            ZoneInfo(body.timezone)
        except Exception:  # noqa: BLE001
            raise AppError(f"无效时区：{body.timezone}")
        set_setting(conn, "timezone", body.timezone)
    if body.reduce_motion is not None:
        set_setting(conn, "reduce_motion", "1" if body.reduce_motion else "0")
    if body.test_clock is not None:
        v = body.test_clock.strip()
        if v:
            from datetime import datetime
            try:
                datetime.fromisoformat(v)
            except ValueError:
                raise AppError("test_clock 应为 ISO 时间，如 2026-09-30T09:00:00+08:00（留空恢复真实时间）")
        set_setting(conn, "test_clock", v)
    return _settings_out(conn, request)


@router.get("/search")
def search(q: str = "", scope: str = "all", limit: int = 40, date: str = "", date_from: str = "",
           date_to: str = "", subject: str = "", person: str = "", person_id: str = "", tag: str = "",
           kind: str = "", conn: sqlite3.Connection = Depends(get_db)):
    return do_search(conn, q, scope, limit, date=date, date_from=date_from, date_to=date_to,
                     subject=subject, person_id=person or person_id, tag=tag, kind=kind)


@router.get("/stats")
def stats(scope: str = "all", conn: sqlite3.Connection = Depends(get_db)):
    is_sample = 0 if scope == "real" else 1 if scope == "sample" else None
    return {"counts": table_counts(conn, is_sample), "scope": scope,
            "now": app_now(conn).isoformat(timespec="seconds")}


# ---- 示例数据 ----
@router.get("/sample/status")
def sample_status(conn: sqlite3.Connection = Depends(get_db)):
    return {"count": sample_svc.sample_count(conn)}


@router.post("/sample/load")
def sample_load(conn: sqlite3.Connection = Depends(get_db)):
    return sample_svc.seed_sample(conn)


@router.post("/sample/clear")
def sample_clear(conn: sqlite3.Connection = Depends(get_db)):
    return sample_svc.clear_sample(conn)


# ---- 备份 / 恢复 ----
@router.get("/backup/export")
def backup_export(conn: sqlite3.Connection = Depends(get_db)):
    data = backup_svc.snapshot(conn)
    body = json.dumps(data, ensure_ascii=False)
    return Response(content=body, media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="startrail-backup.json"'})


@router.post("/backup/restore")
def backup_restore(body: RestoreIn, conn: sqlite3.Connection = Depends(get_db)):
    return backup_svc.restore(conn, body.payload, body.mode)


@router.post("/backup/file")
def backup_file(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    return backup_svc.write_backup(conn, request.app.state.data_dir)


@router.get("/backup/list")
def backup_list(request: Request):
    return {"items": backup_svc.list_backups(request.app.state.data_dir)}


@router.post("/reset")
def reset_data(body: ResetIn, conn: sqlite3.Connection = Depends(get_db)):
    if not body.confirm:
        raise AppError("重置需要确认（confirm: true）")
    if body.scope == "sample":
        return sample_svc.clear_sample(conn)
    conn.execute('DELETE FROM ai_previews')
    conn.execute("UPDATE mcp_pending SET status='cancelled' WHERE status='pending'")
    if body.scope == "real":
        conn.execute('DELETE FROM grade_goals')
        ids = "(SELECT id FROM records WHERE is_sample = 0)"
        conn.execute("DELETE FROM links WHERE is_sample = 0")
        conn.execute(f"DELETE FROM review_suggestions WHERE review_id IN {ids}")
        conn.execute(f"DELETE FROM review_versions WHERE review_id IN {ids}")
        conn.execute(f"DELETE FROM reviews WHERE id IN {ids}")
        conn.execute(f"DELETE FROM transfers WHERE file_id IN {ids}")
        conn.execute(f"DELETE FROM file_versions WHERE file_id IN {ids}")
        conn.execute(f"DELETE FROM files WHERE id IN {ids}")
        for t in ("grades", "events", "people"):
            conn.execute(f"DELETE FROM {t} WHERE id IN (SELECT id FROM records WHERE is_sample = 0)")
        conn.execute("DELETE FROM records WHERE is_sample = 0")
        conn.commit()
        return {"deleted": True, "scope": "real"}
    conn.execute("DELETE FROM links")
    conn.execute("DELETE FROM review_suggestions")
    conn.execute("DELETE FROM review_versions")
    conn.execute("DELETE FROM reviews")
    conn.execute("DELETE FROM transfers")
    conn.execute("DELETE FROM file_versions")
    conn.execute("DELETE FROM files")
    conn.execute("DELETE FROM grades")
    conn.execute("DELETE FROM events")
    conn.execute("DELETE FROM people")
    conn.execute("DELETE FROM grade_goals")
    conn.execute("DELETE FROM records")
    conn.commit()
    return {"deleted": True, "scope": "all"}
