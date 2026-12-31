"""把数据库行变成 API 返回的字典，以及「双向关联」的读取辅助。"""
from __future__ import annotations

import sqlite3

from .core import jloads, term_of, jdump


def _row_get(row, key, default=None):
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


def _is_sample(conn: sqlite3.Connection, rec_id: str) -> bool:
    r = conn.execute("SELECT is_sample FROM records WHERE id = ?", (rec_id,)).fetchone()
    return bool(r["is_sample"]) if r else False


def record_label(conn: sqlite3.Connection, rec_id: str) -> str:
    rec = conn.execute("SELECT kind FROM records WHERE id = ?", (rec_id,)).fetchone()
    if rec is None:
        return rec_id
    kind = rec["kind"]
    if kind == "grade":
        row = conn.execute("SELECT subject, exam_name FROM grades WHERE id = ?", (rec_id,)).fetchone()
        return f"{row['subject']} · {row['exam_name']}" if row else rec_id
    if kind == "event":
        row = conn.execute("SELECT title FROM events WHERE id = ?", (rec_id,)).fetchone()
        return row["title"] if row else rec_id
    if kind == "person":
        row = conn.execute("SELECT name FROM people WHERE id = ?", (rec_id,)).fetchone()
        return row["name"] if row else rec_id
    if kind == "file":
        row = conn.execute("SELECT name FROM files WHERE id = ?", (rec_id,)).fetchone()
        return row["name"] if row else rec_id
    if kind == "review":
        row = conn.execute("SELECT title FROM reviews WHERE id = ?", (rec_id,)).fetchone()
        return row["title"] if row else rec_id
    return rec_id


def record_kind(conn: sqlite3.Connection, rec_id: str) -> str | None:
    row = conn.execute("SELECT kind FROM records WHERE id = ?", (rec_id,)).fetchone()
    return row["kind"] if row else None


def link_view(conn: sqlite3.Connection, row: sqlite3.Row, ref: str) -> dict:
    other = row["b_id"] if row["a_id"] == ref else row["a_id"]
    return {
        "id": row["id"],
        "kind": row["kind"],
        "label": row["label"] or "",
        "other_id": other,
        "other_kind": record_kind(conn, other) or "unknown",
        "other_title": record_label(conn, other),
        "other_subtitle": _other_subtitle(conn, other),
        "created_at": row["created_at"],
    }


def _other_subtitle(conn: sqlite3.Connection, rec_id: str) -> str:
    kind = record_kind(conn, rec_id)
    if kind == "grade":
        row = conn.execute("SELECT exam_date FROM grades WHERE id = ?", (rec_id,)).fetchone()
        return row["exam_date"] if row else ""
    if kind == "event":
        row = conn.execute("SELECT date, start_time FROM events WHERE id = ?", (rec_id,)).fetchone()
        if row:
            return (row["date"] + (" " + row["start_time"] if row["start_time"] else ""))
    if kind == "person":
        row = conn.execute("SELECT relation FROM people WHERE id = ?", (rec_id,)).fetchone()
        return row["relation"] if row else ""
    if kind == "file":
        row = conn.execute("SELECT subject, size FROM files WHERE id = ?", (rec_id,)).fetchone()
        if row:
            return ((row["subject"] or "未分类") + " · " + str(row["size"] or 0) + " B")
    if kind == "review":
        row = conn.execute("SELECT kind, period FROM reviews WHERE id = ?", (rec_id,)).fetchone()
        return (("日报 " if row["kind"] == "daily" else "月报 ") + row["period"]) if row else ""
    return ""


def links_for(conn: sqlite3.Connection, ref: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM links WHERE a_id = ? OR b_id = ? ORDER BY id", (ref, ref)
    ).fetchall()
    return [link_view(conn, r, ref) for r in rows]


def create_link(
    conn: sqlite3.Connection,
    a_id: str,
    b_id: str,
    kind: str,
    label: str = "",
    *, commit: bool = True,
) -> int:
    """建立一条无向关联（自动规范两端顺序，重复不新增）。返回 link id。"""
    from .core import AppError

    if a_id == b_id:
        raise AppError("不能把记录关联到它自己")
    for rid in (a_id, b_id):
        if conn.execute("SELECT 1 FROM records WHERE id = ?", (rid,)).fetchone() is None:
            raise AppError(f"记录不存在：{rid}", 404, "not_found")
    if _is_sample(conn, a_id) != _is_sample(conn, b_id):
        raise AppError("示例数据与真实数据不能混连，请切回同一数据域", 400, "sample_mix")
    a, b = (a_id, b_id) if a_id <= b_id else (b_id, a_id)
    existing = conn.execute(
        "SELECT id FROM links WHERE a_id = ? AND b_id = ? AND kind = ?", (a, b, kind)
    ).fetchone()
    if existing:
        return int(existing["id"])
    from .core import now_iso

    cur = conn.execute(
        "INSERT INTO links(a_id, b_id, kind, label, is_sample, created_at) VALUES(?,?,?,?,?,?)",
        (a, b, kind, label or "", 1 if _is_sample(conn, a_id) or _is_sample(conn, b_id) else 0, now_iso(conn)),
    )
    if commit:
        conn.commit()
    return int(cur.lastrowid)


def delete_link(conn: sqlite3.Connection, link_id: int) -> bool:
    cur = conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# 业务对象序列化
# ---------------------------------------------------------------------------

def grade_out(conn: sqlite3.Connection, row: sqlite3.Row, with_links: bool = False) -> dict:
    score = row["score"]
    full = row["full_score"]
    rate = None
    if row["status"] != "absent" and score is not None and full:
        rate = round(float(score) / float(full) * 100.0, 2)
    out = {
        "id": row["id"],
        "kind": "grade",
        "subject": row["subject"],
        "exam_name": row["exam_name"],
        "exam_date": row["exam_date"],
        "score": score,
        "full_score": full,
        "status": row["status"],
        "score_rate": rate,
        "term": term_of(row["exam_date"]),
        "tags": jloads(row["tags"], []),
        "note": row["note"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "is_sample": _is_sample(conn, row["id"]),
    }
    if with_links:
        out["links"] = links_for(conn, row["id"])
    return out


def person_brief(conn: sqlite3.Connection, pid: str) -> dict | None:
    row = conn.execute("SELECT * FROM people WHERE id = ?", (pid,)).fetchone()
    if not row:
        return None
    return {"id": row["id"], "name": row["name"], "relation": row["relation"] or "",
            "relations": jloads(row["relations"], [])}


def _linked_ids(conn: sqlite3.Connection, ref: str, kind: str, other_kind: str) -> list[str]:
    rows = conn.execute("SELECT * FROM links WHERE (a_id = ? OR b_id = ?) AND kind = ?", (ref, ref, kind)).fetchall()
    out = []
    for r in rows:
        other = r["b_id"] if r["a_id"] == ref else r["a_id"]
        if record_kind(conn, other) == other_kind:
            out.append(other)
    return out


def event_out(conn: sqlite3.Connection, row: sqlite3.Row, with_links: bool = True) -> dict:
    eid = row["id"]
    attendees = []
    for pid in _linked_ids(conn, eid, "attendee", "person"):
        pb = person_brief(conn, pid)
        if pb:
            attendees.append(pb)

    grade = None
    for gid in _linked_ids(conn, eid, "grade", "grade"):
        g = conn.execute("SELECT * FROM grades WHERE id = ?", (gid,)).fetchone()
        if g:
            grade = {"id": g["id"], "subject": g["subject"], "exam_name": g["exam_name"],
                     "exam_date": g["exam_date"], "score_rate": grade_out(conn, g)["score_rate"]}
            break

    material_ids = _linked_ids(conn, eid, "material", "file")
    materials = [{"id": mid, "name": record_label(conn, mid)} for mid in material_ids]

    out = {
        "id": eid,
        "kind": row["kind"] or "event",
        "title": row["title"],
        "date": row["date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "planned_minutes": row["planned_minutes"],
        "actual_minutes": row["actual_minutes"],
        "status": row["status"],
        "subject": row["subject"] or "",
        "tags": jloads(row["tags"], []),
        "note": row["note"] or "",
        "completed_at": row["completed_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "is_sample": _is_sample(conn, eid),
        "attendees": attendees,
        "grade": grade,
        "materials": materials,
    }
    if with_links:
        out["links"] = links_for(conn, eid)
    return out


def person_out(conn: sqlite3.Connection, row: sqlite3.Row, with_links: bool = False) -> dict:
    pid = row["id"]
    out = {
        "id": pid,
        "kind": "person",
        "name": row["name"],
        "relation": row["relation"] or "",
        "relations": jloads(row["relations"], []),
        "next_follow_up": row["next_follow_up"],
        "contact": row["contact"] or "",
        "private_note": row["private_note"] or "",
        "tags": jloads(row["tags"], []),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "is_sample": _is_sample(conn, pid),
    }
    if with_links:
        out["links"] = links_for(conn, pid)
    return out
