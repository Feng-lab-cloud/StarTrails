"""日程：创建（自动带入成绩的科目/标签）、完成、改期、日历聚合并。"""
from __future__ import annotations

import calendar as cal
import sqlite3
from datetime import date as date_cls, datetime, timedelta

from ..core import (AppError, app_now, app_timezone, hhmm_minutes, jdump, jloads, next_record_id,
                    norm_date, norm_hhmm, norm_tags, now_iso, shift_date, valid_hhmm, weekday_zh)
from ..serializers import create_link, delete_link, event_out, links_for, record_kind


def _validate_times(kind: str, start_time, end_time, planned_minutes):
    if kind == "task":
        st = et = None
        auto = None
    else:
        st = norm_hhmm(start_time) if start_time else None
        et = norm_hhmm(end_time) if end_time else None
        if st and not valid_hhmm(st):
            raise AppError("开始时间格式应为 HH:MM")
        if et and not valid_hhmm(et):
            raise AppError("结束时间格式应为 HH:MM")
        if st and et and hhmm_minutes(et) <= hhmm_minutes(st):
            raise AppError("结束时间必须晚于开始时间")
        auto = hhmm_minutes(et) - hhmm_minutes(st) if st and et else None
    if planned_minutes is not None and planned_minutes != "":
        try:
            planned_minutes = int(planned_minutes)
        except (TypeError, ValueError):
            raise AppError("计划时长应为整数（分钟）")
        if planned_minutes < 0:
            raise AppError("计划时长不能为负")
    elif auto is not None:
        planned_minutes = auto
    if planned_minutes is not None and auto is not None and planned_minutes != auto:
        # 允许手工改计划时长，但保持不与起止矛盾：以显式值为准
        pass
    return {"start_time": st, "end_time": et, "planned_minutes": planned_minutes}


def _replace_link_set(conn, eid: str, kind: str, ids: list[str]):
    """把 eid 某类关联替换为给定集合（无向）。"""
    existing = conn.execute(
        "SELECT id, a_id, b_id FROM links WHERE kind = ? AND (a_id = ? OR b_id = ?)", (kind, eid, eid)
    ).fetchall()
    wanted = set(ids)
    for r in existing:
        other = r["b_id"] if r["a_id"] == eid else r["a_id"]
        if other not in wanted:
            conn.execute("DELETE FROM links WHERE id = ?", (r["id"],))
    for other in ids:
        create_link(conn, eid, other, kind, commit=False)


def validate_related(conn, data, sample):
    for field, expected in [('attendee_ids','person'), ('material_ids','file'), ('grade_id','grade')]:
        ids = data.get(field) or []
        if field == 'grade_id' and ids:
            ids = [ids]
        for rid in ids:
            r = conn.execute('SELECT kind,is_sample FROM records WHERE id=?',(rid,)).fetchone()
            if not r or r['kind'] != expected:
                raise AppError('关联对象不存在或类型不匹配',404,'not_found')
            if bool(r['is_sample']) != sample:
                raise AppError('示例数据与真实数据不能混连',400,'sample_mix')


def create_event(conn: sqlite3.Connection, data: dict, is_sample: bool = False, *, commit=True) -> dict:
    if not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    validate_related(conn,data,is_sample)
    title = (data.get("title") or "").strip()
    if not title:
        raise AppError("日程标题不能为空")
    d = norm_date(data.get("date") or "")
    kind = data.get("kind") or "event"
    if kind not in ("event", "task"):
        raise AppError("类型只能是 event 或 task")
    t = _validate_times(kind, data.get("start_time"), data.get("end_time"), data.get("planned_minutes"))

    subject = (data.get("subject") or "").strip()
    tags = norm_tags(data.get("tags"))
    grade_id = data.get("grade_id") or None
    if grade_id:
        g = conn.execute("SELECT * FROM grades WHERE id = ?", (grade_id,)).fetchone()
        if not g:
            raise AppError(f"关联的成绩不存在：{grade_id}", 404, "not_found")
        if not subject:
            subject = g["subject"]
        if not tags:
            tags = jloads(g["tags"], [])

    attendees = [x for x in (data.get("attendee_ids") or []) if x]
    for pid in attendees:
        if conn.execute("SELECT 1 FROM records WHERE id=? AND kind='person'", (pid,)).fetchone() is None:
            raise AppError(f"联系人不存在：{pid}", 404, "not_found")
    materials = [x for x in (data.get("material_ids") or []) if x]

    eid = next_record_id(conn, "event")
    ts = now_iso(conn)
    conn.execute(
        "INSERT INTO records(id, kind, is_sample, created_at, updated_at) VALUES(?,?,?,?,?)",
        (eid, "event", 1 if is_sample else 0, ts, ts),
    )
    conn.execute(
        "INSERT INTO events(id, kind, title, date, start_time, end_time, planned_minutes, actual_minutes, status, subject, tags, note, completed_at, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (eid, kind, title, d, t["start_time"], t["end_time"], t["planned_minutes"], None, "planned",
         subject, jdump(tags), (data.get("note") or "").strip(), None, ts, ts),
    )
    for pid in attendees:
        create_link(conn, eid, pid, "attendee", commit=False)
    for mid in materials:
        create_link(conn, eid, mid, "material", commit=False)
    if grade_id:
        create_link(conn, eid, grade_id, "grade", commit=False)
    if commit:
        conn.commit()
    return get_event(conn, eid)


def get_event(conn: sqlite3.Connection, eid: str) -> dict | None:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
    if not row:
        return None
    return event_out(conn, row, with_links=True)


def list_events(conn: sqlite3.Connection, scope: str = "real", date: str = "", date_from: str = "",
                date_to: str = "", status: str = "", kind: str = "", subject: str = "",
                person_id: str = "", tag: str = "", q: str = "") -> list[dict]:
    scope_sql = "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    sql = "SELECT e.* FROM events e JOIN records r ON r.id = e.id WHERE " + scope_sql
    params: list = []
    if date:
        sql += " AND e.date = ?"; params.append(date)
    if date_from:
        sql += " AND e.date >= ?"; params.append(date_from)
    if date_to:
        sql += " AND e.date <= ?"; params.append(date_to)
    if status:
        sql += " AND e.status = ?"; params.append(status)
    if kind:
        sql += " AND e.kind = ?"; params.append(kind)
    if subject:
        sql += " AND e.subject = ?"; params.append(subject)
    sql += " ORDER BY e.date ASC, COALESCE(e.start_time,'99:99') ASC, e.id ASC"
    rows = conn.execute(sql, params).fetchall()
    out = [event_out(conn, r, with_links=False) for r in rows]
    if person_id:
        out = [e for e in out if any(a["id"] == person_id for a in e["attendees"])]
    if tag:
        out = [e for e in out if tag in e["tags"]]
    if q:
        needle = q.lower()
        out = [e for e in out if needle in (e["title"] + " " + e["note"] + " " + e["subject"] + " " + " ".join(e["tags"])).lower()]
    return out


def update_event(conn: sqlite3.Connection, eid: str, patch: dict) -> dict:
    from ..core import record_is_sample
    conn.execute('BEGIN IMMEDIATE')
    validate_related(conn,patch,bool(record_is_sample(conn,eid)))
    row = conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
    if not row:
        raise AppError("日程不存在", 404, "not_found")
    kind = patch.get("kind", row["kind"])
    title = (patch.get("title", row["title"]) or "").strip()
    if not title:
        raise AppError("日程标题不能为空")
    d = norm_date(patch.get("date", row["date"]))
    st = patch.get("start_time", row["start_time"])
    et = patch.get("end_time", row["end_time"])
    pm = patch.get("planned_minutes", row["planned_minutes"])
    t = _validate_times(kind, st, et, pm)
    status = patch.get("status", row["status"])
    if status not in ("planned", "done", "missed", "cancelled"):
        raise AppError("状态不合法")
    actual = patch.get("actual_minutes", row["actual_minutes"])
    if actual is not None:
        actual = int(actual)
        if actual < 0 or actual > 1440:
            raise AppError("实际时长应在 0 到 1440 分钟之间")
    ts = now_iso(conn)
    conn.execute(
        "UPDATE events SET kind=?, title=?, date=?, start_time=?, end_time=?, planned_minutes=?, actual_minutes=?, status=?, subject=?, tags=?, note=?, updated_at=? WHERE id=?",
        (kind, title, d, t["start_time"], t["end_time"], t["planned_minutes"], actual, status,
         (patch.get("subject", row["subject"]) or "").strip(),
         jdump(norm_tags(patch.get("tags", jloads(row["tags"], [])))),
         (patch.get("note", row["note"]) or "").strip(), ts, eid),
    )
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, eid))
    if "attendee_ids" in patch and patch["attendee_ids"] is not None:
        _replace_link_set(conn, eid, "attendee", list(patch["attendee_ids"]))
    if "material_ids" in patch and patch["material_ids"] is not None:
        _replace_link_set(conn, eid, "material", list(patch["material_ids"]))
    if "grade_id" in patch:
        gid = patch["grade_id"]
        _replace_link_set(conn, eid, "grade", [gid] if gid else [])
    conn.commit()
    return get_event(conn, eid)


def complete_event(conn: sqlite3.Connection, eid: str, actual_minutes: int, note: str | None = None) -> dict:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
    if not row:
        raise AppError("日程不存在", 404, "not_found")
    if actual_minutes is None:
        raise AppError("请填写实际学习时长（分钟）")
    actual_minutes = int(actual_minutes)
    if actual_minutes < 0 or actual_minutes > 1440:
        raise AppError("实际时长应在 0 到 1440 分钟之间")
    ts = now_iso(conn)
    new_note = row["note"] if note is None else (note or "").strip()
    conn.execute(
        "UPDATE events SET status='done', actual_minutes=?, completed_at=?, note=?, updated_at=? WHERE id=?",
        (actual_minutes, ts, new_note, ts, eid),
    )
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, eid))
    conn.commit()
    return get_event(conn, eid)


def reschedule_event(conn: sqlite3.Connection, eid: str, date: str, start_time=None, end_time=None,
                     planned_minutes=None) -> dict:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
    if not row:
        raise AppError("日程不存在", 404, "not_found")
    d = norm_date(date)
    st = start_time if start_time is not None else row["start_time"]
    et = end_time if end_time is not None else row["end_time"]
    pm = planned_minutes if planned_minutes is not None else row["planned_minutes"]
    if start_time is not None and end_time is None and row["start_time"] and row["end_time"]:
        # 只改日期时沿用原时段
        pass
    t = _validate_times(row["kind"], st, et, pm)
    ts = now_iso(conn)
    conn.execute(
        "UPDATE events SET date=?, start_time=?, end_time=?, planned_minutes=?, updated_at=? WHERE id=?",
        (d, t["start_time"], t["end_time"], t["planned_minutes"], ts, eid),
    )
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, eid))
    conn.commit()
    return {"event": get_event(conn, eid), "moved_from": row["date"], "moved_to": d,
            "kept_status": row["status"], "kept_actual_minutes": row["actual_minutes"]}


def delete_event(conn: sqlite3.Connection, eid: str) -> None:
    row = conn.execute("SELECT id FROM events WHERE id = ?", (eid,)).fetchone()
    if not row:
        raise AppError("日程不存在", 404, "not_found")
    conn.execute("DELETE FROM links WHERE a_id = ? OR b_id = ?", (eid, eid))
    conn.execute("DELETE FROM events WHERE id = ?", (eid,))
    conn.execute("DELETE FROM records WHERE id = ?", (eid,))
    conn.commit()


# ---------------------------------------------------------------------------
# 今日 / 日历聚合
# ---------------------------------------------------------------------------

def _scope_clause(scope: str) -> str:
    return "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"


def day_stats(conn: sqlite3.Connection, d: str, scope: str = "real") -> dict:
    evs = list_events(conn, scope=scope, date=d)
    done = [e for e in evs if e["status"] == "done"]
    return {
        "date": d,
        "total": len(evs),
        "done": len(done),
        "planned_minutes": sum(e["planned_minutes"] or 0 for e in evs if e["status"] != "cancelled"),
        "actual_minutes": sum(e["actual_minutes"] or 0 for e in done),
        "planned_count": sum(1 for e in evs if e["status"] == "planned"),
        "overdue": sum(1 for e in evs if e["status"] == "planned" and e["date"] < d),
    }


def month_stats(conn: sqlite3.Connection, year: int, month: int, scope: str = "real") -> dict:
    prefix = f"{year:04d}-{month:02d}"
    evs = list_events(conn, scope=scope, date_from=f"{prefix}-01", date_to=f"{prefix}-31")
    done = [e for e in evs if e["status"] == "done"]
    return {"year": year, "month": month, "total": len(evs), "done": len(done),
            "planned_minutes": sum(e["planned_minutes"] or 0 for e in evs if e["status"] != "cancelled"),
            "actual_minutes": sum(e["actual_minutes"] or 0 for e in done)}


def today_view(conn: sqlite3.Connection, date: str | None = None, scope: str = "real") -> dict:
    now = app_now(conn)
    d = date or now.date().isoformat()
    evs = list_events(conn, scope=scope, date=d)
    summary = day_stats(conn, d, scope)
    # 下一项：今天尚未完成的（按时间），否则找之后最近的
    pending_today = [e for e in evs if e["status"] == "planned"]
    next_event = pending_today[0] if pending_today else None
    if next_event is None:
        later = list_events(conn, scope=scope, date_from=d, date_to=shift_date(d, 14))
        pending_later = [e for e in later if e["status"] == "planned" and e["date"] > d]
        next_event = pending_later[0] if pending_later else None

    overdue = list_events(conn, scope=scope, date_to=d, status="planned")
    overdue = [e for e in overdue if e["date"] < d]
    # 待跟进
    rows = conn.execute(
        "SELECT p.* FROM people p JOIN records r ON r.id = p.id WHERE " + _scope_clause(scope)
        + " AND p.next_follow_up IS NOT NULL AND p.next_follow_up <> '' AND p.next_follow_up <= ? ORDER BY p.next_follow_up",
        (d,),
    ).fetchall()
    from ..serializers import person_out
    follow_ups = [person_out(conn, r) for r in rows]

    recent = list_events(conn, scope=scope)  # for counting only
    grades = conn.execute(
        "SELECT g.* FROM grades g JOIN records r ON r.id = g.id WHERE " + _scope_clause(scope)
        + " AND g.status <> 'absent' ORDER BY g.exam_date DESC, g.id DESC LIMIT 4"
    ).fetchall()
    from ..serializers import grade_out
    recent_grades = [grade_out(conn, g) for g in grades]

    ms = month_stats(conn, int(d[:4]), int(d[5:7]), scope)
    cnt_rows = conn.execute(
        "SELECT COUNT(*) AS n FROM records r WHERE " + _scope_clause(scope) + " AND r.kind = 'grade'"
    ).fetchone()["n"]
    cnt_ev = conn.execute(
        "SELECT COUNT(*) AS n FROM records r WHERE " + _scope_clause(scope) + " AND r.kind = 'event'"
    ).fetchone()["n"]
    cnt_pp = conn.execute(
        "SELECT COUNT(*) AS n FROM records r WHERE " + _scope_clause(scope) + " AND r.kind = 'person'"
    ).fetchone()["n"]

    return {
        "date": d,
        "weekday": weekday_zh(d),
        "now": now.isoformat(timespec="seconds"),
        "timezone": str(app_timezone(conn)),
        "is_test_clock": bool(conn.execute("SELECT value FROM settings WHERE key='test_clock'").fetchone()[0] if conn.execute("SELECT value FROM settings WHERE key='test_clock'").fetchone() else False),
        "summary": summary,
        "month_summary": ms,
        "timeline": evs,
        "next_event": next_event,
        "overdue_tasks": overdue,
        "follow_ups": follow_ups,
        "recent_grades": recent_grades,
        "counts": {"grades": cnt_rows, "events": cnt_ev, "people": cnt_pp, "total": cnt_rows + cnt_ev + cnt_pp},
    }


def month_view(conn: sqlite3.Connection, year: int, month: int, scope: str = "real") -> dict:
    first = date_cls(year, month, 1)
    last_day = cal.monthrange(year, month)[1]
    start = first.isoformat()
    end = date_cls(year, month, last_day).isoformat()
    evs = list_events(conn, scope=scope, date_from=start, date_to=end)
    by_date: dict[str, list] = {}
    for e in evs:
        by_date.setdefault(e["date"], []).append(e)
    days = []
    for i in range(1, last_day + 1):
        ds = date_cls(year, month, i).isoformat()
        es = by_date.get(ds, [])
        days.append({
            "date": ds, "day": i, "weekday": weekday_zh(ds),
            "total": len(es), "done": sum(1 for e in es if e["status"] == "done"),
            "actual_minutes": sum((e["actual_minutes"] or 0) for e in es if e["status"] == "done"),
            "has_events": bool(es),
        })
    return {"year": year, "month": month, "days": days, "events": evs,
            "summary": month_stats(conn, year, month, scope)}
