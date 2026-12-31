"""日月复盘：从原始记录去重统计、可追溯来源、手写保留、版本与建议转日程。"""
from __future__ import annotations

import calendar as cal
import re
import sqlite3

from ..core import (AppError, jdump, jloads, next_record_id, now_iso, register_record,
                    shift_date, valid_iso_date)
from ..serializers import links_for
from .events import create_event, list_events

SUGGESTION_RE = re.compile(r"第\s*(\d+)\s*题")


def _month_bounds(period: str) -> tuple[str, str, int, int]:
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", (period or "").strip())
    if not m:
        raise AppError("月份格式应为 YYYY-MM，例如 2026-09")
    y, mo = int(m.group(1)), int(m.group(2))
    if mo < 1 or mo > 12:
        raise AppError("月份应在 1-12 之间")
    last = cal.monthrange(y, mo)[1]
    return f"{y:04d}-{mo:02d}-01", f"{y:04d}-{mo:02d}-{last:02d}", y, mo


def period_bounds(kind: str, period: str) -> dict:
    period = (period or "").strip()
    if kind == "daily":
        if not valid_iso_date(period):
            raise AppError("日期格式应为 YYYY-MM-DD，例如 2026-09-30")
        return {"kind": kind, "period": period, "from": period, "to": period,
                "title": f"{period} 日报", "prev_from": shift_date(period, -1)}
    if kind == "monthly":
        lo, hi, y, mo = _month_bounds(period)
        return {"kind": kind, "period": f"{y:04d}-{mo:02d}", "from": lo, "to": hi,
                "title": f"{y}年{mo}月 月报", "prev_from": lo}
    raise AppError("复盘类型只能是 daily 或 monthly")


def _rate(r) -> float | None:
    if r["status"] == "absent" or r["score"] is None or not r["full_score"]:
        return None
    return round(float(r["score"]) / float(r["full_score"]) * 100.0, 2)


def _grade_changes(conn: sqlite3.Connection, lo: str, hi: str, scope: str) -> tuple[list[dict], list[dict]]:
    sc = "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    rows = conn.execute("SELECT g.* FROM grades g JOIN records r ON r.id = g.id WHERE " + sc +
                        " ORDER BY g.subject, g.exam_date, g.id").fetchall()
    prev: dict[str, float | None] = {}
    changes, absent = [], []
    for r in rows:
        rate = _rate(r)
        if rate is None and r["status"] == "absent":
            if lo <= r["exam_date"] <= hi:
                absent.append({"id": r["id"], "subject": r["subject"], "exam_name": r["exam_name"],
                               "exam_date": r["exam_date"], "status": "absent"})
            continue
        if rate is None:
            continue
        before = prev.get(r["subject"])
        if lo <= r["exam_date"] <= hi:
            changes.append({"id": r["id"], "subject": r["subject"], "exam_name": r["exam_name"],
                            "exam_date": r["exam_date"], "score_rate": rate,
                            "prev_score_rate": before,
                            "delta_pp": round(rate - before, 2) if before is not None else None})
        prev[r["subject"]] = rate
    return changes, absent


def _subjects_summary(changes: list[dict]) -> list[dict]:
    out: dict[str, dict] = {}
    for c in changes:
        s = out.setdefault(c["subject"], {"subject": c["subject"], "count": 0, "latest_rate": None})
        s["count"] += 1
        s["latest_rate"] = c["score_rate"]
        if c["delta_pp"] is not None:
            s["delta_pp"] = c["delta_pp"]
    return list(out.values())


def _collect_links(conn: sqlite3.Connection, records: list[str], kind: str) -> list[dict]:
    seen, out = set(), []
    for rid in records:
        for l in links_for(conn, rid):
            if l["other_kind"] == kind and l["other_id"] not in seen:
                seen.add(l["other_id"])
                out.append({"id": l["other_id"], "name": l["other_title"]})
    return out


def compute_snapshot(conn: sqlite3.Connection, kind: str, period: str, scope: str = "real") -> dict:
    b = period_bounds(kind, period)
    lo, hi = b["from"], b["to"]
    events = list_events(conn, scope=scope, date_from=lo, date_to=hi)
    done = [e for e in events if e["status"] == "done"]
    actual = sum(int(e["actual_minutes"] or 0) for e in done)
    planned = sum(int(e["planned_minutes"] or 0) for e in events if e["status"] != "cancelled")
    changes, absent = _grade_changes(conn, lo, hi, scope)
    materials = _collect_links(conn, [e["id"] for e in events] + [c["id"] for c in changes], "file")
    people = []
    seen_p = set()
    for e in events:
        for a in e.get("attendees", []):
            if a["id"] not in seen_p:
                seen_p.add(a["id"])
                people.append({"id": a["id"], "name": a["name"]})
    # 遗漏：截至周期结束尚未完成的计划（只作列表，不会自动改变状态）
    sc = "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    missing = [dict(r) for r in conn.execute(
        "SELECT e.id, e.title, e.date, e.status FROM events e JOIN records r ON r.id=e.id WHERE " + sc +
        " AND e.status IN ('planned','missed') AND e.date <= ? ORDER BY e.date, e.id LIMIT 20", (hi,)).fetchall()]
    tomorrow = list_events(conn, scope=scope, date=shift_date(hi, 1)) if kind == "daily" else []
    tomorrow_plan = [{"id": e["id"], "title": e["title"], "date": e["date"], "status": e["status"],
                      "start_time": e["start_time"]} for e in tomorrow]
    changed_ids = [c["id"] for c in changes]
    metrics = [
        {"key": "completed_count", "label": "已完成复习", "value": len(done), "unit": "次",
         "record_ids": [e["id"] for e in done]},
        {"key": "actual_minutes", "label": "实际投入", "value": actual, "unit": "分钟",
         "record_ids": [e["id"] for e in done]},
        {"key": "planned_minutes", "label": "计划投入", "value": planned, "unit": "分钟",
         "record_ids": [e["id"] for e in events if e["status"] != "cancelled"]},
        {"key": "grade_change", "label": "成绩变化", "value": len(changes), "unit": "条",
         "record_ids": changed_ids},
        {"key": "materials", "label": "相关资料", "value": len(materials), "unit": "份",
         "record_ids": [m["id"] for m in materials]},
    ]
    snap = {
        "version": 1, "kind": kind, "period": b["period"], "title": b["title"],
        "period_from": lo, "period_to": hi, "scope": scope,
        "completed_count": len(done), "actual_minutes": actual, "planned_minutes": planned,
        "event_count": len(events), "done_event_ids": [e["id"] for e in done],
        "events": [{"id": e["id"], "title": e["title"], "date": e["date"], "start_time": e["start_time"],
                    "status": e["status"], "actual_minutes": e["actual_minutes"],
                    "planned_minutes": e["planned_minutes"], "subject": e.get("subject") or "",
                    "tags": e.get("tags") or [], "note": e.get("note") or "",
                    "attendees": e.get("attendees") or [],
                    "materials": e.get("materials") or []} for e in events],
        "grade_changes": changes, "absent_count": len(absent), "absences": absent,
        "subjects": _subjects_summary(changes), "materials": materials, "people": people,
        "missing": [{"id": x["id"], "title": x["title"], "date": x["date"], "status": x["status"]} for x in missing],
        "tomorrow_plan": tomorrow_plan, "metrics": metrics,
        "notes": [e.get("note") or "" for e in done if (e.get("note") or "").strip()],
    }
    return snap


def _pp(v) -> str:
    return "—" if v is None else f"{v:g}%"


def build_content(snap: dict) -> str:
    lines = [f"# {snap['title']}", "", f"周期：{snap['period_from']} ~ {snap['period_to']}", "",
             "## 概览", f"- 已完成复习：{snap['completed_count']} 次",
             f"- 实际投入：{snap['actual_minutes']} 分钟（计划 {snap['planned_minutes']} 分钟）",
             f"- 涉及日程：{snap['event_count']} 条", ""]
    lines.append("## 成绩变化（与投入并列呈现）")
    if snap["grade_changes"]:
        for c in snap["grade_changes"]:
            delta = "" if c["delta_pp"] is None else f"，较上次 {c['delta_pp']:+g} 个百分点"
            lines.append(f"- {c['subject']} · {c['exam_name']}（{c['exam_date']}，{c['id']}）：得分率 {_pp(c['score_rate'])}"
                         f"（上次 {_pp(c['prev_score_rate'])}{delta}）")
    else:
        lines.append("- 本周期没有成绩记录。")
    if snap.get("absent_count"):
        lines.append(f"- 缺考 {snap['absent_count']} 次（缺考不进入得分率分母）。")
    lines += ["", "## 学习投入", f"- 实际 {snap['actual_minutes']} 分钟；已完成 {snap['completed_count']} 次。",
              "以上为并列统计，不推断因果。", ""]
    if snap.get("materials"):
        lines.append("## 相关资料")
        lines += [f"- {m['id']} · {m['name']}" for m in snap["materials"]]
        lines.append("")
    if snap.get("people"):
        lines.append("## 相关人物")
        lines += [f"- {p['id']} · {p['name']}" for p in snap["people"]]
        lines.append("")
    lines.append("## 遗漏")
    lines += ([f"- {x['id']} · {x['title']}（{x['date']}，{x['status']}）" for x in snap.get("missing", [])]
              or ["- 无"])
    lines.append("")
    if snap["kind"] == "daily":
        lines.append("## 明日计划")
        lines += ([f"- {x['id']} · {x['title']}（{x['date']}）" for x in snap.get("tomorrow_plan", [])] or ["- 暂无"])
        lines.append("")
    if snap.get("notes"):
        lines.append("## 完成备注")
        lines += [f"- {n}" for n in snap["notes"]]
        lines.append("")
    lines.append("## 统计来源")
    for m in snap["metrics"]:
        lines.append(f"- {m['label']}：{m['value']} {m['unit']}（{('、'.join(m['record_ids']) or '无')}）")
    return "\n".join(lines) + "\n"


def _suggestions_from(snap: dict, review_id: str) -> list[dict]:
    texts, out = set(), []
    for e in snap.get("events", []):
        if e.get("status") != "done":
            continue
        m = SUGGESTION_RE.search(e.get("note") or "")
        if m:
            texts.add(f"再练第 {int(m.group(1))} 题")
    for i, text in enumerate(sorted(texts), 1):
        out.append({"id": f"{review_id}-S{i}", "review_id": review_id, "text": text, "status": "pending", "event_id": None})
    return out


def suggestion_out(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "review_id": row["review_id"], "text": row["text"], "status": row["status"],
            "event_id": row["event_id"], "created_at": row["created_at"], "updated_at": row["updated_at"]}


def suggestions_for(conn: sqlite3.Connection, review_id: str) -> list[dict]:
    return [suggestion_out(r) for r in conn.execute(
        "SELECT * FROM review_suggestions WHERE review_id = ? ORDER BY id", (review_id,)).fetchall()]


def review_out(conn: sqlite3.Connection, row: sqlite3.Row, include_versions: bool = False) -> dict:
    snap = jloads(row["snapshot"], {})
    live = compute_snapshot(conn, row["kind"], row["period"], "real")
    stale = jdump(live) != jdump(snap)
    vers = conn.execute("SELECT version_no, created_at FROM review_versions WHERE review_id = ? ORDER BY version_no",
                        (row["id"],)).fetchall()
    out = {"id": row["id"], "kind": "review", "report_kind": row["kind"], "period": row["period"],
           "title": row["title"], "snapshot": snap, "content": row["content"], "user_text": row["user_text"] or "",
           "created_at": row["created_at"], "updated_at": row["updated_at"], "is_sample": False,
           "stale": stale, "stale_hint": "关联记录已变化，旧报显示待更新，请重新生成（历史版本与手写句保留）" if stale else "",
           "version": max([v["version_no"] for v in vers], default=1),
           "versions": [{"version_no": v["version_no"], "created_at": v["created_at"]} for v in vers] if include_versions else [],
           "suggestions": suggestions_for(conn, row["id"]),
           "links": links_for(conn, row["id"])}
    return out


def _get_review_row(conn, review_id):
    r = conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
    if not r:
        raise AppError(f"复盘不存在：{review_id}", 404, "not_found")
    return r


def get_review(conn: sqlite3.Connection, review_id: str, version: int | None = None) -> dict:
    row = _get_review_row(conn, review_id)
    if version is None:
        return review_out(conn, row, include_versions=True)
    v = conn.execute("SELECT * FROM review_versions WHERE review_id = ? AND version_no = ?", (review_id, version)).fetchone()
    if not v:
        raise AppError("复盘版本不存在", 404, "not_found")
    out = review_out(conn, row, include_versions=True)
    if version == out['version']:
        return out
    out["version"] = version
    out["snapshot"] = jloads(v["snapshot"], {})
    out["content"] = v["content"]
    out.update(historical=True, stale=True, stale_hint='正在查看历史版本，正文和统计只读。', suggestions=[])
    return out


def list_reviews(conn: sqlite3.Connection, kind: str | None = None, period: str | None = None) -> list[dict]:
    sql = "SELECT * FROM reviews WHERE 1=1"
    params = []
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    if period:
        sql += " AND period = ?"
        params.append(period)
    rows = conn.execute(sql + " ORDER BY period DESC, id", params).fetchall()
    return [review_out(conn, r) for r in rows]


def generate_review(conn: sqlite3.Connection, kind: str, period: str) -> dict:
    b = period_bounds(kind, period)
    existing = conn.execute("SELECT * FROM reviews WHERE kind = ? AND period = ?", (kind, b["period"])).fetchone()
    if existing:
        return {"created": False, "review": review_out(conn, existing, include_versions=True)}
    snap = compute_snapshot(conn, kind, b["period"], "real")
    content = build_content(snap)
    rid = next_record_id(conn, "review")
    ts = now_iso(conn)
    register_record(conn, rid, "review", False)
    conn.execute("INSERT INTO reviews(id, kind, period, title, snapshot, content, user_text, created_at, updated_at) "
                 "VALUES(?,?,?,?,?,?,?,?,?)",
                 (rid, kind, b["period"], b["title"], jdump(snap), content, "", ts, ts))
    conn.execute("INSERT INTO review_versions(review_id, version_no, snapshot, content, created_at) VALUES(?,?,?,?,?)",
                 (rid, 1, jdump(snap), content, ts))
    for s in _suggestions_from(snap, rid):
        conn.execute("INSERT INTO review_suggestions(id, review_id, text, status, event_id, created_at, updated_at) "
                     "VALUES(?,?,?,?,?,?,?)", (s["id"], rid, s["text"], "pending", None, ts, ts))
    conn.commit()
    return {"created": True, "review": review_out(conn, _get_review_row(conn, rid), include_versions=True)}


def regenerate_review(conn: sqlite3.Connection, review_id: str) -> dict:
    row = _get_review_row(conn, review_id)
    snap = compute_snapshot(conn, row["kind"], row["period"], "real")
    same = jdump(snap) == jdump(jloads(row["snapshot"], {}))
    vers = conn.execute("SELECT COALESCE(MAX(version_no),0) AS n FROM review_versions WHERE review_id = ?", (review_id,)).fetchone()
    vno = int(vers["n"])
    if same:
        return {"changed": False, "review": review_out(conn, row, include_versions=True)}
    content = build_content(snap)
    vno += 1
    ts = now_iso(conn)
    conn.execute("INSERT INTO review_versions(review_id, version_no, snapshot, content, created_at) VALUES(?,?,?,?,?)",
                 (review_id, vno, jdump(snap), content, ts))
    conn.execute("UPDATE reviews SET snapshot=?, content=?, updated_at=? WHERE id=?", (jdump(snap), content, ts, review_id))
    # 已确认和忽略保留原状态，过时的候选不能再写入。
    have = {r["text"] for r in conn.execute("SELECT text FROM review_suggestions WHERE review_id = ?", (review_id,)).fetchall()}
    active = {s['text'] for s in _suggestions_from(snap,review_id)}
    for suggestion in suggestions_for(conn, review_id):
        if suggestion['status'] in ('pending','stale'):
            status = 'pending' if suggestion['text'] in active else 'stale'
            conn.execute('UPDATE review_suggestions SET status=?, updated_at=? WHERE id=?', (status,ts,suggestion['id']))
    n = len(have)
    for s in _suggestions_from(snap, review_id):
        if s["text"] not in have:
            n += 1
            sid = f"{review_id}-S{n}"
            conn.execute("INSERT OR IGNORE INTO review_suggestions(id, review_id, text, status, event_id, created_at, updated_at) "
                         "VALUES(?,?,?,?,?,?,?)", (sid, review_id, s["text"], "pending", None, ts, ts))
    conn.commit()
    return {"changed": True, "review": review_out(conn, _get_review_row(conn, review_id), include_versions=True)}


def update_review(conn: sqlite3.Connection, review_id: str, data: dict) -> dict:
    conn.execute('BEGIN IMMEDIATE')
    row = _get_review_row(conn, review_id)
    version = conn.execute('SELECT MAX(version_no) FROM review_versions WHERE review_id=?',(review_id,)).fetchone()[0]
    if 'version' in data and data['version']!=version:
        raise AppError('复盘版本已更新，请重新打开后再保存。',409,'stale_version')
    if "user_text" in data and data["user_text"] is not None:
        conn.execute("UPDATE reviews SET user_text=?, updated_at=? WHERE id=?", (data["user_text"], now_iso(conn), review_id))
    if "content" in data and data["content"] is not None:
        # 可编辑正文；保留手写独立字段，重新生成不会覆盖。
        conn.execute("UPDATE reviews SET content=?, updated_at=? WHERE id=?", (data["content"], now_iso(conn), review_id))
        conn.execute('UPDATE review_versions SET content=? WHERE review_id=? AND version_no=?', (data['content'],review_id,version))
    conn.commit()
    return review_out(conn, _get_review_row(conn, review_id), include_versions=True)


def get_version(conn: sqlite3.Connection, review_id: str, version_no: int) -> dict:
    row = _get_review_row(conn, review_id)
    v = conn.execute("SELECT * FROM review_versions WHERE review_id=? AND version_no=?", (review_id, version_no)).fetchone()
    if not v:
        raise AppError("复盘版本不存在", 404, "not_found")
    return {"review_id": review_id, "version_no": v["version_no"], "created_at": v["created_at"],
            "snapshot": jloads(v["snapshot"], {}), "content": v["content"]}


def export_text(conn: sqlite3.Connection, review_id: str) -> str:
    r = get_review(conn, review_id)
    return (r["content"].rstrip() + "\n\n## 我的复盘\n" + (r["user_text"] or "") + "\n")


def confirm_suggestion(conn: sqlite3.Connection, suggestion_id: str, date: str | None = None) -> dict:
    conn.execute('BEGIN IMMEDIATE')
    s = conn.execute("SELECT * FROM review_suggestions WHERE id = ?", (suggestion_id,)).fetchone()
    if not s:
        raise AppError("复盘建议不存在", 404, "not_found")
    if s["status"] == "accepted" and s["event_id"]:
        return {"created": False, "already": True, "event_id": s["event_id"],
                "suggestion": suggestion_out(conn.execute("SELECT * FROM review_suggestions WHERE id=?", (suggestion_id,)).fetchone())}
    if s['status'] != 'pending':
        raise AppError('此建议已忽略',409,'dismissed')
    rev = get_review(conn,s['review_id'])
    if rev['stale'] or s['text'] not in {item['text'] for item in _suggestions_from(rev['snapshot'],rev['id'])}:
        raise AppError('复盘来源已变化，请更新后再确认建议。',409,'stale_suggestion')
    d = date or shift_date(period_bounds(rev['report_kind'],rev['period'])['to'],1)
    ev = create_event(conn, {"title": s["text"], "date": d, "kind": "task", "note": "来自复盘建议"},
                      is_sample=False, commit=False)
    conn.execute("UPDATE review_suggestions SET status='accepted', event_id=?, updated_at=? WHERE id=?",
                 (ev["id"], now_iso(conn), suggestion_id))
    conn.commit()
    return {"created": True, "already": False, "event_id": ev["id"], "event": ev, "suggestion": suggestion_out(
        conn.execute("SELECT * FROM review_suggestions WHERE id=?", (suggestion_id,)).fetchone())}
