"""全局检索：跨成绩、日程、联系人、云端资料与复盘，同一编号可直达详情。

支持组合筛选：日期（date/date_from/date_to）、科目、人物、标签、类别。
"""
from __future__ import annotations

import sqlite3

from ..core import jloads

GROUPS = ("grades", "events", "people", "files", "reviews")
_KIND_ALIASES = {"grade": "grade", "grades": "grade", "event": "event", "events": "event",
                 "person": "person", "people": "person", "file": "file", "files": "file",
                 "review": "review", "reviews": "review"}


def _terms_of(q: str) -> list[str]:
    q = (q or "").strip().lower()
    return [t for t in q.replace("，", " ").replace(",", " ").split() if t.strip()]


def _match(blob: str, terms: list[str]) -> int:
    if not terms:
        return 1
    low = (blob or "").lower()
    return sum(low.count(t) for t in terms) if all(t in low for t in terms) else 0


def _date_ok(d: str, date: str, date_from: str, date_to: str) -> bool:
    d = d or ""
    if date and d != date:
        return False
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def _reachable(conn: sqlite3.Connection, start: str) -> set[str]:
    """沿 links 无向图做小范围 BFS（含 2 跳），用于人物筛选。"""
    seen: set[str] = set()
    frontier = [start]
    for _ in range(3):
        nxt: list[str] = []
        for cur in frontier:
            rows = conn.execute("SELECT a_id, b_id FROM links WHERE a_id=? OR b_id=?", (cur, cur)).fetchall()
            for r in rows:
                other = r["b_id"] if r["a_id"] == cur else r["a_id"]
                if other != start and other not in seen:
                    seen.add(other)
                    nxt.append(other)
        frontier = nxt
        if not frontier:
            break
    return seen


def search(
    conn: sqlite3.Connection,
    q: str = "",
    scope: str = "all",
    limit: int = 40,
    date: str = "",
    date_from: str = "",
    date_to: str = "",
    subject: str = "",
    person_id: str = "",
    tag: str = "",
    kind: str = "",
    *, public_people: bool = False,
) -> dict:
    q = (q or "").strip()
    date = (date or "").strip()
    date_from = (date_from or "").strip()
    date_to = (date_to or "").strip()
    subject = (subject or "").strip()
    person_id = (person_id or "").strip()
    tag = (tag or "").strip()
    kind = (kind or "").strip()
    has_filter = bool(date or date_from or date_to or subject or person_id or tag or kind)
    groups = {g: [] for g in GROUPS}
    if not q and not has_filter:
        return {"query": q, "groups": groups, "total": 0}

    terms = _terms_of(q)
    scope_sql = "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    reachable = _reachable(conn, person_id) if person_id else set()

    def kind_ok(k: str) -> bool:
        return (not kind) or _KIND_ALIASES.get(kind, kind) == k

    scores: list[dict] = []

    # ---- 成绩
    if kind_ok("grade"):
        rows = conn.execute("SELECT g.* FROM grades g JOIN records r ON r.id=g.id WHERE " + scope_sql).fetchall()
        for r in rows:
            tags = jloads(r["tags"], [])
            if date or date_from or date_to:
                if not _date_ok(r["exam_date"] or "", date, date_from, date_to):
                    continue
            if subject and subject.lower() not in (r["subject"] or "").lower():
                continue
            if tag and tag not in tags:
                continue
            if person_id and r["id"] not in reachable:
                continue
            blob = " ".join([r["subject"] or "", r["exam_name"] or "", r["exam_date"] or "", r["note"] or "", " ".join(tags)])
            s = _match(blob, terms)
            if s:
                rate = (round(r["score"] / r["full_score"] * 100, 1) if (r["score"] is not None and r["full_score"]) else "缺考")
                scores.append({"kind": "grade", "id": r["id"], "title": f'{r["subject"]} · {r["exam_name"]}',
                               "subtitle": f'{r["exam_date"]} · 得分率 {rate}{"%" if rate != "缺考" else ""}',
                               "snippet": (r["note"] or "")[:120], "tags": tags, "score": s})

    # ---- 日程
    if kind_ok("event"):
        rows = conn.execute("SELECT e.* FROM events e JOIN records r ON r.id=e.id WHERE " + scope_sql).fetchall()
        for r in rows:
            tags = jloads(r["tags"], [])
            if date or date_from or date_to:
                if not _date_ok(r["date"] or "", date, date_from, date_to):
                    continue
            if subject and subject.lower() not in (r["subject"] or "").lower():
                continue
            if tag and tag not in tags:
                continue
            if person_id and r["id"] not in reachable:
                continue
            blob = " ".join([r["title"] or "", r["subject"] or "", r["note"] or "", r["date"] or "", " ".join(tags)])
            s = _match(blob, terms)
            if s:
                scores.append({"kind": "event", "id": r["id"], "title": r["title"],
                               "subtitle": f'{r["date"]} {r["start_time"] or ""}'.strip(),
                               "snippet": (r["note"] or "")[:120], "tags": tags, "score": s})

    # ---- 联系人
    if kind_ok("person"):
        rows = conn.execute("SELECT p.* FROM people p JOIN records r ON r.id=p.id WHERE " + scope_sql).fetchall()
        for r in rows:
            tags = jloads(r["tags"], [])
            if date or date_from or date_to:
                continue  # 联系人没有日期，日期筛选下不出现
            if subject and subject.lower() not in (r["name"] or "").lower() and subject.lower() not in (r["relation"] or "").lower():
                continue
            if tag and tag not in tags:
                continue
            if person_id and r["id"] != person_id:
                continue
            blob = " ".join([r["name"] or "", r["relation"] or "", " ".join(jloads(r["relations"], [])),
                             '' if public_people else r["contact"] or "", '' if public_people else r["private_note"] or "", " ".join(tags)])
            s = _match(blob, terms)
            if s:
                scores.append({"kind": "person", "id": r["id"], "title": r["name"],
                               "subtitle": r["relation"] or "联系人",
                               "snippet": '' if public_people else (r["contact"] or "")[:120], "tags": tags, "score": s})

    # ---- 云端资料（按扩展表读取；无数据不影响）
    if kind_ok("file"):
        try:
            rows = conn.execute("SELECT f.* FROM files f JOIN records r ON r.id=f.id WHERE " + scope_sql).fetchall()
        except sqlite3.Error:
            rows = []
        for r in rows:
            tags = jloads(r["tags"], [])
            if date or date_from or date_to:
                if not _date_ok((r["created_at"] or "")[:10], date, date_from, date_to):
                    continue
            if subject and subject.lower() not in (r["subject"] or "").lower():
                continue
            if tag and tag not in tags:
                continue
            if person_id and r["id"] not in reachable:
                continue
            blob = " ".join([r["name"] or "", r["description"] or "", r["subject"] or "", " ".join(tags)])
            s = _match(blob, terms)
            if s:
                scores.append({"kind": "file", "id": r["id"], "title": r["name"],
                               "subtitle": f'{r["subject"] or "云端资料"} · {r["mime"] or "文件"}',
                               "snippet": (r["description"] or "")[:120], "tags": tags, "score": s})

    # ---- 复盘
    if kind_ok("review"):
        try:
            rows = conn.execute('SELECT v.* FROM reviews v JOIN records r ON r.id=v.id WHERE '+scope_sql).fetchall()
        except sqlite3.Error:
            rows = []
        for r in rows:
            if date or date_from or date_to:
                per = r["period"] or ""
                if date and not (per == date or per == date[:7] or per.startswith(date[:7])):
                    continue
                if date_from and per < date_from[:7]:
                    continue
                if date_to and per > date_to[:7]:
                    continue
            if subject or person_id or tag:
                continue  # 复盘不参与这些筛选
            blob = " ".join([r["title"] or "", r["content"] or "", r["user_text"] or "", r["period"] or ""])
            s = _match(blob, terms)
            if s:
                scores.append({"kind": "review", "id": r["id"], "title": r["title"] or f'{r["period"]} 复盘',
                               "subtitle": f'{r["period"]} · {"日复盘" if r["kind"] == "daily" else "月复盘"}',
                               "snippet": (r["content"] or r["user_text"] or "")[:120], "tags": [], "score": s})

    scores.sort(key=lambda x: (-x["score"], x["kind"], x["id"]))
    scores = scores[: max(0, int(limit))]
    groups = {g: [] for g in GROUPS}
    for x in scores:
        key = {"grade": "grades", "event": "events", "person": "people", "file": "files", "review": "reviews"}[x["kind"]]
        groups[key].append(x)
    return {"query": q, "groups": groups, "total": len(scores)}
