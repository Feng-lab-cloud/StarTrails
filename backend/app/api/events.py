"""日程 API。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from ..core import AppError
from ..schemas import EventComplete, EventCreate, EventReschedule, EventUpdate
from ..services import events as svc
from .deps import get_db

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("")
def list_events(scope: str = "real", date: str = "", date_from: str = "", date_to: str = "",
                status: str = "", kind: str = "", subject: str = "", person_id: str = "",
                tag: str = "", q: str = "", conn: sqlite3.Connection = Depends(get_db)):
    items = svc.list_events(conn, scope=scope, date=date, date_from=date_from, date_to=date_to,
                            status=status, kind=kind, subject=subject, person_id=person_id, tag=tag, q=q)
    return {"items": items, "total": len(items), "scope": scope}


@router.post("", status_code=201)
def create_event(body: EventCreate, conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_event(conn, body.model_dump())


@router.get("/{eid}")
def get_event(eid: str, conn: sqlite3.Connection = Depends(get_db)):
    e = svc.get_event(conn, eid)
    if not e:
        raise AppError("日程不存在", 404, "not_found")
    return e


@router.patch("/{eid}")
def patch_event(eid: str, body: EventUpdate, conn: sqlite3.Connection = Depends(get_db)):
    return svc.update_event(conn, eid, body.model_dump(exclude_unset=True))


@router.delete("/{eid}")
def delete_event(eid: str, conn: sqlite3.Connection = Depends(get_db)):
    svc.delete_event(conn, eid)
    return {"deleted": True, "id": eid}


@router.post("/{eid}/complete")
def complete_event(eid: str, body: EventComplete, conn: sqlite3.Connection = Depends(get_db)):
    return svc.complete_event(conn, eid, body.actual_minutes, body.note)


@router.post("/{eid}/reschedule")
def reschedule_event(eid: str, body: EventReschedule, conn: sqlite3.Connection = Depends(get_db)):
    return svc.reschedule_event(conn, eid, body.date, body.start_time, body.end_time, body.planned_minutes)
