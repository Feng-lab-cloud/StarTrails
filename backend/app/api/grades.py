"""成绩 API。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from ..schemas import GradeCreate, GradeUpdate, GoalIn, ImportCommitIn, ImportPreviewIn
from ..services import grades as svc
from ..core import AppError
from .deps import get_db

router = APIRouter(prefix="/api/grades", tags=["grades"])


@router.get("")
def list_grades(scope: str = "real", subject: str = "", term: str = "", status: str = "",
                q: str = "", conn: sqlite3.Connection = Depends(get_db)):
    items = svc.list_grades(conn, scope=scope, subject=subject, term=term, status=status, q=q)
    return {"items": items, "total": len(items), "scope": scope}


@router.get("/overview")
def overview(subject: str = "", term: str = "", scope: str = "real",
            conn: sqlite3.Connection = Depends(get_db)):
    return svc.grades_overview(conn, subject=subject, term=term, scope=scope)


@router.get("/subjects")
def subjects(scope: str = "real", conn: sqlite3.Connection = Depends(get_db)):
    return {"subjects": svc.list_subjects(conn, scope=scope)}


@router.get("/goals")
def goals(conn: sqlite3.Connection = Depends(get_db)):
    return {"items": svc.list_goals(conn)}


@router.post("/goals")
def set_goal(body: GoalIn, conn: sqlite3.Connection = Depends(get_db)):
    return svc.set_goal(conn, body.subject, body.term, body.target_rate)


@router.post("/import/preview")
def import_preview(body: ImportPreviewIn, conn: sqlite3.Connection = Depends(get_db)):
    return svc.preview_import(conn, body.csv)


@router.post("/import/commit")
def import_commit(body: ImportCommitIn, conn: sqlite3.Connection = Depends(get_db)):
    return svc.commit_import(conn, body.batch_id, body.lines)


@router.post("", status_code=201)
def create_grade(body: GradeCreate, conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_grade(conn, body.model_dump())


@router.get("/{gid}")
def get_grade(gid: str, conn: sqlite3.Connection = Depends(get_db)):
    g = svc.get_grade(conn, gid)
    if not g:
        raise AppError("成绩记录不存在", 404, "not_found")
    return g


@router.patch("/{gid}")
def patch_grade(gid: str, body: GradeUpdate, conn: sqlite3.Connection = Depends(get_db)):
    g = svc.update_grade(conn, gid, body.model_dump(exclude_unset=True))
    if not g:
        raise AppError("成绩记录不存在", 404, "not_found")
    return g


@router.delete("/{gid}")
def delete_grade(gid: str, conn: sqlite3.Connection = Depends(get_db)):
    svc.delete_grade(conn, gid)
    return {"deleted": True, "id": gid}
