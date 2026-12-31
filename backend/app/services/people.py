"""人际网络：联系人、关系（多值）、星图、跟进。"""
from __future__ import annotations

import sqlite3

from ..core import AppError, jdump, jloads, next_record_id, now_iso, valid_iso_date
from ..serializers import create_link, delete_link, person_out


def _clean_relations(v):
    if v is None:
        return []
    if isinstance(v, str):
        parts = [s.strip() for s in v.replace("，", ",").split(",")]
    else:
        parts = [str(s).strip() for s in v]
    out = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return out


def create_person(conn: sqlite3.Connection, data: dict, is_sample: bool = False) -> dict:
    name = (data.get("name") or "").strip()
    if not name:
        raise AppError("联系人姓名不能为空")
    nf = data.get("next_follow_up") or None
    if nf and not valid_iso_date(nf):
        raise AppError("跟进日期格式应为 YYYY-MM-DD")
    pid = next_record_id(conn, "person")
    ts = now_iso(conn)
    conn.execute("INSERT INTO records(id, kind, is_sample, created_at, updated_at) VALUES(?,?,?,?,?)",
                 (pid, "person", 1 if is_sample else 0, ts, ts))
    conn.execute(
        "INSERT INTO people(id, name, relation, relations, next_follow_up, contact, private_note, tags, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (pid, name, (data.get("relation") or "").strip(), jdump(_clean_relations(data.get("relations") or [])),
         nf, (data.get("contact") or "").strip(), (data.get("private_note") or "").strip(),
         jdump(_clean_relations(data.get("tags") or [])), ts, ts),
    )
    conn.commit()
    return get_person(conn, pid)


def get_person(conn: sqlite3.Connection, pid: str) -> dict | None:
    row = conn.execute("SELECT * FROM people WHERE id = ?", (pid,)).fetchone()
    if not row:
        return None
    return person_out(conn, row, with_links=True)


def list_people(conn: sqlite3.Connection, scope: str = "real", relation: str = "", q: str = "",
                follow_up_before: str = "", due: bool = False) -> list[dict]:
    scope_sql = "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    rows = conn.execute(
        "SELECT p.* FROM people p JOIN records r ON r.id = p.id WHERE " + scope_sql
        + " ORDER BY p.name COLLATE NOCASE ASC, p.id ASC"
    ).fetchall()
    out = [person_out(conn, r, with_links=True) for r in rows]
    if relation:
        out = [p for p in out if relation == p["relation"] or relation in p["relations"]]
    if q:
        n = q.lower()
        out = [p for p in out if n in (p["name"] + " " + p["relation"] + " " + " ".join(p["relations"]) + " " + p["contact"]).lower()]
    if follow_up_before:
        out = [p for p in out if p["next_follow_up"] and p["next_follow_up"] <= follow_up_before]
    if due:
        from ..core import app_now
        d = app_now(conn).date().isoformat()
        out = [p for p in out if p["next_follow_up"] and p["next_follow_up"] <= d]
    out.sort(key=lambda p: (p["next_follow_up"] or "9999-99-99", p["name"]))
    return out


def update_person(conn: sqlite3.Connection, pid: str, patch: dict) -> dict:
    row = conn.execute("SELECT * FROM people WHERE id = ?", (pid,)).fetchone()
    if not row:
        raise AppError("联系人不存在", 404, "not_found")
    name = (patch.get("name", row["name"]) or "").strip()
    if not name:
        raise AppError("联系人姓名不能为空")
    nf = patch.get("next_follow_up", row["next_follow_up"]) or None
    if nf and not valid_iso_date(nf):
        raise AppError("跟进日期格式应为 YYYY-MM-DD")
    relations = _clean_relations(patch.get("relations", jloads(row["relations"], [])))
    tags = _clean_relations(patch.get("tags", jloads(row["tags"], [])))
    ts = now_iso(conn)
    conn.execute(
        "UPDATE people SET name=?, relation=?, relations=?, next_follow_up=?, contact=?, private_note=?, tags=?, updated_at=? WHERE id=?",
        (name, (patch.get("relation", row["relation"]) or "").strip(), jdump(relations), nf,
         (patch.get("contact", row["contact"]) or "").strip(),
         (patch.get("private_note", row["private_note"]) or "").strip(), jdump(tags), ts, pid),
    )
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, pid))
    conn.commit()
    return get_person(conn, pid)


def delete_person(conn: sqlite3.Connection, pid: str) -> None:
    if not conn.execute("SELECT 1 FROM people WHERE id = ?", (pid,)).fetchone():
        raise AppError("联系人不存在", 404, "not_found")
    conn.execute("DELETE FROM links WHERE a_id = ? OR b_id = ?", (pid, pid))
    conn.execute("DELETE FROM people WHERE id = ?", (pid,))
    conn.execute("DELETE FROM records WHERE id = ?", (pid,))
    conn.commit()


def link_people(conn: sqlite3.Connection, a_id: str, b_id: str, label: str = "", kind: str = "peer"):
    if a_id == b_id:
        raise AppError("不能把联系人关联到自己")
    for x in (a_id, b_id):
        if not conn.execute("SELECT 1 FROM people WHERE id = ?", (x,)).fetchone():
            raise AppError(f"联系人不存在：{x}", 404, "not_found")
    return create_link(conn, a_id, b_id, kind if kind in ("peer", "related") else "peer", label or "")


def set_follow_up(conn: sqlite3.Connection, pid: str, date: str | None) -> dict:
    if not conn.execute("SELECT 1 FROM people WHERE id = ?", (pid,)).fetchone():
        raise AppError("联系人不存在", 404, "not_found")
    if date and not valid_iso_date(date):
        raise AppError("跟进日期格式应为 YYYY-MM-DD")
    ts = now_iso(conn)
    conn.execute("UPDATE people SET next_follow_up=?, updated_at=? WHERE id=?", (date or None, ts, pid))
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, pid))
    conn.commit()
    return get_person(conn, pid)


def person_timeline(conn: sqlite3.Connection, pid: str) -> list[dict]:
    """该联系人参与过的所有日程（按日期倒序）。"""
    from ..serializers import event_out
    rows = conn.execute(
        "SELECT e.* FROM events e JOIN links l ON (l.a_id = e.id OR l.b_id = e.id) AND l.kind = 'attendee' "
        "WHERE (l.a_id = ? OR l.b_id = ?) AND e.id <> ? ORDER BY e.date DESC, e.id DESC",
        (pid, pid, pid),
    ).fetchall()
    seen = set(); out = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        out.append(event_out(conn, r, with_links=False))
    return out


def graph(conn: sqlite3.Connection, scope: str = "real") -> dict:
    """人际星图：节点=联系人；边=显式 peer 关联 + 共同参与日程。"""
    people = list_people(conn, scope=scope)
    ids = {p["id"] for p in people}
    edges = []
    seen = set()
    for p in people:
        for l in p.get("links", []):
            if l["kind"] != "peer":
                continue
            other = l["other_id"]
            if other not in ids:
                continue
            key = tuple(sorted((p["id"], other)))
            if key in seen:
                continue
            seen.add(key)
            edges.append({"source": key[0], "target": key[1], "kind": "peer", "label": l["label"], "weight": 1})
    # 共同事件
    evrows = conn.execute(
        "SELECT e.id FROM events e JOIN records r ON r.id=e.id WHERE "
        + ("r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1")
    ).fetchall()
    shared: dict[tuple, int] = {}
    for er in evrows:
        atts = [x["other_id"] for x in _attendees(conn, er["id"]) if x["other_id"] in ids]
        for i in range(len(atts)):
            for j in range(i + 1, len(atts)):
                key = tuple(sorted((atts[i], atts[j])))
                shared[key] = shared.get(key, 0) + 1
    for key, n in shared.items():
        if key not in seen:
            seen.add(key)
            edges.append({"source": key[0], "target": key[1], "kind": "shared_event", "label": "共同日程", "weight": n})
    deg = {}
    for e in edges:
        deg[e["source"]] = deg.get(e["source"], 0) + 1
        deg[e["target"]] = deg.get(e["target"], 0) + 1
    nodes = [{"id": p["id"], "name": p["name"], "relation": p["relation"], "relations": p["relations"],
              "next_follow_up": p["next_follow_up"], "degree": deg.get(p["id"], 0)} for p in people]
    return {"nodes": nodes, "edges": edges, "people_count": len(nodes), "edge_count": len(edges)}


def _attendees(conn, eid):
    rows = conn.execute(
        "SELECT l.a_id, l.b_id FROM links l WHERE l.kind='attendee' AND (l.a_id=? OR l.b_id=?)", (eid, eid)
    ).fetchall()
    out = []
    for r in rows:
        out.append({"other_id": r["b_id"] if r["a_id"] == eid else r["a_id"]})
    return out
