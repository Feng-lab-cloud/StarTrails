"""人际网络 API：联系人、关系图、跟进。"""
from __future__ import annotations

import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..core import AppError
from ..schemas import LinkCreate, PersonCreate, PersonUpdate
from ..serializers import link_view, links_for
from ..services import people as svc
from .deps import get_db

router = APIRouter(prefix="/api/people", tags=["people"])


class FollowUpIn(BaseModel):
    date: Optional[str] = None


@router.get("")
def list_people(scope: str = "real", relation: str = "", q: str = "", due: bool = False,
                conn: sqlite3.Connection = Depends(get_db)):
    items = svc.list_people(conn, scope=scope, relation=relation, q=q, due=due)
    return {"items": items, "total": len(items), "scope": scope}


@router.get("/graph")
def graph(scope: str = "real", conn: sqlite3.Connection = Depends(get_db)):
    return svc.graph(conn, scope=scope)


@router.post("", status_code=201)
def create_person(body: PersonCreate, conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_person(conn, body.model_dump())


@router.post("/link")
def create_peer_link(body: LinkCreate, conn: sqlite3.Connection = Depends(get_db)):
    lid = svc.link_people(conn, body.a_id, body.b_id, body.label, body.kind)
    return {"id": lid, "a_id": body.a_id, "b_id": body.b_id, "kind": body.kind, "label": body.label}


@router.delete("/links/{link_id}")
def delete_peer_link(link_id: int, conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
    conn.commit()
    if cur.rowcount == 0:
        raise AppError("关联不存在", 404, "not_found")
    return {"deleted": True, "id": link_id}


@router.get("/{pid}")
def get_person(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    p = svc.get_person(conn, pid)
    if not p:
        raise AppError("联系人不存在", 404, "not_found")
    p["timeline"] = svc.person_timeline(conn, pid)
    return p


@router.patch("/{pid}")
def patch_person(pid: str, body: PersonUpdate, conn: sqlite3.Connection = Depends(get_db)):
    return svc.update_person(conn, pid, body.model_dump(exclude_unset=True))


@router.delete("/{pid}")
def delete_person(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    svc.delete_person(conn, pid)
    return {"deleted": True, "id": pid}


@router.post("/{pid}/follow-up")
def follow_up(pid: str, body: FollowUpIn, conn: sqlite3.Connection = Depends(get_db)):
    return svc.set_follow_up(conn, pid, body.date)
