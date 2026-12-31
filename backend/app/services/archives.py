"""星轨 · 私密档案馆。

原文只写入 ``data/archives``，不进入资料库的 files/blobs、WebDAV、检索、AI 或 MCP。
个人馆与班级馆共享同一套严格的登录边界；原文、预览与下载也必须经过该边界。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from ..core import AppError, jloads, jdump, norm_tags, now_iso

MAX_BYTES = 25 * 1024 * 1024
CATEGORIES = {"study": "学习资料", "notes": "课堂笔记", "exam": "试卷作业", "certificate": "证书证明", "other": "其他"}
KINDS = {"personal", "class"}
MIMES = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "txt": "text/plain",
    "md": "text/markdown",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "webp": "image/webp", "gif": "image/gif", "bmp": "image/bmp", "avif": "image/avif",
    "tif": "image/tiff", "tiff": "image/tiff", "heic": "image/heic", "heif": "image/heif",
}
IMAGE_KINDS = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "avif"}
ALLOWED = set(MIMES)
_NAME_BAD = re.compile(r"[\x00-\x1f\x7f]")
_page_lock = threading.Lock()


def _root(data_dir: Path) -> Path:
    return Path(data_dir) / "archives"


def _safe_child(root: Path, rel: str) -> Path:
    base = root.resolve()
    target = (base / rel).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise AppError("存储路径异常。", 400, "invalid_archive_path")
    return target


def _next_id(conn: sqlite3.Connection, prefix: str) -> str:
    row = conn.execute("SELECT next_value FROM counters WHERE prefix = ?", (prefix,)).fetchone()
    n = (row["next_value"] if row else 0) + 1
    conn.execute("INSERT INTO counters(prefix,next_value) VALUES(?,?) ON CONFLICT(prefix) DO UPDATE SET next_value=excluded.next_value", (prefix, n))
    return f"{prefix}-{n:04d}"


def _audit(conn, action: str, vault_id: str = "", doc_id: str = "", detail: str = "") -> None:
    conn.execute("INSERT INTO archive_audit(at,action,vault_id,document_id,detail) VALUES(?,?,?,?,?)",
                 (now_iso(conn), action, vault_id, doc_id, detail[:240]))


def _vault(conn, vault_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM archive_vaults WHERE id=?", (vault_id,)).fetchone()
    if not row:
        raise AppError("未找到这个档案馆，可能已被移除。", 404, "archive_vault_not_found")
    return row


def _vault_out(row: sqlite3.Row) -> dict:
    return dict(id=row["id"], kind=row["kind"], name=row["name"], description=row["description"],
                created_at=row["created_at"], updated_at=row["updated_at"])


def list_vaults(conn: sqlite3.Connection, kind: str = "") -> dict:
    if kind and kind not in KINDS:
        raise AppError("档案馆类型无效。", 422, "invalid_archive_kind")
    # 首次使用自动准备个人馆；班级馆由用户主动创建。
    if not conn.execute("SELECT 1 FROM archive_vaults WHERE kind='personal'").fetchone():
        ts = now_iso(conn)
        conn.execute("INSERT INTO archive_vaults(id,kind,name,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (_next_id(conn, "AV"), "personal", "我的档案馆", "收藏只属于你的原件、笔记与成长凭证。", ts, ts))
        conn.commit()
    rows = conn.execute("SELECT * FROM archive_vaults WHERE (?='' OR kind=?) ORDER BY kind='class', created_at, id", (kind, kind)).fetchall()
    out = []
    for row in rows:
        d = _vault_out(row)
        stat = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS total FROM archive_documents WHERE vault_id=?", (row["id"],)).fetchone()
        d.update(count=stat["n"], total_bytes=stat["total"])
        out.append(d)
    return {"vaults": out, "total_vaults": len(out)}


def create_vault(conn: sqlite3.Connection, body: dict) -> dict:
    kind = str(body.get("kind", "personal"))
    if kind not in KINDS:
        raise AppError("请选择个人档案馆或班级档案馆。", 422, "invalid_archive_kind")
    name = _text(body.get("name"), 1, 30, "档案馆名称须为 1–30 个字符。")
    description = _text(body.get("description", ""), 0, 160, "馆藏说明不能超过 160 个字符。")
    if name in (".", "..") or _NAME_BAD.search(name):
        raise AppError("档案馆名称含不支持的控制字符。", 422, "invalid_archive_name")
    ts = now_iso(conn)
    try:
        with conn:
            vid = _next_id(conn, "AV")
            conn.execute("INSERT INTO archive_vaults(id,kind,name,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                         (vid, kind, name, description, ts, ts))
            _audit(conn, "vault.create", vid, detail=kind)
    except sqlite3.IntegrityError:
        raise AppError("这个类型的档案馆中已有同名空间，请换一个名称。", 409, "archive_vault_exists")
    return dict(_vault_out(_vault(conn, vid)), count=0, total_bytes=0)


def delete_vault(conn: sqlite3.Connection, vault_id: str) -> dict:
    _vault(conn, vault_id)
    count = conn.execute("SELECT COUNT(*) FROM archive_documents WHERE vault_id=?", (vault_id,)).fetchone()[0]
    if count:
        raise AppError("档案馆中仍有资料，请先逐份删除或移出后再删除该馆。", 409, "archive_vault_not_empty")
    with conn:
        conn.execute("DELETE FROM archive_vaults WHERE id=?", (vault_id,))
        _audit(conn, "vault.delete", vault_id)
    return {"deleted": vault_id}


def _text(value, lo: int, hi: int, message: str) -> str:
    s = str(value or "").strip()
    if not lo <= len(s) <= hi:
        raise AppError(message, 422, "invalid_archive_metadata")
    return s


def _doc_out(row: sqlite3.Row) -> dict:
    return dict(id=row["id"], vault_id=row["vault_id"], title=row["title"], filename=row["filename"],
                ext=row["ext"], mime=row["mime"], size=row["size"], sha256=row["sha256"],
                category=row["category"], category_label=CATEGORIES.get(row["category"], "其他"),
                tags=jloads(row["tags"], []), note=row["note"], preview_kind=row["preview_kind"],
                page_count=row["page_count"], created_at=row["created_at"], updated_at=row["updated_at"])


def _doc(conn, doc_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM archive_documents WHERE id=?", (doc_id,)).fetchone()
    if not row:
        raise AppError("未找到这份馆藏资料，可能已被移除。", 404, "archive_document_not_found")
    return row


def list_documents(conn, vault_id: str = "", q: str = "", category: str = "") -> dict:
    if vault_id:
        _vault(conn, vault_id)
    if category and category not in CATEGORIES:
        raise AppError("资料分类无效。", 422, "invalid_archive_category")
    sql = "SELECT * FROM archive_documents WHERE 1=1"
    args: list = []
    if vault_id:
        sql += " AND vault_id=?"
        args.append(vault_id)
    if category:
        sql += " AND category=?"
        args.append(category)
    q = str(q or "").strip()[:80]
    if q:
        needle = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (title LIKE ? ESCAPE '\\' OR filename LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\')"
        args += [needle] * 4
    sql += " ORDER BY datetime(created_at) DESC, id DESC"
    rows = conn.execute(sql, args).fetchall()
    return {"documents": [_doc_out(r) for r in rows], "total": len(rows)}


def _filename(filename: str) -> str:
    name = str(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = _NAME_BAD.sub("", name).strip()
    if not name or name in (".", ".."):
        raise AppError("请选择要导入的文件。", 422, "invalid_archive_filename")
    if len(name) > 180:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:170] if dot else name[:180]) + (dot + ext if dot else "")
    return name


def _check_zip(data: bytes) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        infos = zf.infolist()
        if len(infos) > 6000 or sum(i.file_size for i in infos) > 250 * 1024 * 1024:
            raise AppError("文档内部体积异常，已拒绝导入。", 422, "archive_document_too_complex")
        if any(i.flag_bits & 1 for i in infos):
            raise AppError("不支持加密的 Office 文档，请先解除密码保护。", 422, "archive_encrypted_document")
    except zipfile.BadZipFile:
        raise AppError("文件内容与 Word / Excel 格式不符，请检查是否损坏。", 422, "archive_magic_mismatch")
    return zf


def _validate_content(ext: str, data: bytes) -> None:
    bad = lambda: AppError(f"文件内容与 .{ext} 扩展名不符，或文件已损坏。", 422, "archive_magic_mismatch")
    if ext == "pdf":
        if not data.startswith(b"%PDF-"): raise bad()
    elif ext in ("docx", "xlsx"):
        with _check_zip(data):
            pass
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if ext == "docx" and "[Content_Types].xml" not in names or ext == "docx" and "word/document.xml" not in names:
                    raise bad()
                if ext == "xlsx" and "[Content_Types].xml" not in names or ext == "xlsx" and "xl/workbook.xml" not in names:
                    raise bad()
        except (zipfile.BadZipFile, KeyError):
            raise bad()
    elif ext in ("doc", "xls"):
        if not data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")): raise bad()
    elif ext == "png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"): raise bad()
    elif ext == "jpg" or ext == "jpeg":
        if not data.startswith(b"\xff\xd8\xff"): raise bad()
    elif ext == "gif":
        if not data.startswith((b"GIF87a", b"GIF89a")): raise bad()
    elif ext == "webp":
        if not (len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"): raise bad()
    elif ext == "bmp":
        if not data.startswith(b"BM"): raise bad()
    elif ext == "tif" or ext == "tiff":
        if not data.startswith((b"II*\x00", b"MM\x00*")): raise bad()
    elif ext in ("avif", "heic", "heif"):
        if len(data) < 16 or data[4:8] != b"ftyp": raise bad()
    elif ext in ("txt", "md", "csv"):
        if b"\x00" in data[:4096]: raise bad()


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _docx_preview(data: bytes) -> dict:
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        doc = Document(io.BytesIO(data))
        blocks: list[dict] = []
        truncated = False
        for child in doc.element.body.iterchildren():
            if child.tag.endswith("}p"):
                p = Paragraph(child, doc)
                text = p.text.strip()
                if not text:
                    continue
                style = (p.style.name if p.style is not None else "") or ""
                low = style.lower()
                if low.startswith("heading") or low.startswith("标题"):
                    digits = re.findall(r"\d+", style)
                    level = min(3, int(digits[0])) if digits else 2
                    blocks.append({"type": "heading", "level": level, "text": text[:4000]})
                elif "list" in low or low.startswith("列表"):
                    blocks.append({"type": "list", "text": text[:4000]})
                else:
                    blocks.append({"type": "paragraph", "text": text[:12000]})
            elif child.tag.endswith("}tbl"):
                t = Table(child, doc)
                rows = []
                for ri, row in enumerate(t.rows):
                    if ri >= 160:
                        truncated = True
                        break
                    rows.append([c.text.strip()[:1500] for c in row.cells[:24]])
                if rows:
                    blocks.append({"type": "table", "rows": rows})
            if len(blocks) >= 520:
                truncated = True
                break
        return {"kind": "docx", "blocks": blocks, "truncated": truncated, "format": "安全文本与表格预览"}
    except Exception as exc:
        raise AppError("Word 文档无法解析，原文仍可下载。", 422, "archive_preview_failed")


def _cell(v):
    if v is None: return ""
    if isinstance(v, bool): return "是" if v else "否"
    if hasattr(v, "hour"): return v.isoformat(sep=" ")
    if hasattr(v, "isoformat"): return v.isoformat()
    if isinstance(v, float):
        if v.is_integer(): return str(int(v))
        return f"{v:.10g}"
    s = str(v)
    return s[:1500]


def _xlsx_preview(data: bytes) -> dict:
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = []
        truncated = False
        try:
            if len(wb.worksheets) > 6:
                truncated = True
            for ws in wb.worksheets[:6]:
                rows = []
                max_col = min(int(ws.max_column or 1), 40)
                max_row = min(int(ws.max_row or 1), 250)
                if (ws.max_row or 0) > 250 or (ws.max_column or 0) > 40:
                    truncated = True
                for row in ws.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col, values_only=True):
                    cells = [_cell(v) for v in row]
                    while cells and cells[-1] == "":
                        cells.pop()
                    rows.append(cells)
                while rows and not any(rows[-1]):
                    rows.pop()
                sheets.append({"name": ws.title[:60], "rows": rows, "row_count": ws.max_row or 0, "column_count": ws.max_column or 0})
        finally:
            wb.close()
        return {"kind": "xlsx", "sheets": sheets, "truncated": truncated, "format": "安全表格预览"}
    except Exception:
        raise AppError("Excel 文档无法解析，原文仍可下载。", 422, "archive_preview_failed")


def _csv_preview(data: bytes) -> dict:
    text = None
    for enc in ("utf-8-sig", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise AppError("CSV 编码无法识别，请转为 UTF-8 后重试。", 422, "archive_preview_failed")
    rows, truncated = [], False
    try:
        for i, row in enumerate(csv.reader(io.StringIO(text))):
            if i >= 250:
                truncated = True
                break
            rows.append([str(c)[:1500] for c in row[:40]])
            if any(len(r) > 40 for r in [row]):
                truncated = True
    except csv.Error:
        raise AppError("CSV 内容无法解析。", 422, "archive_preview_failed")
    return {"kind": "xlsx", "sheets": [{"name": "CSV", "rows": rows, "row_count": len(rows), "column_count": max((len(r) for r in rows), default=0)}],
            "truncated": truncated, "format": "表格预览"}


def _text_preview(ext: str, data: bytes) -> dict:
    text = None
    for enc in ("utf-8-sig", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise AppError("文本编码无法识别，请转为 UTF-8 后重试。", 422, "archive_preview_failed")
    cut = len(text) > 180000
    return {"kind": "text", "content": text[:180000], "truncated": cut, "ext": ext, "format": "纯文本预览"}


def _pdf_open(path: Path):
    try:
        import fitz
        doc = fitz.open(str(path))
        return doc
    except Exception:
        return None


def _pdf_info(path: Path) -> tuple[int, bool]:
    doc = _pdf_open(path)
    if doc is None:
        return 0, False
    try:
        return (0, True) if doc.needs_pass else (len(doc), False)
    finally:
        doc.close()


def _find_soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    for candidate in (r"C:\Program Files\LibreOffice\program\soffice.com", r"C:\Program Files\LibreOffice\program\soffice.exe", "/usr/bin/libreoffice", "/usr/bin/soffice"):
        if Path(candidate).is_file():
            return candidate
    return None


def _legacy_pdf(data: bytes, ext: str, docdir: Path) -> Path | None:
    """可选：仅旧式 .doc/.xls 借隔离的 LibreOffice 用户配置转换一份只读预览。

    没有 LibreOffice 时不影响导入或下载。源文件从不修改，不执行宏。
    """
    exe = _find_soffice()
    if not exe:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="convert-", dir=str(docdir)))
    try:
        src = tmp / f"source.{ext}"
        src.write_bytes(data)
        out = tmp / "out"
        out.mkdir()
        profile = (tmp / "profile").resolve().as_uri()
        target = "writer_pdf_Export" if ext == "doc" else "calc_pdf_Export"
        cmd = [exe, "--headless", "--nologo", "--nodefault", "--nolockcheck", "--nofirststartwizard",
               f"-env:UserInstallation={profile}", "--convert-to", f"pdf:{target}", "--outdir", str(out), str(src)]
        kw = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45, check=False)
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(cmd, **kw)
        produced = out / "source.pdf"
        if produced.is_file() and produced.read_bytes().startswith(b"%PDF-"):
            final = docdir / "preview.pdf"
            shutil.copyfile(produced, final)
            return final
        return None
    except Exception:
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _build_preview(ext: str, data: bytes, docdir: Path) -> tuple[str, int, str]:
    """返回 preview_kind, page_count, preview_rel。预览是可重建缓存。"""
    if ext == "pdf":
        doc = _pdf_open(docdir / "source.pdf")
        if doc is None:
            return "none", 0, ""
        try:
            if doc.needs_pass:
                return "none", 0, ""
            pages = len(doc)
        finally:
            doc.close()
        _write_json(docdir / "preview.json", {"kind": "pdf", "page_count": pages, "format": "PDF 逐页星图预览"})
        return "pdf", pages, "preview.json"
    if ext == "docx":
        _write_json(docdir / "preview.json", _docx_preview(data))
        return "docx", 0, "preview.json"
    if ext == "xlsx":
        _write_json(docdir / "preview.json", _xlsx_preview(data))
        return "xlsx", 0, "preview.json"
    if ext == "csv":
        _write_json(docdir / "preview.json", _csv_preview(data))
        return "xlsx", 0, "preview.json"
    if ext in ("txt", "md"):
        _write_json(docdir / "preview.json", _text_preview(ext, data))
        return "text", 0, "preview.json"
    if ext in ("doc", "xls"):
        out = _legacy_pdf(data, ext, docdir)
        if out:
            pages, encrypted = _pdf_info(out)
            if pages and not encrypted:
                _write_json(docdir / "preview.json", {"kind": "pdf", "page_count": pages, "format": "旧版 Office · PDF 兼容预览"})
                return "pdf", pages, "preview.pdf"
        return "none", 0, ""
    if ext in IMAGE_KINDS:
        _write_json(docdir / "preview.json", {"kind": "image", "mime": MIMES[ext], "format": "原始图像"})
        return "image", 1, "preview.json"
    if ext in ("tif", "tiff"):
        try:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = 90_000_000
            with Image.open(io.BytesIO(data)) as im:
                im.seek(0)
                im = im.convert("RGB")
                im.thumbnail((1800, 2600))
                im.save(docdir / "page-0001.png", format="PNG", optimize=True)
            _write_json(docdir / "preview.json", {"kind": "raster", "page_count": 1, "format": "TIFF 首页转码预览"})
            return "raster", 1, "preview.json"
        except Exception:
            return "none", 0, ""
    return "none", 0, ""


def create_document(conn, data_dir: Path, vault_id: str, filename: str, data: bytes,
                    title: str = "", category: str = "other", tags="", note: str = "") -> dict:
    vault = _vault(conn, vault_id)
    filename = _filename(filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise AppError("暂不支持该格式。可导入 PDF、Word（.docx/.doc）、Excel（.xlsx/.xls/.csv）、常见图片（PNG/JPEG/WebP/GIF/BMP/AVIF/TIFF/HEIC）及 TXT/Markdown。", 422, "archive_format_not_allowed")
    if not data:
        raise AppError("不能导入空文件。", 422, "archive_empty_file")
    if len(data) > MAX_BYTES:
        raise AppError("单个文件最多 25 MB，请压缩或拆分后重试。", 413, "archive_file_too_large")
    _validate_content(ext, data)
    category = str(category or "other")
    if category not in CATEGORIES:
        raise AppError("资料分类无效。", 422, "invalid_archive_category")
    clean_title = str(title or "").strip() or filename.rsplit(".", 1)[0][:120]
    clean_title = _text(clean_title, 1, 120, "资料标题须为 1–120 个字符。")
    if _NAME_BAD.search(clean_title):
        raise AppError("资料标题含不支持的控制字符。", 422, "invalid_archive_metadata")
    clean_tags = norm_tags(tags)[:12]
    for t in clean_tags:
        if len(t) > 24 or _NAME_BAD.search(t):
            raise AppError("每个标签最多 24 个字符，请去掉控制字符。", 422, "invalid_archive_metadata")
    clean_note = str(note or "").strip()
    if len(clean_note) > 1000:
        raise AppError("备注不能超过 1000 个字符。", 422, "invalid_archive_metadata")
    sha = hashlib.sha256(data).hexdigest()
    duplicate = conn.execute("SELECT id,title FROM archive_documents WHERE vault_id=? AND sha256=?", (vault_id, sha)).fetchone()
    if duplicate:
        raise AppError(f"这个馆中已有相同内容的资料「{duplicate['title']}」，未重复导入。", 409, "archive_duplicate")

    root = _root(data_dir)
    doc_id = _next_id(conn, "AD")
    rel_dir = f"{vault['id']}/{doc_id}"
    docdir = _safe_child(root, rel_dir)
    docdir.mkdir(parents=True, exist_ok=False)
    try:
        original = docdir / f"source.{ext}"
        original.write_bytes(data)
        kind, pages, preview_rel = _build_preview(ext, data, docdir)
        ts = now_iso(conn)
        with conn:
            conn.execute("INSERT INTO archive_documents(id,vault_id,title,filename,ext,mime,size,sha256,storage_rel,preview_rel,category,tags,note,preview_kind,page_count,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (doc_id, vault_id, clean_title, filename, ext, MIMES[ext], len(data), sha,
                          f"{rel_dir}/source.{ext}", f"{rel_dir}/{preview_rel}" if preview_rel else "", category,
                          jdump(clean_tags), clean_note, kind, pages, ts, ts))
            _audit(conn, "document.import", vault_id, doc_id, f"{ext} · {len(data)} bytes")
    except Exception:
        shutil.rmtree(docdir, ignore_errors=True)
        raise
    return _doc_out(_doc(conn, doc_id))


def get_document(conn, doc_id: str) -> dict:
    return _doc_out(_doc(conn, doc_id))


def update_document(conn, doc_id: str, body: dict) -> dict:
    row = _doc(conn, doc_id)
    title = row["title"]
    category = row["category"]
    tags = jloads(row["tags"], [])
    note = row["note"]
    if "title" in body:
        title = _text(body.get("title"), 1, 120, "资料标题须为 1–120 个字符。")
        if _NAME_BAD.search(title): raise AppError("资料标题含不支持的控制字符。", 422, "invalid_archive_metadata")
    if "category" in body:
        category = str(body.get("category") or "")
        if category not in CATEGORIES: raise AppError("资料分类无效。", 422, "invalid_archive_category")
    if "tags" in body:
        tags = norm_tags(body.get("tags"))[:12]
        if any(len(t) > 24 or _NAME_BAD.search(t) for t in tags):
            raise AppError("每个标签最多 24 个字符，请去掉控制字符。", 422, "invalid_archive_metadata")
    if "note" in body:
        note = str(body.get("note") or "").strip()
        if len(note) > 1000: raise AppError("备注不能超过 1000 个字符。", 422, "invalid_archive_metadata")
    with conn:
        conn.execute("UPDATE archive_documents SET title=?,category=?,tags=?,note=?,updated_at=? WHERE id=?",
                     (title, category, jdump(tags), note, now_iso(conn), doc_id))
        _audit(conn, "document.update", row["vault_id"], doc_id)
    return _doc_out(_doc(conn, doc_id))


def delete_document(conn, data_dir: Path, doc_id: str) -> dict:
    row = _doc(conn, doc_id)
    with conn:
        conn.execute("DELETE FROM archive_documents WHERE id=?", (doc_id,))
        _audit(conn, "document.delete", row["vault_id"], doc_id)
    docdir = _safe_child(_root(data_dir), f"{row['vault_id']}/{doc_id}")
    shutil.rmtree(docdir, ignore_errors=True)
    return {"deleted": doc_id}


def original(conn, data_dir: Path, doc_id: str) -> tuple[Path, sqlite3.Row]:
    row = _doc(conn, doc_id)
    path = _safe_child(_root(data_dir), row["storage_rel"])
    if not path.is_file():
        raise AppError("服务器上的原文文件缺失，请检查数据目录或从备份恢复。", 410, "archive_original_missing")
    return path, row


def preview(conn, data_dir: Path, doc_id: str) -> dict:
    row = _doc(conn, doc_id)
    if row["preview_kind"] == "none":
        return {"kind": "none", "document_id": doc_id, "format": "仅原文保存", "message": "该格式已安全保存，可下载原件。当前暂不支持在线预览。"}
    path = _safe_child(_root(data_dir), row["preview_rel"])
    if not path.is_file():
        return {"kind": "none", "document_id": doc_id, "format": "预览不可用", "message": "预览缓存缺失，你仍可下载原始文件。"}
    if row["preview_kind"] == "image":
        return {"kind": "image", "document_id": doc_id, "mime": row["mime"], "format": "原始图像", "content_url": f"/api/archive-documents/{doc_id}/content?inline=1"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"kind": "none", "document_id": doc_id, "format": "预览不可用", "message": "预览无法读取，你仍可下载原始文件。"}
    data["document_id"] = doc_id
    if data.get("kind") == "pdf":
        data["page_url"] = f"/api/archive-documents/{doc_id}/pages"
    if data.get("kind") == "raster":
        data["page_url"] = f"/api/archive-documents/{doc_id}/pages"
        data["mime"] = "image/png"
    return data


def page(conn, data_dir: Path, doc_id: str, number: int) -> tuple[Path, bytes]:
    row = _doc(conn, doc_id)
    if number < 1 or number > row["page_count"] or row["preview_kind"] not in ("pdf", "raster"):
        raise AppError("该页不存在。", 404, "archive_page_not_found")
    docdir = _safe_child(_root(data_dir), f"{row['vault_id']}/{doc_id}")
    if row["preview_kind"] == "raster":
        path = _safe_child(docdir, f"page-{number:04d}.png")
        if path.is_file():
            return path, path.read_bytes()
        raise AppError("该图像预览不可用。", 404, "archive_page_not_found")
    path = _safe_child(docdir, f"page-{number:04d}.png")
    if path.is_file():
        return path, path.read_bytes()
    with _page_lock:
        if not path.is_file():
            source = _safe_child(_root(data_dir), row["preview_rel"] if row["preview_rel"].endswith(".pdf") else row["storage_rel"])
            try:
                import fitz
                doc = fitz.open(str(source))
                try:
                    p = doc.load_page(number - 1)
                    rect = p.rect
                    if rect.width <= 0 or rect.height <= 0:
                        raise ValueError("empty page")
                    scale = min(1.7, 1500.0 / rect.width, 2400.0 / rect.height)
                    pix = p.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    tmp = path.with_name(path.stem + ".tmp.png")
                    pix.save(str(tmp))
                    os.replace(tmp, path)
                finally:
                    doc.close()
            except Exception:
                raise AppError("无法渲染这一页，请下载原始 PDF 查看。", 422, "archive_render_failed")
    return path, path.read_bytes()


def stats(conn) -> dict:
    counts = conn.execute("SELECT v.kind, COUNT(d.id) AS docs, COALESCE(SUM(d.size),0) AS bytes FROM archive_vaults v LEFT JOIN archive_documents d ON d.vault_id=v.id GROUP BY v.kind").fetchall()
    out = {"personal": {"documents": 0, "bytes": 0, "vaults": 0}, "class": {"documents": 0, "bytes": 0, "vaults": 0}}
    for r in counts:
        if r["kind"] in out:
            out[r["kind"]] = {"documents": r["docs"], "bytes": r["bytes"], "vaults": conn.execute("SELECT COUNT(*) FROM archive_vaults WHERE kind=?", (r["kind"],)).fetchone()[0]}
    return out
