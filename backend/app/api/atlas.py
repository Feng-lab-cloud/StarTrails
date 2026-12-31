"""星图只读投影。只返回可导航的标题和真实的无向关联。"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends

from ..core import jdump, jloads, shift_date, today_str, weekday_zh
from .deps import get_db

router = APIRouter(prefix="/api", tags=["atlas"])

PAGE_LIMIT = 8
NEIGHBOR_LIMIT = 24

# 先选复盘和日程，其他类别优先展示能与已选节点连线的记录。
# 表名、类型、页面、标题和日期表达式均来自内部白名单。
PAGES = (
    ("reviews", "review", "reviews", "coalesce(nullif(t.title, ''), t.period || ' 复盘')",
     "CASE WHEN length(t.period)=7 THEN t.period || '-01' ELSE t.period END"),
    ("events", "event", "calendar", "t.title", "t.date"),
    ("grades", "grade", "grades", "t.subject || ' · ' || t.exam_name", "t.exam_date"),
    ("people", "person", "people", "t.name", "coalesce(nullif(t.next_follow_up,''),substr(t.updated_at,1,10))"),
    ("files", "file", "files", "t.name", "substr(t.updated_at,1,10)"),
)


def _sources(raw: str) -> set[str]:
    """只从当前快照的结构化来源取编号，不从备注、正文或旧版本推断关联。"""
    snapshot = jloads(raw, {})
    if not isinstance(snapshot, dict):
        return set()

    def entries(obj, key):
        items = obj.get(key)
        return items if isinstance(items, list) else []

    ids = entries(snapshot, "done_event_ids").copy()
    for group in ("events", "grade_changes", "absences", "people", "materials", "missing", "tomorrow_plan"):
        ids.extend(item.get("id") for item in entries(snapshot, group) if isinstance(item, dict))
    for metric in entries(snapshot, "metrics"):
        if isinstance(metric, dict):
            ids.extend(entries(metric, "record_ids"))
    return {rid for rid in ids if isinstance(rid, str) and rid.startswith(("E-", "G-", "P-", "F-"))}


def _recent(conn, sample, today):
    """分组摘要不随焦点切换，统计和最近记录来自同一批查询。"""
    counts, by_page = {}, {}
    for table, kind, page, title, day in PAGES:
        rows = conn.execute(f"""
            SELECT t.id, {title} AS title, {day} AS day, count(*) OVER () AS total
            FROM {table} t JOIN records r ON r.id=t.id
            WHERE r.kind=? AND r.is_sample=?
            ORDER BY coalesce(abs(julianday(day)-julianday(?)),1e9), t.updated_at DESC, t.id DESC
            LIMIT ?
        """, (kind, sample, today, PAGE_LIMIT)).fetchall()
        counts[page] = rows[0]["total"] if rows else 0
        by_page[page] = [{"id": row["id"], "title": row["title"], "page": page} for row in rows]
    return counts, by_page


def _graph(conn, sample, today, next_id, focus, by_page, counts):
    adjacent = defaultdict(set)

    def connect(a, b):
        if a != b:
            adjacent[a].add(b)
            adjacent[b].add(a)

    # 即使导入数据中存在错域的关联，也不能让它参与节点排序。
    for a, b in conn.execute("""
        WITH pairs(a,b) AS (
            SELECT a_id, b_id FROM links WHERE is_sample = :sample
            UNION ALL
            SELECT review_id, event_id FROM review_suggestions WHERE status = 'accepted'
        )
        SELECT a,b FROM pairs
        JOIN records x ON x.id = a AND x.is_sample = :sample
        JOIN records y ON y.id = b AND y.is_sample = :sample
    """, {"sample": sample}):
        connect(a, b)

    if focus and not conn.execute("SELECT 1 FROM records WHERE id=? AND is_sample=?", (focus, sample)).fetchone():
        focus = ""
    # 反向聚焦时只解析可能含有该编号的快照，仍需检查编号所在字段。
    if focus and by_page["reviews"]:
        for rid, raw in conn.execute("""
            SELECT v.id, v.snapshot FROM reviews v JOIN records r ON r.id=v.id
            WHERE r.kind='review' AND r.is_sample=? AND (v.id=? OR instr(v.snapshot,?)>0)
        """, (sample, focus, jdump(focus))):
            sources = _sources(raw)
            if rid == focus:
                for source in sources:
                    connect(rid, source)
            elif focus in sources:
                connect(rid, focus)

    # 先按数据域排除失效来源，再限制焦点的直接邻居数。编号列表作为参数传入。
    neighbors = adjacent.get(focus, set())
    pinned = {rid for rid, in conn.execute("""
        SELECT id FROM records WHERE is_sample=? AND id IN (SELECT value FROM json_each(?))
        ORDER BY updated_at DESC, id DESC LIMIT ?
    """, (sample, jdump(list(neighbors)), NEIGHBOR_LIMIT))} if neighbors else set()
    hidden = neighbors - pinned
    hidden_ids = jdump(list(hidden))
    if focus:
        pinned.add(focus)

    nodes = {}
    linked = jdump(list(adjacent))
    pinned_ids = jdump(list(pinned))
    for table, kind, page, title, day in PAGES:
        if not by_page[page]:
            continue
        # 小类别已完整取回，无需再排序或读取一次业务表。
        if counts[page] <= PAGE_LIMIT and page != "reviews":
            nodes.update((item["id"], item) for item in by_page[page] if item["id"] not in hidden)
            continue
        related = {other for rid in nodes for other in adjacent.get(rid, ())}
        recent = [item["id"] for item in by_page[page][:3]]
        rows = conn.execute(f"""
            SELECT t.id, {title} AS title, {day} AS day FROM {table} t JOIN records r ON r.id=t.id
            WHERE r.kind=:kind AND r.is_sample=:sample
                AND t.id NOT IN (SELECT value FROM json_each(:hidden))
            ORDER BY t.id=:focus DESC, t.id IN (SELECT value FROM json_each(:pinned)) DESC,
                t.id=:next DESC, t.id IN (SELECT value FROM json_each(:recent)) DESC,
                coalesce(day=:today,0) DESC,
                t.id IN (SELECT value FROM json_each(:related)) DESC,
                t.id IN (SELECT value FROM json_each(:linked)) DESC,
                coalesce(abs(julianday(day)-julianday(:today)),1e9), t.updated_at DESC, t.id DESC
            LIMIT :limit
        """, {"kind": kind, "sample": sample, "hidden": hidden_ids, "focus": focus, "next": next_id,
              "today": today, "pinned": pinned_ids, "related": jdump(list(related)),
              "recent": jdump(recent), "linked": linked, "limit": PAGE_LIMIT + len(pinned)})
        for i, row in enumerate(rows):
            rid = row["id"]
            if i >= PAGE_LIMIT and rid not in pinned:
                break
            nodes[rid] = {"id": rid, "title": row["title"], "page": page}
        if page == "reviews" and nodes:
            for rid, raw in conn.execute("SELECT id,snapshot FROM reviews WHERE id IN (SELECT value FROM json_each(?))",
                                         (jdump(list(nodes)),)):
                for source in _sources(raw):
                    connect(rid, source)

    edges = [{"source": a, "target": b} for a in nodes for b in sorted(adjacent.get(a, ()))
             if a < b and b in nodes]
    return sorted(nodes.values(), key=lambda n: (n["id"] != focus, n["id"] not in pinned)), edges


@router.get("/atlas")
def atlas(scope: Literal["real", "sample"] = "real", focus: str = "", conn: sqlite3.Connection = Depends(get_db)):
    # 同一次请求的时钟、计数和节点使用同一份 SQLite 读快照。
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    sample = int(scope == "sample")
    today = today_str(conn)
    counts, by_page = _recent(conn, sample, today)
    done, total = conn.execute("""
        SELECT count(CASE WHEN e.status='done' THEN 1 END), count(*)
        FROM events e JOIN records r ON r.id=e.id
        WHERE r.kind='event' AND r.is_sample=? AND e.date=?
    """, (sample, today)).fetchone()
    # 与今日视图一致，先看今天的计划，再看后 14 天，未定时的任务在当天末尾。
    upcoming = conn.execute("""
        SELECT e.id,e.title FROM events e JOIN records r ON r.id=e.id
        WHERE r.kind='event' AND r.is_sample=? AND e.date BETWEEN ? AND ? AND e.status='planned'
        ORDER BY e.date, coalesce(e.start_time,'99:99'), e.id LIMIT 1
    """, (sample, today, shift_date(today, 14))).fetchone()
    nodes, edges = _graph(conn, sample, today, upcoming["id"] if upcoming else "", focus, by_page, counts)
    return {"counts": counts, "byPage": by_page, "nodes": nodes, "edges": edges,
            "date": today, "weekday": weekday_zh(today),
            "done": done, "total": total, "next": dict(upcoming) if upcoming else None}
