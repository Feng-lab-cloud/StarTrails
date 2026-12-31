"""MCP 管理 API：客户端授权、候选确认、审计。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Body, Depends

from ..services import mcp as svc
from .deps import get_db

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.get("/tools")
def tools():
    return {"tools": svc.TOOLS}


@router.get("/clients")
def list_clients(conn: sqlite3.Connection = Depends(get_db)):
    return {"items": svc.list_clients(conn)}


@router.post("/clients", status_code=201)
def create_client(body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_client(conn, body.get("name", ""), body.get("scopes"), body.get("expires_at", ""))


@router.patch("/clients/{cid}")
def update_client(cid: str, body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    kwargs = {}
    for k in ("scopes", "revoked", "expires_at"):
        if k in body:
            kwargs[k] = body[k]
    return svc.update_client(conn, cid, **kwargs)


@router.post("/clients/{cid}/rotate")
def rotate_token(cid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.rotate_token(conn, cid)


@router.post("/clients/{cid}/revoke")
def revoke_client(cid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.revoke_client(conn, cid)


@router.get("/pending")
def list_pending(status: str | None = None, conn: sqlite3.Connection = Depends(get_db)):
    return {"items": svc.list_pending(conn, status)}


@router.post("/pending/{pid}/confirm")
def confirm_pending(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.confirm_pending(conn, pid)


@router.post("/pending/{pid}/reject")
def reject_pending(pid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.reject_pending(conn, pid)


@router.get("/audit")
def audit(limit: int = 200, conn: sqlite3.Connection = Depends(get_db)):
    return {"items": svc.list_audit(conn, limit)}
