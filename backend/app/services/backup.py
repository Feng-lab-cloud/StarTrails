"""备份与迁移：整库 JSON 快照、校验、恢复（事务内完成）。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from ..core import AppError, now_iso
from ..db import APP_NAME, APP_VERSION, BACKUP_TABLES, PROTECTED_TABLES, get_schema_version

BACKUP_FORMAT = "startrail.backup"
BACKUP_VERSION = 1


def _all_tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()]


def snapshot(conn: sqlite3.Connection) -> dict:
    tables = {}
    existing = set(_all_tables(conn))
    # 白名单：凭据、授权、待确认操作（及 AI 预览）不属于用户数据，永不进入备份。
    for t in BACKUP_TABLES:
        if t not in existing:
            continue
        tables[t] = [dict(r) for r in conn.execute(f'SELECT * FROM "{t}"').fetchall()]
    try:
        version = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        schema_version = int(version["value"]) if version else 0
    except (sqlite3.Error, TypeError, ValueError):
        schema_version = 0
    return {
        "app": APP_NAME,
        "app_version": APP_VERSION,
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "schema_version": schema_version,
        "exported_at": now_iso(conn),
        "counts": {t: len(v) for t, v in tables.items()},
        "excluded_tables": sorted(set(PROTECTED_TABLES) & existing),
        "tables": tables,
    }


def validate_backup(payload) -> dict:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            raise AppError("备份文件不是有效的 JSON", 400, "invalid_backup")
    if not isinstance(payload, dict) or payload.get("format") != BACKUP_FORMAT:
        raise AppError("备份文件格式不正确（应为本应用导出的 JSON）", 400, "invalid_backup")
    tables = payload.get("tables")
    if not isinstance(tables, dict) or not all(isinstance(v, list) for v in tables.values()):
        raise AppError("备份文件内容不完整", 400, "invalid_backup")
    leaked = sorted(set(tables) & set(PROTECTED_TABLES))
    if leaked:
        raise AppError("备份文件包含受保护的表（凭据/授权/待确认操作），已拒绝恢复", 400, "invalid_backup")
    if (payload.get('version') != BACKUP_VERSION or set(tables) != set(BACKUP_TABLES)
            or payload.get('counts') != {t:len(rows) for t,rows in tables.items()}
            or any(not isinstance(row,dict) or not row for rows in tables.values() for row in rows)):
        raise AppError('备份版本、表清单或行数不符，已取消覆盖。',400,'invalid_backup')
    for v in tables['file_versions']:
        expected = f"startrail/{v.get('file_id')}/v{v.get('version_no')}-{str(v.get('sha256'))[:12]}.bin"
        if v.get('remote_path') and v['remote_path'] != expected:
            raise AppError('资料远端路径异常，已取消覆盖。',400,'invalid_backup')
    return payload


def restore(conn: sqlite3.Connection, payload, mode: str = "replace") -> dict:
    """整库恢复。mode=replace 清空现有数据后写入（事务原子）。"""
    if mode != 'replace':
        raise AppError('仅支持覆盖恢复，不支持合并')
    data = validate_backup(payload)
    tables = {t: rows for t, rows in data["tables"].items() if t in BACKUP_TABLES}
    known = set(_all_tables(conn))
    # 保留本机凭据与授权，过期候选和解读不能应用到恢复后的同号记录。
    wipe = [t for t in BACKUP_TABLES if t in known]
    before = sum(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in ("records",) if t in known)
    try:
        conn.execute("BEGIN")
        schema_version = get_schema_version(conn)
        for t in wipe:
            conn.execute(f'DELETE FROM "{t}"')
        for t, rows in tables.items():
            if t not in known:
                continue
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{t}")').fetchall()]
            for row in rows:
                use = [c for c in cols if c in row]
                if not use:
                    raise ValueError('记录缺少有效字段')
                ph = ",".join("?" for _ in use)
                names = ','.join(f'"{c}"' for c in use)
                conn.execute(f'INSERT INTO "{t}" ({names}) VALUES ({ph})',
                             [row[c] for c in use])
        # 旧备份可还原业务数据，但不会改变本机数据库已经完成的迁移版本。
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (str(schema_version),))
        conn.execute("UPDATE mcp_pending SET status='cancelled' WHERE status='pending'")
        conn.execute('DELETE FROM ai_previews')
        conn.commit()
    except Exception as e:  # noqa: BLE001
        conn.rollback()
        raise AppError(f"恢复失败：{e}", 400, "restore_failed")
    after = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    return {"restored": True, "mode": mode, "records_before": before, "records_after": after,
            "tables": {t: len(v) for t, v in tables.items()},
            "protected_untouched": sorted((set(PROTECTED_TABLES) & known)-{'mcp_pending','ai_previews'})}


def backups_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_backup(conn: sqlite3.Connection, data_dir: Path) -> dict:
    data = snapshot(conn)
    d = backups_dir(data_dir)
    name = "startrail-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".json"
    path = d / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"name": name, "path": str(path), "bytes": path.stat().st_size, "exported_at": data["exported_at"],
            "counts": data["counts"]}


def list_backups(data_dir: Path) -> list[dict]:
    d = Path(data_dir) / "backups"
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("*.json"), reverse=True)[:50]:
        out.append({"name": p.name, "bytes": p.stat().st_size,
                    "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")})
    return out
