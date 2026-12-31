"""个人 / 班级私密档案馆 API。全部路由受全局登录边界保护。"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from ..services import archives as svc
from .deps import get_db

router = APIRouter(prefix="/api/archives", tags=["archives"])
docs = APIRouter(prefix="/api/archive-documents", tags=["archives"])


@router.get("")
def vaults(kind: str = "", conn=Depends(get_db)):
    return svc.list_vaults(conn, kind)


@router.post("", status_code=201)
def create_vault(request: Request, body: dict, conn=Depends(get_db)):
    return svc.create_vault(conn, body)


@router.delete("/{vault_id}")
def delete_vault(vault_id: str, conn=Depends(get_db)):
    return svc.delete_vault(conn, vault_id)


@router.post("/{vault_id}/documents", status_code=201)
async def import_document(vault_id: str, request: Request, file: UploadFile = File(...),
                          title: str = Form(""), category: str = Form("other"), tags: str = Form(""),
                          note: str = Form(""), conn=Depends(get_db)):
    # read(MAX+1) 有界：拒绝超限文件，不把任意大请求写入磁盘。
    data = await file.read(svc.MAX_BYTES + 1)
    return await run_in_threadpool(svc.create_document, conn, request.app.state.data_dir, vault_id,
                                   file.filename or "未命名", data, title, category, tags, note)


@router.get("/stats/overview")
def stats(conn=Depends(get_db)):
    return svc.stats(conn)


@docs.get("")
def documents(vault_id: str = "", q: str = "", category: str = "", conn=Depends(get_db)):
    return svc.list_documents(conn, vault_id, q, category)


@docs.get("/{doc_id}")
def document(doc_id: str, conn=Depends(get_db)):
    return svc.get_document(conn, doc_id)


@docs.patch("/{doc_id}")
def update_document(doc_id: str, body: dict, conn=Depends(get_db)):
    return svc.update_document(conn, doc_id, body)


@docs.delete("/{doc_id}")
def delete_document(doc_id: str, request: Request, conn=Depends(get_db)):
    return svc.delete_document(conn, request.app.state.data_dir, doc_id)


@docs.get("/{doc_id}/preview")
def preview(doc_id: str, request: Request, conn=Depends(get_db)):
    return svc.preview(conn, request.app.state.data_dir, doc_id)


@docs.get("/{doc_id}/pages/{number}")
def page(doc_id: str, number: int, request: Request, conn=Depends(get_db)):
    _, data = svc.page(conn, request.app.state.data_dir, doc_id, number)
    return Response(content=data, media_type="image/png", headers={
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "Cache-Control": "private, no-store",
    })


@docs.get("/{doc_id}/content")
def content(doc_id: str, request: Request, inline: int = 0, conn=Depends(get_db)):
    path, row = svc.original(conn, request.app.state.data_dir, doc_id)
    # 仅经过格式白名单、魔数校验的位图可 inline；Office、PDF 等一律作为附件。
    disposition = "inline" if inline and row["preview_kind"] == "image" else "attachment"
    cd = f"{disposition}; filename*=UTF-8''{quote(row['filename'])}"
    return Response(content=path.read_bytes(), media_type=row["mime"], headers={
        "Content-Disposition": cd, "X-Content-SHA256": row["sha256"],
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
        "Cache-Control": "private, no-store",
    })
