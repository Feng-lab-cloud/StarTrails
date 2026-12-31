"""成绩：录入校验、得分率与目标、CSV 预览去重导入。"""
from __future__ import annotations

import csv
import io
import sqlite3
import uuid
from dataclasses import dataclass

from ..core import AppError, jdump, jloads, next_record_id, norm_date, norm_tags, now_iso, record_is_sample, term_of, valid_iso_date
from ..serializers import grade_out, record_label


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def validate_grade(subject: str, exam_name: str, exam_date: str, score, full_score, status: str) -> None:
    if not (subject or "").strip():
        raise AppError("科目不能为空")
    if not (exam_name or "").strip():
        raise AppError("测验名称不能为空")
    if not valid_iso_date(norm_date(exam_date)):
        raise AppError("考试日期格式应为 YYYY-MM-DD")
    if status == "absent":
        return
    if score is None:
        raise AppError("请填写得分（缺考请把状态设为「缺考」）")
    if full_score is None:
        raise AppError("请填写满分")
    if float(full_score) <= 0:
        raise AppError("满分为零：满分必须大于 0")
    if float(score) < 0:
        raise AppError("负分：得分不能小于 0")
    if float(score) > float(full_score):
        raise AppError("得分超过满分：得分不能大于满分")


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def create_grade(conn: sqlite3.Connection, data: dict, is_sample: bool = False) -> dict:
    subject = (data.get("subject") or "").strip()
    exam_name = (data.get("exam_name") or "").strip()
    exam_date = norm_date(data.get("exam_date") or "")
    status = data.get("status") or "normal"
    score = data.get("score")
    full_score = data.get("full_score")
    if full_score is None:
        full_score = 100
    if status == "absent":
        score = None
    validate_grade(subject, exam_name, exam_date, score, full_score, status)
    gid = next_record_id(conn, "grade")
    ts = now_iso(conn)
    conn.execute(
        "INSERT INTO records(id, kind, is_sample, created_at, updated_at) VALUES(?,?,?,?,?)",
        (gid, "grade", 1 if is_sample else 0, ts, ts),
    )
    conn.execute(
        "INSERT INTO grades(id, subject, exam_name, exam_date, score, full_score, status, tags, note, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (gid, subject, exam_name, exam_date, float(score) if score is not None else None,
         float(full_score), status, jdump(norm_tags(data.get("tags"))), (data.get("note") or "").strip(), ts, ts),
    )
    conn.commit()
    return get_grade(conn, gid)


def get_grade(conn: sqlite3.Connection, gid: str) -> dict | None:
    row = conn.execute("SELECT * FROM grades WHERE id = ?", (gid,)).fetchone()
    if not row:
        return None
    return grade_out(conn, row, with_links=True)


def update_grade(conn: sqlite3.Connection, gid: str, patch: dict) -> dict:
    row = conn.execute("SELECT * FROM grades WHERE id = ?", (gid,)).fetchone()
    if not row:
        raise AppError("成绩不存在", 404, "not_found")
    merged = {
        "subject": patch.get("subject", row["subject"]),
        "exam_name": patch.get("exam_name", row["exam_name"]),
        "exam_date": patch.get("exam_date", row["exam_date"]),
        "score": patch.get("score", row["score"]),
        "full_score": patch.get("full_score", row["full_score"]),
        "status": patch.get("status", row["status"]),
        "tags": patch.get("tags", jloads(row["tags"], [])),
        "note": patch.get("note", row["note"]),
    }
    merged["subject"] = (merged["subject"] or "").strip()
    merged["exam_name"] = (merged["exam_name"] or "").strip()
    merged["exam_date"] = norm_date(merged["exam_date"])
    if merged["status"] == "absent":
        merged["score"] = None
    validate_grade(merged["subject"], merged["exam_name"], merged["exam_date"],
                   merged["score"], merged["full_score"], merged["status"])
    ts = now_iso(conn)
    conn.execute(
        "UPDATE grades SET subject=?, exam_name=?, exam_date=?, score=?, full_score=?, status=?, tags=?, note=?, updated_at=? WHERE id=?",
        (merged["subject"], merged["exam_name"], merged["exam_date"],
         float(merged["score"]) if merged["score"] is not None else None,
         float(merged["full_score"]), merged["status"], jdump(norm_tags(merged["tags"])),
         merged["note"] or "", ts, gid),
    )
    conn.execute("UPDATE records SET updated_at=? WHERE id=?", (ts, gid))
    conn.commit()
    return get_grade(conn, gid)


def delete_grade(conn: sqlite3.Connection, gid: str) -> None:
    if not conn.execute("SELECT 1 FROM grades WHERE id = ?", (gid,)).fetchone():
        raise AppError("成绩不存在", 404, "not_found")
    conn.execute("DELETE FROM links WHERE a_id = ? OR b_id = ?", (gid, gid))
    conn.execute("DELETE FROM grades WHERE id = ?", (gid,))
    conn.execute("DELETE FROM records WHERE id = ?", (gid,))
    conn.commit()


def list_grades(conn: sqlite3.Connection, scope: str = "real", subject: str = "",
                term: str = "", status: str = "", q: str = "") -> list[dict]:
    sql = "SELECT g.* FROM grades g JOIN records r ON r.id = g.id WHERE " + (
        "r.is_sample = 0" if scope == "real" else "r.is_sample = 1" if scope == "sample" else "1=1"
    )
    params: list = []
    if subject:
        sql += " AND g.subject = ?"
        params.append(subject)
    if status:
        sql += " AND g.status = ?"
        params.append(status)
    sql += " ORDER BY g.exam_date ASC, g.id ASC"
    rows = conn.execute(sql, params).fetchall()
    out = [grade_out(conn, r) for r in rows]
    if term:
        out = [g for g in out if g["term"] == term]
    if q:
        needle = q.lower()
        out = [g for g in out if needle in (g["exam_name"] + " " + g["subject"] + " " + g["note"] + " " + " ".join(g["tags"])).lower()]
    return out


def list_subjects(conn: sqlite3.Connection, scope: str = "real") -> list[str]:
    sql = "SELECT DISTINCT g.subject AS s FROM grades g JOIN records r ON r.id=g.id"
    params: tuple = ()
    if scope in ("real", "sample"):
        sql += " WHERE r.is_sample=?"
        params = (1 if scope == "sample" else 0,)
    sql += " ORDER BY g.subject"
    rows = conn.execute(sql, params).fetchall()
    return [r["s"] for r in rows]


# ---------------------------------------------------------------------------
# 目标 / 趋势
# ---------------------------------------------------------------------------

def set_goal(conn: sqlite3.Connection, subject: str, term: str, target_rate: float) -> dict:
    if not subject.strip():
        raise AppError("科目不能为空")
    if target_rate is None or not (0 < float(target_rate) <= 100):
        raise AppError("目标得分率应在 0 到 100 之间")
    conn.execute(
        "INSERT INTO grade_goals(subject, term, target_rate, updated_at) VALUES(?,?,?,?) "
        "ON CONFLICT(subject, term) DO UPDATE SET target_rate=excluded.target_rate, updated_at=excluded.updated_at",
        (subject.strip(), term, float(target_rate), now_iso(conn)),
    )
    conn.commit()
    return {"subject": subject.strip(), "term": term, "target_rate": float(target_rate)}


def get_goal(conn: sqlite3.Connection, subject: str, term: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM grade_goals WHERE subject = ? AND term = ?", (subject, term)
    ).fetchone()
    if not row:
        return None
    return {"subject": row["subject"], "term": row["term"], "target_rate": row["target_rate"],
            "updated_at": row["updated_at"]}


def list_goals(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM grade_goals ORDER BY subject").fetchall()
    return [dict(r) for r in rows]


def _linked_events_for_grades(conn: sqlite3.Connection, grade_ids: list[str]) -> list[dict]:
    if not grade_ids:
        return []
    marks = ",".join("?" for _ in grade_ids)
    rows = conn.execute(
        f"SELECT DISTINCT l.b_id AS eid FROM links l JOIN records rr ON rr.id = l.b_id "
        f"WHERE l.kind='grade' AND l.a_id IN ({marks}) AND rr.kind='event'", grade_ids
    ).fetchall()
    # links 是无向的，两端都查一遍
    rows2 = conn.execute(
        f"SELECT DISTINCT l.a_id AS eid FROM links l JOIN records rr ON rr.id = l.a_id "
        f"WHERE l.kind='grade' AND l.b_id IN ({marks}) AND rr.kind='event'", grade_ids
    ).fetchall()
    eids = sorted({r["eid"] for r in rows} | {r["eid"] for r in rows2})
    if not eids:
        return []
    marks2 = ",".join("?" for _ in eids)
    evs = conn.execute(f"SELECT * FROM events WHERE id IN ({marks2}) ORDER BY date, start_time", eids).fetchall()
    return [{"id": e["id"], "title": e["title"], "date": e["date"], "status": e["status"],
             "planned_minutes": e["planned_minutes"], "actual_minutes": e["actual_minutes"]} for e in evs]


def grades_overview(conn: sqlite3.Connection, subject: str = "", term: str = "", scope: str = "real") -> dict:
    """某科目/学期的得分率趋势、目标和关联投入。"""
    grades = list_grades(conn, scope=scope, subject=subject)
    if not term and grades:
        term = max(g["term"] for g in grades if g["term"]) if any(g["term"] for g in grades) else ""
    if term:
        grades = [g for g in grades if g["term"] == term]
    normal = [g for g in grades if g["status"] != "absent" and g["score_rate"] is not None]
    normal.sort(key=lambda g: (g["exam_date"], g["id"]))
    points = []
    prev_rate = None
    for g in normal:
        delta = None if prev_rate is None else round(g["score_rate"] - prev_rate, 2)
        points.append({
            "id": g["id"], "exam_name": g["exam_name"], "exam_date": g["exam_date"],
            "score_rate": g["score_rate"], "score": g["score"], "full_score": g["full_score"],
            "delta_pp": delta, "tags": g["tags"],
        })
        prev_rate = g["score_rate"]
    latest = points[-1] if points else None
    goal = get_goal(conn, subject, term) if subject and term and scope!='sample' else None
    gap = None
    if goal and latest:
        gap = round(goal["target_rate"] - latest["score_rate"], 2)
    linked_events = _linked_events_for_grades(conn, [g["id"] for g in grades])
    planned = sum(e["planned_minutes"] or 0 for e in linked_events if e["status"] != "cancelled")
    actual = sum(e["actual_minutes"] or 0 for e in linked_events if e["status"] == "done")
    absent_count = sum(1 for g in grades if g["status"] == "absent")
    rates = [p["score_rate"] for p in points]
    return {
        "subject": subject, "term": term,
        "points": points,
        "latest": latest,
        "goal": goal,
        "gap_to_goal_pp": gap,
        "linked_events": linked_events,
        "planned_minutes": planned,
        "actual_minutes": actual,
        "stats": {
            "count": len(grades),
            "normal_count": len(normal),
            "absent_count": absent_count,
            "average_rate": round(sum(rates) / len(rates), 2) if rates else None,
            "best_rate": max(rates) if rates else None,
        },
        "terms": sorted({g["term"] for g in list_grades(conn, scope=scope, subject=subject) if g["term"]}),
    }


# ---------------------------------------------------------------------------
# CSV 导入预览：重复、非法、缺考
# ---------------------------------------------------------------------------

_ALIASES = {
    "date": {"日期", "date", "考试日期", "exam_date"},
    "subject": {"科目", "subject", "学科"},
    "exam_name": {"测验名称", "测验", "名称", "exam_name", "exam", "考试名称", "name"},
    "score": {"得分", "分数", "score"},
    "full_score": {"满分", "full_score", "full"},
    "tags": {"知识点", "标签", "tags", "tag"},
    "note": {"备注", "note"},
    "status": {"状态", "status"},
}


def _norm_header(cell: str) -> str:
    c = (cell or "").strip().lstrip("\ufeff").lower()
    for key, aliases in _ALIASES.items():
        if c in aliases:
            return key
    return c


def _to_float(s):
    try:
        return float(str(s).strip())
    except (TypeError, ValueError):
        return None


def parse_grade_csv(conn: sqlite3.Connection, csv_text: str, scope: str = "real") -> list[dict]:
    """解析并逐行判定。返回 [{line, data, verdict, reasons, duplicate_of, selected_by_default}]"""
    text = (csv_text or "").replace("\r\n", "\n").replace("\r", "\n").strip("\ufeff")
    if not text.strip():
        raise AppError("CSV 内容为空")
    reader = csv.reader(io.StringIO(text))
    raw_rows = list(reader)
    if not raw_rows:
        raise AppError("CSV 内容为空")

    header = [_norm_header(c) for c in raw_rows[0]]
    # 如果第一行不像表头，就按默认列顺序处理
    if not any(h in ("date", "subject", "score") for h in header):
        header = ["date", "subject", "exam_name", "score", "full_score", "tags", "note", "status"]
        data_rows = [(1, raw_rows[0])] + list(enumerate(raw_rows[1:], start=2))
    else:
        data_rows = list(enumerate(raw_rows[1:], start=2))

    idx = {name: i for i, name in enumerate(header)}

    existing_list = list_grades(conn, scope="real" if scope == "real" else "sample" if scope == "sample" else "all")
    existing_keys = {}
    for g in existing_list:
        if g["status"] == "absent":
            continue
        existing_keys.setdefault((g["subject"].strip().lower(), g["exam_date"], g["exam_name"].strip().lower()), g["id"])

    seen_in_file: dict[tuple, int] = {}
    out: list[dict] = []
    for line, cells in data_rows:
        if not any((c or "").strip() for c in cells):
            continue  # 跳过空行
        def cell(name):
            i = idx.get(name)
            return (cells[i] if i is not None and i < len(cells) else "") or ""

        raw = {
            "date": cell("date").strip(),
            "subject": cell("subject").strip(),
            "exam_name": cell("exam_name").strip(),
            "score": cell("score").strip(),
            "full_score": cell("full_score").strip(),
            "tags": cell("tags").strip(),
            "note": cell("note").strip(),
            "status": cell("status").strip(),
        }
        reasons: list[str] = []
        status_raw = raw["status"].lower()
        is_absent = status_raw in ("缺考", "absent", "absentee", "缺")
        date_norm = raw["date"].replace("/", "-") if raw["date"] else ""
        if not date_norm or not valid_iso_date(date_norm):
            reasons.append(f"日期格式错误：{raw['date']!r}（应为 YYYY-MM-DD）")
        if not raw["subject"]:
            reasons.append("科目为空")
        if not raw["exam_name"]:
            reasons.append("测验名称为空")

        score_val = None
        full_val = None
        if is_absent:
            status = "absent"
            full_val = _to_float(raw["full_score"]) if raw["full_score"] else None
            if raw["score"]:
                # 缺考行不看得分，但仍保留数值无意义
                pass
        else:
            status = "normal"
            if raw["score"] == "":
                reasons.append("得分缺失")
            else:
                score_val = _to_float(raw["score"])
                if score_val is None:
                    reasons.append(f"得分不是数字：{raw['score']!r}")
            if raw["full_score"] == "":
                reasons.append("满分缺失")
            else:
                full_val = _to_float(raw["full_score"])
                if full_val is None:
                    reasons.append(f"满分不是数字：{raw['full_score']!r}")
            if score_val is not None and score_val < 0:
                reasons.append("负分：得分不能小于 0")
            if full_val is not None and full_val <= 0:
                reasons.append("满分为零：满分必须大于 0")
            if score_val is not None and full_val is not None and full_val > 0 and score_val > full_val:
                reasons.append("得分超过满分")

        data = {
            "exam_date": date_norm if date_norm else raw["date"],
            "subject": raw["subject"],
            "exam_name": raw["exam_name"],
            "score": score_val,
            "full_score": full_val if full_val is not None else (100.0 if is_absent else full_val),
            "status": status,
            "tags": norm_tags(raw["tags"]),
            "note": raw["note"],
        }
        verdict = "invalid" if reasons else ("absent" if is_absent else "ok")
        duplicate_of = None
        if not reasons:
            key = (raw["subject"].lower(), date_norm, raw["exam_name"].lower())
            if key in existing_keys:
                verdict = "duplicate"
                duplicate_of = existing_keys[key]
                reasons.append(f"与已有成绩重复（{duplicate_of}）")
            elif key in seen_in_file:
                verdict = "duplicate"
                duplicate_of = f"第 {seen_in_file[key]} 行"
                reasons.append(f"文件内重复（与第 {seen_in_file[key]} 行相同）")
            else:
                seen_in_file[key] = line
        out.append({
            "line": line,
            "raw": raw,
            "data": data,
            "verdict": verdict,
            "reasons": reasons,
            "duplicate_of": duplicate_of,
            "selected_by_default": verdict in ("ok", "absent"),
        })
    return out


_PREVIEWS: dict[str, dict] = {}


def preview_import(conn: sqlite3.Connection, csv_text: str, scope: str = "real") -> dict:
    rows = parse_grade_csv(conn, csv_text, scope=scope)
    batch_id = uuid.uuid4().hex[:12]
    _PREVIEWS[batch_id] = {"rows": rows, "scope": scope}
    before = len(list_grades(conn, scope=scope))
    summary = {
        "total": len(rows),
        "ok": sum(1 for r in rows if r["verdict"] == "ok"),
        "absent": sum(1 for r in rows if r["verdict"] == "absent"),
        "duplicate": sum(1 for r in rows if r["verdict"] == "duplicate"),
        "invalid": sum(1 for r in rows if r["verdict"] == "invalid"),
    }
    return {"batch_id": batch_id, "rows": rows, "summary": summary, "before_count": before}


def commit_import(conn: sqlite3.Connection, batch_id: str, lines: list[int]) -> dict:
    batch = _PREVIEWS.get(batch_id)
    if not batch:
        raise AppError("预览已失效，请重新预览 CSV", 404, "preview_expired")
    by_line = {r["line"]: r for r in batch["rows"]}
    before = len(list_grades(conn, scope=batch["scope"]))
    created, skipped = [], []
    # 重新计算当前库内的重复键，防止预览后数据被改动
    current = list_grades(conn, scope=batch["scope"])
    existing = {(g["subject"].strip().lower(), g["exam_date"], g["exam_name"].strip().lower())
                for g in current if g["status"] != "absent"}

    for line in lines:
        row = by_line.get(line)
        if not row:
            skipped.append({"line": line, "reason": "该行不在预览中"})
            continue
        if row["verdict"] == "invalid":
            skipped.append({"line": line, "reason": "非法行不能导入：" + "；".join(row["reasons"])})
            continue
        if row["verdict"] == "duplicate":
            skipped.append({"line": line, "reason": "重复行已跳过：" + "；".join(row["reasons"])})
            continue
        d = row["data"]
        key = (d["subject"].strip().lower(), d["exam_date"], d["exam_name"].strip().lower())
        if row["verdict"] == "ok" and key in existing:
            skipped.append({"line": line, "reason": "与当前库中已有成绩重复，已跳过"})
            continue
        g = create_grade(conn, d)
        existing.add(key)
        created.append({"line": line, "id": g["id"]})
    after = len(list_grades(conn, scope=batch["scope"]))
    # 只允许一次提交（重复提交同批返回 skipped）
    return {"created": created, "skipped": skipped, "before_count": before, "after_count": after}
