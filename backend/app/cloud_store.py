"""本机 WebDAV 云资料库连接（仅 127.0.0.1 / 用户配置地址；不内置任何真实凭据）。

密码由 Windows 凭据管理器托管，数据库仅保存引用。
"""
from __future__ import annotations

import base64
import sqlite3
import urllib.error
import urllib.request
from urllib.parse import quote, urlsplit

from .core import AppError, now_iso
from . import credentials


class CloudError(Exception):
    """云端传输失败。消息中绝不包含密码或 Authorization。"""


def _valid_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return ""
    return credentials.validate_url(url)


def get_config(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM integration_config WHERE id = 1").fetchone()
    if not row:
        return {"vault_url": "", "vault_user": "", "vault_password": ""}
    return {"vault_url": row["vault_url"] or "", "vault_user": row["vault_user"] or "",
            "vault_password": credentials.secret(row["vault_password"])}


def save_config(conn: sqlite3.Connection, url: str | None = None, username: str | None = None,
                password: str | None = None) -> dict:
    """保存 WebDAV 配置。password=None 表示不改；空串表示清空。"""
    conn.execute('BEGIN IMMEDIATE')
    cur = get_config(conn)
    nurl = cur["vault_url"] if url is None else _valid_url(url)
    nuser = cur["vault_user"] if username is None else username.strip()
    row = conn.execute('SELECT vault_password FROM integration_config WHERE id=1').fetchone()
    npass = row[0] if row else ''
    if (nurl,nuser) != (cur['vault_url'],cur['vault_user']) and password is None:
        password = ''
    if password is not None:
        npass = credentials.replace(npass, password)
    conn.execute(
        "INSERT INTO integration_config(id, vault_url, vault_user, vault_password, updated_at) "
        "VALUES(1, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET vault_url=excluded.vault_url, "
        "vault_user=excluded.vault_user, vault_password=excluded.vault_password, updated_at=excluded.updated_at",
        (nurl, nuser, npass, now_iso(conn)),
    )
    conn.commit()
    return public_config(conn)


def public_config(conn: sqlite3.Connection) -> dict:
    c = get_config(conn)
    return {"configured": bool(c["vault_url"]), "url": c["vault_url"], "username": c["vault_user"],
            "password_set": bool(c["vault_password"])}


def _auth(cfg: dict) -> str:
    raw = f'{cfg.get("vault_user", "")}:{cfg.get("vault_password", "")}'.encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _url_for(cfg: dict, path: str) -> str:
    base = cfg.get("vault_url") or ""
    return base.rstrip("/") + "/" + quote(path.lstrip("/"), safe="/")


def _request(method: str, url: str, cfg: dict, data: bytes | None = None, timeout: float = 12) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, method=method)
    if cfg.get('vault_user') and not cfg.get('vault_password'):
        raise CloudError('请为当前云库重新输入密码')
    if cfg.get('vault_password'):
        req.add_header("Authorization", _auth(cfg))
    if data is not None:
        req.add_header("Content-Type", "application/octet-stream")
    try:
        with credentials.open_request(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:  # noqa: PERF203
        raise CloudError(f"云端返回 HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        raise CloudError(f"无法连接云端：{type(reason).__name__}")


def probe(conn: sqlite3.Connection) -> dict:
    cfg = get_config(conn)
    if not cfg["vault_url"]:
        raise AppError("尚未配置云盘地址", 400, "cloud_not_configured")
    try:
        status, _ = _request("PROPFIND", cfg["vault_url"].rstrip("/") + "/", cfg, data=b"", timeout=5)
        return {"ok": True, "status": status, "message": f"连接成功（HTTP {status}）"}
    except CloudError as e:
        return {"ok": False, "status": 0, "message": str(e)}


def webdav_put(cfg: dict, path: str, data: bytes) -> dict:
    """PUT 后回读，由调用方比较 SHA-256（真实校验，不看状态码就宣布成功）。"""
    url = _url_for(cfg, path)
    # 尽量创建父目录（部分 WebDAV 服务对不存在的父目录返回 409），失败不阻塞。
    parent = path.strip("/").split("/")[:-1]
    acc = ""
    for seg in parent:
        acc += seg + "/"
        try:
            _request("MKCOL", _url_for(cfg, acc), cfg)
        except CloudError:
            pass
    status, _ = _request("PUT", url, cfg, data)
    if status not in (200, 201, 204):
        raise CloudError(f"上传失败：HTTP {status}")
    return {"status": status, "url": url}


def webdav_get(cfg: dict, path: str) -> bytes:
    status, body = _request("GET", _url_for(cfg, path), cfg)
    if status != 200:
        raise CloudError(f"下载失败：HTTP {status}")
    return body


def webdav_delete(cfg: dict, path: str) -> bool:
    try:
        status, _ = _request("DELETE", _url_for(cfg, path), cfg)
        return status in (200, 204, 404)
    except CloudError as e:
        if "404" in str(e):
            return True
        raise
