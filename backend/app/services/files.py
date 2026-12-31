"""云资料库：资料记录 F-0001、多版本、WebDAV 上传/下载/校验与状态轨迹。"""
from __future__ import annotations

import base64
import binascii
import hashlib
import mimetypes
import sqlite3
from pathlib import Path

from .. import cloud_store
from ..core import (AppError, jdump, jloads, next_record_id, norm_tags, now_iso,
                    register_record, scope_sql, touch_record)
from ..serializers import create_link, links_for

STATE_LABEL = {"pending": "待上传", "uploading": "传输中", "synced": "已同步", "failed": "上传失败"}


def _decode(content_base64: str) -> bytes:
    if not isinstance(content_base64, str) or not content_base64.strip():
        raise AppError("缺少文件内容 content_base64", 400, "invalid_file")
    s = content_base64.strip()
    if s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1]
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise AppError("文件内容不是有效的 base64", 400, "invalid_file")
    if len(raw) > 20 * 1024 * 1024:
        raise AppError("文件超过 20MB 上限", 400, "invalid_file")
    return raw


def _blob_rel(file_id: str, version_no: int) -> str:
    return f"blobs/{file_id}/v{version_no}.bin"


def _write_blob(data_dir, file_id: str, version_no: int, raw: bytes) -> str:
    rel = _blob_rel(file_id, version_no)
    p = Path(data_dir) / rel
    if not p.resolve().is_relative_to((Path(data_dir) / 'blobs').resolve()):
        raise AppError('本地副本路径无效')
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        # An older backup may reuse the same numeric version. Keep both raw copies.
        rel = f"blobs/{file_id}/v{version_no}-{hashlib.sha256(raw).hexdigest()}.bin"
        p = Path(data_dir) / rel
        if p.exists() and _read_blob(data_dir,rel)==raw:
            return rel
    with p.open('xb') as dest:
        dest.write(raw)
    return rel


def _read_blob(data_dir, rel: str) -> bytes | None:
    if not rel:
        return None
    p = (Path(data_dir) / rel).resolve()
    if not p.is_relative_to((Path(data_dir) / 'blobs').resolve()):
        raise AppError('本地副本路径无效')
    return p.read_bytes() if p.is_file() else None


def version_out(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "version_no": row["version_no"], "sha256": row["sha256"], "size": row["size"],
            "mime": row["mime"], "state": row["state"], "state_label": STATE_LABEL.get(row["state"], row["state"]),
            "attempts": row["attempts"], "error": row["error"] or "", "remote_path": row["remote_path"] or "",
            "uploaded_at": row["uploaded_at"], "verified_at": row["verified_at"], "created_at": row["created_at"]}


def _versions(conn: sqlite3.Connection, file_id: str) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM file_versions WHERE file_id = ? ORDER BY version_no", (file_id,)).fetchall()


def file_out(conn: sqlite3.Connection, row: sqlite3.Row, with_links: bool = True) -> dict:
    vs = _versions(conn, row["id"])
    latest = vs[-1] if vs else None
    out = {"id": row["id"], "kind": "file", "name": row["name"], "mime": row["mime"],
           "size": row["size"], "subject": row["subject"] or "", "tags": jloads(row["tags"], []),
           "description": row["description"] or "", "created_at": row["created_at"],
           "updated_at": row["updated_at"], "is_sample": bool(_is_sample(conn, row["id"])),
           "version_count": len(vs), "current_version": latest["version_no"] if latest else 0,
           "state": latest["state"] if latest else "pending",
           "state_label": STATE_LABEL.get(latest["state"], latest["state"]) if latest else "待上传",
           "versions": [version_out(v) for v in vs]}
    if with_links:
        out["links"] = links_for(conn, row["id"])
    return out


def _is_sample(conn: sqlite3.Connection, rec_id: str) -> bool:
    r = conn.execute("SELECT is_sample FROM records WHERE id = ?", (rec_id,)).fetchone()
    return bool(r["is_sample"]) if r else False


def _row(conn: sqlite3.Connection, file_id: str) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if not r:
        raise AppError(f"资料不存在：{file_id}", 404, "not_found")
    return r


def get_file(conn: sqlite3.Connection, file_id: str) -> dict:
    return file_out(conn, _row(conn, file_id))


def list_files(conn: sqlite3.Connection, scope: str = "real", subject: str | None = None,
               tag: str | None = None, q: str | None = None, linked_id: str | None = None,
               limit: int = 200) -> dict:
    sql = ("SELECT f.* FROM files f JOIN records r ON r.id = f.id WHERE " + scope_sql(scope))
    params: list = []
    if subject:
        sql += " AND f.subject = ?"
        params.append(subject)
    rows = conn.execute(sql + " ORDER BY f.created_at DESC, f.id DESC", params).fetchall()
    out = []
    qq = (q or "").strip().lower()
    for r in rows:
        tags = jloads(r["tags"], [])
        if tag and tag not in tags:
            continue
        if qq:
            blob = " ".join([r["name"] or "", r["subject"] or "", r["description"] or "",
                             " ".join(tags)]).lower()
            if qq not in blob:
                continue
        if linked_id:
            related = {l["other_id"] for l in links_for(conn, r["id"])}
            if linked_id not in related:
                continue
        out.append(file_out(conn, r, with_links=bool(linked_id)))
    out = out[: max(0, int(limit))]
    return {"items": out, "total": len(out), "scope": scope}


def _transfer(conn: sqlite3.Connection, file_id: str, version_id: int, state: str, message: str) -> None:
    conn.execute("INSERT INTO transfers(file_id, version_id, state, message, created_at) VALUES(?,?,?,?,?)",
                 (file_id, version_id, state, message, now_iso(conn)))


def attempt_upload(conn: sqlite3.Connection, data_dir, file_id: str, version_id: int) -> sqlite3.Row:
    """尽力上传一次：状态依次 待上传→传输中→已同步/上传失败，并留下每一步轨迹。"""
    v = conn.execute("SELECT * FROM file_versions WHERE id = ? AND file_id = ?", (version_id, file_id)).fetchone()
    if not v:
        raise AppError("资料版本不存在", 404, "not_found")
    if v["state"] == "synced":
        return v
    cfg = cloud_store.get_config(conn)
    attempts = int(v["attempts"]) + 1
    conn.execute("UPDATE file_versions SET state='uploading', attempts=?, error='' WHERE id = ?", (attempts, version_id))
    _transfer(conn, file_id, version_id, "uploading", f"第 {attempts} 次上传：传输中")
    conn.commit()
    if not cfg.get("vault_url"):
        conn.execute("UPDATE file_versions SET state='failed', error=? WHERE id = ?",
                     ("尚未配置云盘，无法上传", version_id))
        _transfer(conn, file_id, version_id, "failed", "尚未配置云盘，无法上传")
        conn.commit()
        return conn.execute("SELECT * FROM file_versions WHERE id = ?", (version_id,)).fetchone()
    raw = _read_blob(data_dir, v["local_path"])
    if raw is None or hashlib.sha256(raw).hexdigest()!=v['sha256']:
        msg='本地副本缺失或校验不符，未上传'
        conn.execute("UPDATE file_versions SET state='failed', error=? WHERE id = ?", (msg, version_id))
        _transfer(conn, file_id, version_id, "failed", msg)
        conn.commit()
        return conn.execute("SELECT * FROM file_versions WHERE id = ?", (version_id,)).fetchone()
    remote = f"startrail/{file_id}/v{v['version_no']}-{v['sha256'][:12]}.bin"
    try:
        cloud_store.webdav_put(cfg, remote, raw)
        got = cloud_store.webdav_get(cfg, remote)
        got_sha = hashlib.sha256(got).hexdigest()
        if got_sha != v["sha256"]:
            msg = "校验失败：云端副本 SHA-256 与本地不一致"
            conn.execute("UPDATE file_versions SET state='failed', error=?, remote_path=? WHERE id = ?",
                         (msg, remote, version_id))
            _transfer(conn, file_id, version_id, "failed", msg)
        else:
            ts = now_iso(conn)
            conn.execute("UPDATE file_versions SET state='synced', error='', remote_path=?, uploaded_at=?, verified_at=? WHERE id = ?",
                         (remote, ts, ts, version_id))
            _transfer(conn, file_id, version_id, "synced", "上传完成，SHA-256 校验一致")
        conn.commit()
    except cloud_store.CloudError as e:
        msg = str(e)
        conn.execute("UPDATE file_versions SET state='failed', error=? WHERE id = ?", (msg, version_id))
        _transfer(conn, file_id, version_id, "failed", msg)
        conn.commit()
    return conn.execute("SELECT * FROM file_versions WHERE id = ?", (version_id,)).fetchone()


def create_file(conn: sqlite3.Connection, data: dict, data_dir, is_sample: bool = False) -> dict:
    from .events import validate_related
    conn.execute('BEGIN IMMEDIATE')
    validate_related(conn,dict(attendee_ids=data.get('person_ids'),grade_id=data.get('grade_id')),is_sample)
    name = (data.get("name") or "").strip()
    if not name:
        raise AppError("资料名称不能为空")
    raw = _decode(data.get("content_base64"))
    mime = (data.get("mime") or "").strip() or mimetypes.guess_type(name)[0] or "application/octet-stream"
    subject = (data.get("subject") or "").strip()
    tags = norm_tags(data.get("tags") or [])
    grade_id = data.get("grade_id") or None
    if grade_id:
        g = conn.execute("SELECT * FROM grades WHERE id = ?", (grade_id,)).fetchone()
        if not g:
            raise AppError(f"成绩记录不存在：{grade_id}", 404, "not_found")
        if not subject:
            subject = g["subject"]
        if not tags:
            tags = jloads(g["tags"], [])
    person_ids = [p for p in (data.get("person_ids") or []) if p]
    for p in person_ids:
        if not conn.execute("SELECT 1 FROM records WHERE id = ? AND kind = 'person'", (p,)).fetchone():
            raise AppError(f"人物不存在：{p}", 404, "not_found")

    fid = next_record_id(conn, "file")
    ts = now_iso(conn)
    register_record(conn, fid, "file", is_sample)
    conn.execute("INSERT INTO files(id, name, mime, size, subject, tags, description, created_at, updated_at) "
                 "VALUES(?,?,?,?,?,?,?,?,?)",
                 (fid, name, mime, len(raw), subject, jdump(tags), data.get("description") or "", ts, ts))
    if grade_id:
        create_link(conn, fid, grade_id, 'grade', '成绩资料', commit=False)
    for pid in person_ids:
        create_link(conn, fid, pid, 'related', '相关资料', commit=False)
    sha = hashlib.sha256(raw).hexdigest()
    rel = _write_blob(data_dir, fid, 1, raw)
    cur = conn.execute(
        "INSERT INTO file_versions(file_id, version_no, sha256, size, mime, state, attempts, error, remote_path, local_path, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (fid, 1, sha, len(raw), mime, "pending", 0, "", "", rel, ts))
    vid = int(cur.lastrowid)
    conn.commit()
    attempt_upload(conn, data_dir, fid, vid)
    return get_file(conn, fid)


def add_version(conn: sqlite3.Connection, file_id: str, data: dict, data_dir) -> dict:
    conn.execute('BEGIN IMMEDIATE')
    row = _row(conn, file_id)
    raw = _decode(data.get("content_base64"))
    mime = (data.get("mime") or "").strip() or row["mime"] or mimetypes.guess_type(row["name"])[0] or "application/octet-stream"
    last = conn.execute("SELECT COALESCE(MAX(version_no),0) AS n FROM file_versions WHERE file_id = ?", (file_id,)).fetchone()
    vno = int(last["n"]) + 1
    sha = hashlib.sha256(raw).hexdigest()
    rel = _write_blob(data_dir, file_id, vno, raw)
    ts = now_iso(conn)
    cur = conn.execute(
        "INSERT INTO file_versions(file_id, version_no, sha256, size, mime, state, attempts, error, remote_path, local_path, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (file_id, vno, sha, len(raw), mime, "pending", 0, "", "", rel, ts))
    vid = int(cur.lastrowid)
    conn.execute("UPDATE files SET size=?, mime=?, updated_at=? WHERE id = ?", (len(raw), mime, ts, file_id))
    touch_record(conn, file_id)
    conn.commit()
    attempt_upload(conn, data_dir, file_id, vid)
    return get_file(conn, file_id)


def retry_upload(conn: sqlite3.Connection, data_dir, file_id: str, version_id: int) -> dict:
    v = conn.execute("SELECT * FROM file_versions WHERE id = ? AND file_id = ?", (version_id, file_id)).fetchone()
    if not v:
        raise AppError("资料版本不存在", 404, "not_found")
    if v["state"] == "synced":
        return get_file(conn, file_id)
    attempt_upload(conn, data_dir, file_id, version_id)
    return get_file(conn, file_id)


def download(conn: sqlite3.Connection, data_dir, file_id: str, version_id: int | None = None) -> tuple[bytes, dict]:
    row = _row(conn, file_id)
    if version_id is None:
        v = conn.execute("SELECT * FROM file_versions WHERE file_id = ? ORDER BY version_no DESC LIMIT 1", (file_id,)).fetchone()
    else:
        v = conn.execute("SELECT * FROM file_versions WHERE id = ? AND file_id = ?", (version_id, file_id)).fetchone()
    if not v:
        raise AppError("资料版本不存在", 404, "not_found")
    cfg = cloud_store.get_config(conn)
    data = None
    source = "local"
    if cfg.get("vault_url") and v["remote_path"] and v["state"] == "synced":
        try:
            data = cloud_store.webdav_get(cfg, v["remote_path"])
            source = "cloud"
            if hashlib.sha256(data).hexdigest() != v["sha256"]:
                raise AppError("校验失败：云端下载内容与 SHA-256 不一致", 409, "checksum_mismatch")
        except cloud_store.CloudError:
            data = None
    if data is None:
        data = _read_blob(data_dir, v["local_path"])
    if data is None:
        raise AppError("资料内容不可用（本地副本缺失且云端不可达）", 404, "not_found")
    if hashlib.sha256(data).hexdigest()!=v['sha256']:
        raise AppError('本地资料与版本校验值不符，请检查备份。',409,'checksum_mismatch')
    return data, {"file_id": file_id, "version_no": v["version_no"], "mime": v["mime"], "name": row["name"],
                  "source": source, "sha256": v["sha256"]}


def verify_download(conn: sqlite3.Connection, file_id: str, version_id: int | None = None) -> dict:
    """只读云端副本并校验 SHA-256（不宣布未验证的成功）。"""
    v = None
    if version_id is None:
        v = conn.execute("SELECT * FROM file_versions WHERE file_id = ? ORDER BY version_no DESC LIMIT 1", (file_id,)).fetchone()
    else:
        v = conn.execute("SELECT * FROM file_versions WHERE id = ? AND file_id = ?", (version_id, file_id)).fetchone()
    if not v:
        raise AppError("资料版本不存在", 404, "not_found")
    cfg = cloud_store.get_config(conn)
    if not cfg.get("vault_url"):
        return {"ok": False, "message": "尚未配置云盘，无法验证云端下载", "file_id": file_id, "version_no": v["version_no"]}
    try:
        got = cloud_store.webdav_get(cfg, v["remote_path"])
        ok = hashlib.sha256(got).hexdigest() == v["sha256"]
        if ok:
            conn.execute("UPDATE file_versions SET verified_at=?, error='' WHERE id = ?", (now_iso(conn), v["id"]))
            conn.commit()
            return {"ok": True, "message": "云端副本下载校验一致", "file_id": file_id,
                    "version_no": v["version_no"], "sha256": v["sha256"], "size": len(got)}
        conn.execute("UPDATE file_versions SET state='failed', error=? WHERE id = ?",
                     ("校验失败：云端副本 SHA-256 与本地不一致", v["id"]))
        conn.commit()
        return {"ok": False, "message": "校验失败：云端副本 SHA-256 与本地不一致", "file_id": file_id, "version_no": v["version_no"]}
    except cloud_store.CloudError as e:
        return {"ok": False, "message": str(e), "file_id": file_id, "version_no": v["version_no"]}


def delete_remote(conn: sqlite3.Connection, file_id: str, version_id: int, data_dir) -> dict:
    v = conn.execute("SELECT * FROM file_versions WHERE id = ? AND file_id = ?", (version_id, file_id)).fetchone()
    if not v:
        raise AppError("资料版本不存在", 404, "not_found")
    cfg = cloud_store.get_config(conn)
    if not cfg.get('vault_url') or not v['remote_path']:
        raise AppError('请先连接原云库并确认该版本已同步。',409,'not_connected')
    local = _read_blob(data_dir,v['local_path'])
    if local is None or hashlib.sha256(local).hexdigest()!=v['sha256']:
        raise AppError('本机缺少校验一致的原件，已保留云端副本。请先恢复资料目录 blobs。',409,'no_local_copy')
    try:
        if not cloud_store.webdav_delete(cfg, v["remote_path"]):
            raise cloud_store.CloudError('云库未确认删除')
    except cloud_store.CloudError as e:
        raise AppError(f"删除云端副本失败：{e}", 502, "cloud_error")
    conn.execute("UPDATE file_versions SET state='pending', remote_path='', uploaded_at=NULL, verified_at=NULL WHERE id = ?", (version_id,))
    _transfer(conn, file_id, version_id, "pending", "已删除云端副本，本地记录保留")
    conn.commit()
    return get_file(conn, file_id)
