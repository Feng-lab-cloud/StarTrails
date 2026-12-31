"""MCP 服务层：客户端令牌、按类别授权、只读脱敏工具、写入候选与应用内确认、审计。"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from ..core import AppError, app_now, jloads, now_iso
from ..serializers import create_link
from . import events as events_svc
from . import files as files_svc
from . import grades as grades_svc
from . import people as people_svc
from . import reviews as reviews_svc

READ_SCOPES = ("grades", "events", "people", "files", "reviews")
WRITE_SCOPE = "write"
ALL_SCOPES = READ_SCOPES + (WRITE_SCOPE,)
KIND_SCOPE = {"grade": "grades", "event": "events", "person": "people", "file": "files", "review": "reviews"}

TOOLS = [
    {
        "name": "search_records",
        "description": "在当前已授权类别中检索记录，返回脱敏摘录（不含联系方式、私密备注或原件内容）。",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}},
            "required": ["query"],
        },
    },
    {
        "name": "get_record",
        "description": "按编号读取一条记录；只返回当前授权类别内的字段，未授权类别会被拒绝或隐藏。",
        "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
    },
    {
        "name": "grade_trends",
        "description": "读取成绩得分率趋势、目标差值；需要 grades 读取授权。",
        "inputSchema": {
            "type": "object",
            "properties": {"subject": {"type": "string"}, "term": {"type": "string"}},
        },
    },
    {
        "name": "get_summary",
        "description": "读取指定日期/月份的学习投入与完成情况摘要；只包含已授权类别的字段。",
        "inputSchema": {
            "type": "object",
            "properties": {"date": {"type": "string"}, "month": {"type": "string"}},
        },
    },
    {
        "name": "propose_event",
        "description": "提议新增一条日程或任务：只生成待确认候选，不直接写入；需 write 权限，并在星轨网页内确认。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"}, "date": {"type": "string"}, "kind": {"type": "string"},
                "start_time": {"type": "string"}, "end_time": {"type": "string"},
                "planned_minutes": {"type": "integer"}, "subject": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}}, "note": {"type": "string"},
                "ttl_seconds": {"type": "integer", "minimum": 0, "maximum": 604800},
            },
            "required": ["title", "date"],
        },
    },
    {
        "name": "propose_link",
        "description": "提议在两条记录之间建立关联：只生成待确认候选，不直接写入；需 write 权限，并在星轨网页内确认。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a_id": {"type": "string"}, "b_id": {"type": "string"},
                "kind": {"type": "string"}, "label": {"type": "string"},
                "ttl_seconds": {"type": "integer", "minimum": 0, "maximum": 604800},
            },
            "required": ["a_id", "b_id"],
        },
    },
]


# ---------------------------------------------------------------- clients

def _hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def _scopes(raw) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = [x.strip() for x in raw.split(",") if x.strip()]
    return [str(x) for x in (raw or [])]


def _normalize_scopes(scopes) -> list[str]:
    val = scopes if isinstance(scopes, (list, tuple, set)) else [s.strip() for s in str(scopes or "").split(",") if s.strip()]
    out = [str(x).strip() for x in val if str(x).strip()]
    bad = [x for x in out if x not in ALL_SCOPES]
    if bad:
        raise AppError("未知授权范围：%s（可用：%s）" % (", ".join(bad), ", ".join(ALL_SCOPES)))
    return sorted(set(out), key=lambda x: ALL_SCOPES.index(x))


def _client_public(row) -> dict:
    if row is None:
        return None
    d = dict(row)
    sc = _scopes(d.get("scopes"))
    return {
        "id": d["id"], "name": d["name"], "scopes": sc,
        "read_scopes": [s for s in sc if s in READ_SCOPES], "write": WRITE_SCOPE in sc,
        "revoked": bool(d.get("revoked")), "expires_at": d.get("expires_at") or "",
        "created_at": d.get("created_at") or "", "last_used_at": d.get("last_used_at") or "",
        "has_token": bool(d.get("token_hash")),
    }


def create_client(conn, name: str, scopes=None, expires_at: str = "") -> dict:
    """创建客户端并返回明文 token 仅此一次（数据库只存 hash）。默认含五类只读，写权限关闭。"""
    name = (name or "").strip()
    if not name:
        raise AppError("客户端名称不能为空")
    if scopes is None:
        sc = list(READ_SCOPES)
    else:
        sc = _normalize_scopes(scopes)
    cid = "MCPC-" + uuid.uuid4().hex[:8].upper()
    token = "stmc_" + secrets.token_urlsafe(24)
    ts = now_iso(conn)
    conn.execute("INSERT INTO mcp_clients(id,name,token_hash,scopes,expires_at,revoked,created_at) VALUES(?,?,?,?,?,?,?)",
                 (cid, name, _hash_token(token), json.dumps(sc, ensure_ascii=False), expires_at or "", 0, ts))
    conn.commit()
    row = conn.execute("SELECT * FROM mcp_clients WHERE id=?", (cid,)).fetchone()
    out = _client_public(row)
    out["token"] = token
    out["token_notice"] = "明文 token 仅此一次显示，请立刻保存；服务端只存 SHA-256 哈希。"
    return out


def list_clients(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM mcp_clients ORDER BY created_at, id").fetchall()
    return [_client_public(r) for r in rows]


def get_client(conn, cid: str) -> dict | None:
    return _client_public(conn.execute("SELECT * FROM mcp_clients WHERE id=?", (cid,)).fetchone())


def update_client(conn, cid: str, scopes=None, revoked=None, expires_at=None) -> dict:
    row = conn.execute("SELECT * FROM mcp_clients WHERE id=?", (cid,)).fetchone()
    if not row:
        raise AppError("MCP 客户端不存在", 404, "not_found")
    if scopes is not None:
        conn.execute("UPDATE mcp_clients SET scopes=? WHERE id=?", (json.dumps(_normalize_scopes(scopes), ensure_ascii=False), cid))
    if revoked is not None:
        conn.execute("UPDATE mcp_clients SET revoked=? WHERE id=?", (1 if revoked else 0, cid))
    if expires_at is not None:
        conn.execute("UPDATE mcp_clients SET expires_at=? WHERE id=?", (expires_at, cid))
    conn.commit()
    return get_client(conn, cid)


def rotate_token(conn, cid: str) -> dict:
    row = conn.execute("SELECT * FROM mcp_clients WHERE id=?", (cid,)).fetchone()
    if not row:
        raise AppError("MCP 客户端不存在", 404, "not_found")
    token = "stmc_" + secrets.token_urlsafe(24)
    conn.execute("UPDATE mcp_clients SET token_hash=?, revoked=0 WHERE id=?", (_hash_token(token), cid))
    conn.commit()
    out = get_client(conn, cid)
    out["token"] = token
    out["token_notice"] = "明文 token 仅此一次显示。"
    return out


def revoke_client(conn, cid: str) -> dict:
    return update_client(conn, cid, revoked=True)


def authenticate(conn, token: str):
    """按 token 找客户端；返回 (row, usable, reason)。每次调用都重读，撤权即时生效。"""
    if not token:
        return None, False, "缺少 MCP token"
    row = conn.execute("SELECT * FROM mcp_clients WHERE token_hash=?", (_hash_token(token),)).fetchone()
    if row is None:
        return None, False, "无效的 MCP token"
    if row["revoked"]:
        return row, False, "MCP 客户端已撤销"
    if _is_expired(row['expires_at']):
        return row,False,'MCP 客户端已过期'
    return row, True, ""


# ---------------------------------------------------------------- audit

def add_audit(conn, client_id: str, tool: str, summary: str, result: str) -> None:
    allowed = {t['name'] for t in TOOLS}
    if tool.split(':')[-1] not in allowed or ':' in tool and not tool.startswith(('reject:', 'confirm:')):
        tool = 'unknown'
    summary = '工具操作 · ' + result
    conn.execute("INSERT INTO mcp_audit(at, client_id, tool, summary, result) VALUES(?,?,?,?,?)",
                 (now_iso(conn), client_id or "", tool, summary[:500], result[:60]))
    conn.commit()


def list_audit(conn, limit: int = 200) -> list[dict]:
    rows = conn.execute("SELECT * FROM mcp_audit ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- pending

def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso_dt(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _is_expired(expires_at: str) -> bool:
    if not expires_at:
        return False
    try:
        dt = datetime.fromisoformat(expires_at.replace('Z','+00:00'))
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)) <= _now_utc()
    except Exception:
        return True


def _expire_overdue(conn) -> None:
    rows = conn.execute("SELECT id, expires_at FROM mcp_pending WHERE status='pending'").fetchall()
    for r in rows:
        if _is_expired(r["expires_at"] or ""):
            conn.execute("UPDATE mcp_pending SET status='expired', decided_at=? WHERE id=? AND status='pending'", (now_iso(conn), r["id"]))
    conn.commit()


def pending_out(conn, row) -> dict:
    d = dict(row)
    try:
        args = jloads(d.get("args") or "{}", {})
    except Exception:
        args = {}
    try:
        result = jloads(d.get("result_json") or "", {})
    except Exception:
        result = {}
    cname = ""
    if d.get("client_id"):
        c = conn.execute("SELECT name FROM mcp_clients WHERE id=?", (d["client_id"],)).fetchone()
        cname = c["name"] if c else ""
    return {
        "id": d["id"], "candidate_id": d["id"], "client_id": d.get("client_id") or "",
        "client_name": cname, "tool": d["tool"], "args": args,
        "status": d["status"], "expires_at": d.get("expires_at") or "",
        "created_at": d.get("created_at") or "", "decided_at": d.get("decided_at") or "",
        "result": result, "is_expired": d["status"] == "pending" and _is_expired(d.get("expires_at") or ""),
    }


def list_pending(conn, status: str | None = None) -> list[dict]:
    _expire_overdue(conn)
    if status:
        rows = conn.execute("SELECT * FROM mcp_pending WHERE status=? ORDER BY created_at DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM mcp_pending ORDER BY created_at DESC").fetchall()
    return [pending_out(conn, r) for r in rows]


def _make_pending(conn, client, tool: str, args: dict) -> dict:
    a = dict(args or {})
    ttl = a.pop("ttl_seconds", None)
    try:
        ttl = int(ttl) if ttl is not None else 3600
    except Exception:
        ttl = 3600
    ttl = max(0, min(ttl, 604800))
    exp = _iso_dt(_now_utc() + timedelta(seconds=ttl))
    pid = "MCPP-" + uuid.uuid4().hex[:8].upper()
    ts = now_iso(conn)
    conn.execute("INSERT INTO mcp_pending(id, client_id, tool, args, status, expires_at, result_json, created_at) "
                 "VALUES(?,?,?,?,?,?,?,?)",
                 (pid, client["id"], tool, json.dumps(a, ensure_ascii=False), "pending", exp, "", ts))
    conn.commit()
    return {"candidate_id": pid, "status": "pending", "tool": tool, "args": a,
            "expires_at": exp, "message": "只生成候选，尚未写入业务数据。请在星轨网页「MCP 授权」里确认或拒绝。"}


def _pending_row(conn, pid: str):
    row = conn.execute("SELECT * FROM mcp_pending WHERE id=?", (pid,)).fetchone()
    if not row:
        raise AppError("MCP 候选不存在", 404, "not_found")
    return row


def reject_pending(conn, pid: str) -> dict:
    _expire_overdue(conn)
    row = _pending_row(conn, pid)
    if row["status"] == "pending":
        conn.execute("UPDATE mcp_pending SET status='rejected', decided_at=? WHERE id=? AND status='pending'", (now_iso(conn), pid))
        conn.commit()
        add_audit(conn, row["client_id"], "reject:" + row["tool"], "拒绝候选 %s" % pid, "rejected")
    row = _pending_row(conn, pid)
    return {"ok": True, "status": row["status"], "pending": pending_out(conn, row)}


def _can_propose(conn, scopes, tool, args):
    if WRITE_SCOPE not in scopes:
        return False
    if tool == 'propose_event':
        if 'events' not in scopes:
            return False
        ids = [*(args.get('attendee_ids') or []), *(args.get('material_ids') or [])]
        if args.get('grade_id'):
            ids.append(args['grade_id'])
    else:
        ids = [args.get('a_id'), args.get('b_id')]
    for rid in ids:
        if not isinstance(rid,str):
            return False
        rec = conn.execute('SELECT kind FROM records WHERE id=? AND is_sample=0',(rid,)).fetchone()
        if not rec or not _kind_allowed(rec['kind'],scopes):
            return False
    return True


def confirm_pending(conn, pid: str) -> dict:
    with conn:
        _expire_overdue(conn)
        conn.execute('BEGIN IMMEDIATE')
        return _confirm_locked(conn,pid)


def _confirm_locked(conn, pid: str) -> dict:
    """应用内确认。重复确认幂等不新增；撤权/过期/已拒绝均不写入。"""
    row = _pending_row(conn, pid)
    st = row["status"]
    if st=='pending' and _is_expired(row['expires_at']):
        conn.execute("UPDATE mcp_pending SET status='expired' WHERE id=?",(pid,))
        row = _pending_row(conn,pid)
        st = 'expired'
    if st == "confirmed":
        return {"ok": True, "already_confirmed": True, "status": "confirmed", "pending": pending_out(conn, row)}
    if st == "expired":
        return {"ok": False, "status": "expired", "message": "候选已过期，不会写入。", "pending": pending_out(conn, row)}
    if st != "pending":
        return {"ok": False, "status": st, "message": "候选状态为 %s，不能确认。" % st, "pending": pending_out(conn, row)}
    client = conn.execute("SELECT * FROM mcp_clients WHERE id=?", (row["client_id"],)).fetchone()
    if client is None or client["revoked"] or _is_expired(client['expires_at']):
        add_audit(conn, row["client_id"], "confirm:" + row["tool"], "确认候选 %s" % pid, "denied")
        return {"ok": False, "status": "denied", "message": "客户端已撤销或过期，未写入。", "pending": pending_out(conn, row)}
    sc = _scopes(client["scopes"])
    if not _can_propose(conn,sc,row['tool'],jloads(row['args'],{})):
        add_audit(conn, row["client_id"], "confirm:" + row["tool"], "确认候选 %s" % pid, "denied")
        return {"ok": False, "status": "denied", "message": "缺少写入或关联类别权限，未写入。", "pending": pending_out(conn, row)}
    conn.execute('SAVEPOINT candidate')
    try:
        args = jloads(row["args"] or "{}", {})
        if row["tool"] == "propose_event":
            ev = events_svc.create_event(conn, args, is_sample=False, commit=False)
            result = {"record_id": ev["id"], "kind": "event", "title": ev.get("title", ""), "date": ev.get("date", "")}
        elif row["tool"] == "propose_link":
            a_id = args.get("a_id") or args.get("from_id") or args.get("source_id")
            b_id = args.get("b_id") or args.get("to_id") or args.get("target_id")
            kind = args.get("kind") or args.get("relation") or "related"
            label = args.get("label") or ""
            if not a_id or not b_id:
                raise AppError("propose_link 需要 a_id 与 b_id")
            lid = create_link(conn, a_id, b_id, kind, label, commit=False)
            result = {"link_id": lid, "a_id": a_id, "b_id": b_id, "kind": kind}
        else:
            raise AppError("未知候选工具：%s" % row["tool"])
    except AppError as e:
        conn.execute('ROLLBACK TO candidate')
        conn.execute("UPDATE mcp_pending SET status='failed', decided_at=? WHERE id=?", (now_iso(conn), pid))
        conn.commit()
        add_audit(conn, row["client_id"], "confirm:" + row["tool"], "确认候选 %s 失败" % pid, "failed")
        return {"ok": False, "status": "failed", "message": str(e), "pending": pending_out(conn, _pending_row(conn, pid))}
    conn.execute("UPDATE mcp_pending SET status='confirmed', decided_at=?, result_json=? WHERE id=?",
                 (now_iso(conn), json.dumps(result, ensure_ascii=False), pid))
    conn.commit()
    add_audit(conn, row["client_id"], "confirm:" + row["tool"], "确认候选 %s -> %s" % (pid, result.get("record_id") or result.get("link_id")), "confirmed")
    return {"ok": True, "already_confirmed": False, "status": "confirmed", "result": result,
            "pending": pending_out(conn, _pending_row(conn, pid))}


# ---------------------------------------------------------------- read helpers

def _scope_set(scopes) -> set[str]:
    return set(_scopes(scopes))


def _kind_allowed(kind: str, scopes: set[str]) -> bool:
    s = KIND_SCOPE.get(kind)
    return bool(s and s in scopes)


def _filter_links(links, scopes: set[str]):
    return [x for x in (links or []) if x.get("other_kind") in KIND_SCOPE and KIND_SCOPE[x["other_kind"]] in scopes]


def _safe_search_item(it: dict) -> dict:
    # 只保留摘要，绝不返回 contact / private_note。
    out = {"kind": it.get("kind"), "id": it.get("id"), "title": it.get("title", ""),
           "subtitle": it.get("subtitle", ""), "tags": it.get("tags") or []}
    if it.get("kind") in ("grade", "event"):
        out["snippet"] = (it.get("snippet") or "")[:120]
    if it.get("kind") == "file":
        out["snippet"] = (it.get("snippet") or "")[:120]
    return out


def _read_record_view(conn, rid: str, scopes: set[str]):
    rec = conn.execute("SELECT kind FROM records WHERE id=? AND is_sample=0", (rid,)).fetchone()
    if rec is None:
        return None
    kind = rec["kind"]
    if not _kind_allowed(kind, scopes):
        return None
    if kind == "grade":
        g = grades_svc.get_grade(conn, rid)
        if g:
            g["links"] = _filter_links(g.get("links"), scopes)
        return g
    if kind == "event":
        ev = events_svc.get_event(conn, rid)
        if not ev:
            return None
        att = ev.get("attendees") or []
        ev["attendee_count"] = len(att)
        if "people" not in scopes:
            ev["attendees"] = []
            ev["attendees_hidden"] = True
        if "grades" not in scopes:
            ev["grade"] = None
            ev["grade_hidden"] = True
        if "files" not in scopes:
            ev["materials"] = []
            ev["materials_hidden"] = True
        ev["links"] = _filter_links(ev.get("links"), scopes)
        return ev
    if kind == "person":
        p = people_svc.get_person(conn, rid)
        if not p:
            return None
        # MCP 的 people 读取也做脱敏：不返回联系方式与私密备注。
        p.pop("contact", None)
        p.pop("private_note", None)
        p["redacted_fields"] = ["contact", "private_note"]
        p["links"] = _filter_links(p.get("links"), scopes)
        return p
    if kind == "file":
        f = files_svc.get_file(conn, rid)
        if not f:
            return None
        f["links"] = _filter_links(f.get("links"), scopes)
        return f
    if kind == "review":
        if not set(READ_SCOPES).issubset(scopes):
            row = conn.execute("SELECT id, kind, period, title FROM reviews WHERE id=?", (rid,)).fetchone()
            if not row:
                return None
            return {"id": row["id"], "kind": "review", "report_kind": row["kind"], "period": row["period"],
                    "title": row["title"], "restricted": True,
                     "message": "复盘涉及未授权类别，详细内容已隐藏。"}
        r = reviews_svc.get_review(conn, rid)
        r.pop("links", None)
        # 复盘里本来就不含联系方式/私密备注；再确认无这些键。
        return r
    return None


def _grade_trends_view(conn, scopes: set[str], args: dict) -> dict:
    if "grades" not in scopes:
        raise AppError("当前授权未包含 grades 类别，无法查询成绩趋势。", 403, "forbidden")
    subject = (args.get("subject") or "").strip()
    term = (args.get("term") or "").strip()
    if subject:
        ov = grades_svc.grades_overview(conn, subject, term, "real")
        return {"subject": subject, "term": ov.get("term", ""), "points": ov["points"], "latest": ov["latest"],
                "goal": ov["goal"], "gap_to_goal_pp": ov["gap_to_goal_pp"], "stats": ov["stats"],
                "planned_minutes": ov["planned_minutes"], "actual_minutes": ov["actual_minutes"],
                "terms": ov["terms"]}
    # 未指定科目：按各科目分别给出
    subjects = grades_svc.list_subjects(conn, "real")
    items = []
    for s in subjects:
        ov = grades_svc.grades_overview(conn, s, term, "real")
        items.append({"subject": s, "term": ov.get("term", ""), "points": ov["points"], "latest": ov["latest"],
                      "goal": ov["goal"], "gap_to_goal_pp": ov["gap_to_goal_pp"], "stats": ov["stats"],
                      "planned_minutes": ov["planned_minutes"], "actual_minutes": ov["actual_minutes"], "terms": ov["terms"]})
    return {"subject": "", "term": term, "items": items}


def _summary_view(conn, scopes: set[str], args: dict) -> dict:
    date = (args.get("date") or app_now(conn).date().isoformat()).strip()
    month = (args.get("month") or date[:7]).strip()
    out = {"date": date, "month": month, "scope": "real", "allowed_scopes": sorted(scopes)}
    if "events" in scopes:
        ds = events_svc.day_stats(conn, date, "real")
        try:
            y, mo = int(month[:4]), int(month[5:7])
            ms = events_svc.month_stats(conn, y, mo, "real")
            out["monthly"] = {"completed_count": ms["done"], "actual_minutes": ms["actual_minutes"],
                              "planned_minutes": ms["planned_minutes"], "event_count": ms["total"]}
        except Exception:
            out["monthly"] = {}
        out["daily"] = {"completed_count": ds["done"], "actual_minutes": ds["actual_minutes"],
                        "planned_minutes": ds["planned_minutes"], "event_count": ds["total"]}
        out["date_summary"] = ds
        out['sources'] = [r[0] for r in conn.execute('SELECT e.id FROM events e JOIN records r ON r.id=e.id WHERE r.is_sample=0 AND (e.date=? OR substr(e.date,1,7)=?) ORDER BY e.id',(date,month))]
    if "grades" in scopes:
        subjects = grades_svc.list_subjects(conn, "real")
        items = []
        for s in subjects:
            ov = grades_svc.grades_overview(conn, s, "", "real")
            items.append({"subject": s, "latest": ov["latest"], "goal": ov["goal"], "gap_to_goal_pp": ov["gap_to_goal_pp"],
                          "stats": ov["stats"]})
        out["grades"] = {"items": items}
    if "people" in scopes:
        out["people_count"] = conn.execute("SELECT COUNT(*) AS n FROM people p JOIN records r ON r.id=p.id WHERE r.is_sample=0").fetchone()["n"]
    if "files" in scopes:
        out["files_count"] = conn.execute("SELECT COUNT(*) AS n FROM files f JOIN records r ON r.id=f.id WHERE r.is_sample=0").fetchone()["n"]
    if "reviews" in scopes:
        out["reviews_count"] = conn.execute("SELECT COUNT(*) AS n FROM reviews").fetchone()["n"]
    return out


# ---------------------------------------------------------------- dispatch

def _error_payload(code: str, message: str) -> dict:
    return {"error": code, "message": message}


def execute_tool(conn, token: str, name: str, arguments: dict | None = None) -> tuple[dict, bool]:
    """执行一个 MCP 工具调用。返回 (payload, is_error)。

    每次调用都重新从数据库读客户端与权限，所以网页撤权后同一连接立即生效。
    """
    args = arguments or {}
    crow, usable, why = authenticate(conn, token)
    if crow is None:
        return _error_payload("unauthorized", why), True
    cid = crow["id"]
    if not usable:
        add_audit(conn, cid, name, "拒绝：%s" % why, "denied")
        return _error_payload("unauthorized", why), True
    scopes = _scope_set(crow["scopes"])
    conn.execute("UPDATE mcp_clients SET last_used_at=? WHERE id=?", (now_iso(conn), cid))
    conn.commit()

    if name not in {t["name"] for t in TOOLS}:
        add_audit(conn, cid, name, "未知工具", "denied")
        return _error_payload("unknown_tool", "未知工具：%s" % name), True

    if name == "propose_event" or name == "propose_link":
        if not _can_propose(conn,scopes,name,args):
            add_audit(conn, cid, name, "拒绝：未开启写权限", "denied")
            return _error_payload('forbidden','缺少写权限或关联类别权限，无法提议写入。'), True
        try:
            if name == "propose_event" and (not args.get("title") or not args.get("date")):
                raise AppError("propose_event 需要 title 与 date")
            if name == "propose_link" and not (args.get("a_id") and args.get("b_id")):
                raise AppError("propose_link 需要 a_id 与 b_id")
            out = _make_pending(conn, crow, name, args)
            add_audit(conn, cid, name, "生成候选 %s" % out["candidate_id"], "pending")
            return out, False
        except AppError as e:
            add_audit(conn, cid, name, "参数错误：%s" % e.message, "error")
            return _error_payload("invalid_arguments", e.message), True

    try:
        if name == "search_records":
            q = str(args.get("query") or "")
            limit = int(args.get("limit") or 20)
            from .search import search as do_search
            res = do_search(conn, q, "real", max(1, min(limit * 3, 120)),public_people=True)
            groups = res.get("groups") or {}
            wanted = {"grades": "grade", "events": "event", "people": "person", "files": "file", "reviews": "review"}
            flat = []
            for sk, kind in wanted.items():
                if sk == 'reviews' and not set(READ_SCOPES).issubset(scopes):
                    continue
                if sk in scopes:
                    flat.extend([dict(x, kind=x.get("kind") or kind) for x in groups.get(sk, [])])
            flat = flat[:limit]
            out = {"query": q, "total": len(flat), "results": [_safe_search_item(x) for x in flat],
                   "allowed_scopes": sorted(scopes)}
            add_audit(conn, cid, name, "查询 %r，返回 %d 条" % (q[:80], len(flat)), "ok")
            return out, False
        if name == "get_record":
            rid = str(args.get("id") or "")
            if not rid:
                raise AppError("缺少 id")
            view = _read_record_view(conn, rid, scopes)
            if view is None:
                add_audit(conn, cid, name, "读取 %s 被拒或不存在" % rid, "denied")
                return _error_payload("not_found", "记录不存在或当前授权不可读。"), True
            add_audit(conn, cid, name, "读取 %s（%s）" % (rid, view.get("kind", "")), "ok")
            return view, False
        if name == "grade_trends":
            out = _grade_trends_view(conn, scopes, args)
            if 'events' not in scopes:
                for item in out.get('items',[out]):
                    item.pop('planned_minutes',None)
                    item.pop('actual_minutes',None)
            add_audit(conn, cid, name, "成绩趋势 subject=%s" % (args.get("subject") or "(全部)"), "ok")
            return out, False
        if name == "get_summary":
            out = _summary_view(conn, scopes, args)
            add_audit(conn, cid, name, "摘要 %s / %s" % (out.get("date"), out.get("month")), "ok")
            return out, False
    except AppError as e:
        add_audit(conn, cid, name, "拒绝：%s" % e.message, "denied" if e.status_code == 403 else "error")
        return _error_payload("forbidden" if e.status_code == 403 else "invalid_arguments", e.message), True
    except Exception as e:  # noqa: BLE001
        add_audit(conn, cid, name, "内部错误", "error")
        return _error_payload("internal_error", "工具执行失败：%s" % str(e)[:200]), True

    add_audit(conn, cid, name, "未处理", "error")
    return _error_payload("unknown_tool", "未知工具"), True
