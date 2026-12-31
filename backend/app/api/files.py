"""云端资料库 API：资料、版本、重试、校验下载、WebDAV 配置。"""
from __future__ import annotations

import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import Response

from .. import cloud_store
from ..services import files as svc
from .deps import get_db

router = APIRouter(prefix="/api/files", tags=["files"])
cloud_router = APIRouter(prefix="/api/cloud", tags=["cloud"])


@router.get("")
def list_files(scope: str = "real", subject: str = "", tag: str = "", q: str = "",
               linked_id: str = "", limit: int = 200, conn: sqlite3.Connection = Depends(get_db)):
    return svc.list_files(conn, scope=scope, subject=subject or None, tag=tag or None,
                          q=q or None, linked_id=linked_id or None, limit=limit)


@router.post("", status_code=201)
def create_file(request: Request, body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return svc.create_file(conn, body, request.app.state.data_dir)


@router.get("/{fid}/download")
def download_file(fid: str, version_id: int | None = None, request: Request = None,
                  conn: sqlite3.Connection = Depends(get_db)):
    data, meta = svc.download(conn, request.app.state.data_dir, fid, version_id)
    cd = "attachment; filename*=UTF-8''" + quote(meta["name"])
    return Response(content=data, media_type=meta["mime"], headers={
        "Content-Disposition": cd, "X-Content-SHA256": meta["sha256"],
        "X-File-Version": str(meta["version_no"]), "X-File-Source": meta["source"]})


@router.post("/{fid}/versions")
def add_version(fid: str, request: Request, body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return svc.add_version(conn, fid, body, request.app.state.data_dir)


@router.post("/{fid}/versions/{vid}/retry")
def retry_upload(fid: str, vid: int, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    return svc.retry_upload(conn, request.app.state.data_dir, fid, vid)


@router.post("/{fid}/versions/{vid}/verify")
def verify_download(fid: str, vid: int, conn: sqlite3.Connection = Depends(get_db)):
    return svc.verify_download(conn, fid, vid)


@router.delete("/{fid}/versions/{vid}/remote")
def delete_remote(fid: str, vid: int, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    return svc.delete_remote(conn, fid, vid, request.app.state.data_dir)


@router.get("/{fid}")
def get_file(fid: str, conn: sqlite3.Connection = Depends(get_db)):
    return svc.get_file(conn, fid)


# ---- WebDAV 云盘连接（密码不回显）----

@cloud_router.get("/config")
def cloud_config(conn: sqlite3.Connection = Depends(get_db)):
    return cloud_store.public_config(conn)


@cloud_router.post("/config")
@cloud_router.put("/config")
def cloud_config_save(body: dict = Body(...), conn: sqlite3.Connection = Depends(get_db)):
    return cloud_store.save_config(
        conn,
        url=body.get("url", body.get("vault_url")),
        username=body.get("username", body.get("vault_user")),
        password=body.get("password", body.get("vault_password")),
    )


@cloud_router.delete("/config")
def cloud_config_clear(conn: sqlite3.Connection = Depends(get_db)):
    return cloud_store.save_config(conn, url="", username="", password="")


@cloud_router.post("/probe")
def cloud_probe(conn: sqlite3.Connection = Depends(get_db)):
    return cloud_store.probe(conn)
