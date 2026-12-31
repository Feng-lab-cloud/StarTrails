"""星轨 · t2 核心数据层与 API 回归测试。

运行：  cd backend && python -m pytest -q
覆盖：稳定编号、成绩与目标、CSV 预览去重、日程与时长、人际星图、全局检索、
     示例数据隔离、备份恢复、设置与测试时钟。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from auth_client import authenticated_client

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "test.db", tmp_path)
    with authenticated_client(app) as c:
        yield c


def add_grade(client, **over):
    body = {"subject": "数学", "exam_name": "函数单元测", "exam_date": "2026-09-23",
            "score": 75, "full_score": 100, "tags": ["函数"]}
    body.update(over)
    r = client.post("/api/grades", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def add_math_pair(client):
    g1 = add_grade(client)  # G1 75/100 @09-23
    g2 = add_grade(client, exam_date="2026-09-30", score=96, full_score=120)  # G2 96/120 @09-30
    return g1, g2


# ---------------------------------------------------------------------------
# 基础 / 空状态
# ---------------------------------------------------------------------------

def test_health_settings_and_empty_state(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["version"] == "0.5.0"
    s = client.get("/api/settings").json()
    assert s["timezone"] == "Asia/Shanghai"
    assert s["reduce_motion"] is False
    assert s["test_clock"] in ("", None)
    counts = client.get("/api/stats", params={"scope": "real"}).json()["counts"]
    assert counts == {"grades": 0, "events": 0, "people": 0, "files": 0, "reviews": 0}
    t = client.get("/api/today", params={"date": "2026-09-30"}).json()
    assert t["summary"]["total"] == 0 and t["summary"]["actual_minutes"] == 0
    assert t["timeline"] == [] and t["counts"]["total"] == 0
    assert client.get("/api/sample/status").json()["count"] == 0


def test_frontend_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "<title>星轨" in r.text


# ---------------------------------------------------------------------------
# A02 成绩：得分率、趋势、目标
# ---------------------------------------------------------------------------

def test_a02_grade_trend_and_goal(client):
    g1, g2 = add_math_pair(client)
    assert g1["id"] == "G-0001" and g2["id"] == "G-0002"
    assert g1["score_rate"] == 75.0 and g2["score_rate"] == 80.0
    assert g1["term"] == "2026-2027 学年 秋季学期"
    assert g2["tags"] == ["函数"]

    ov = client.get("/api/grades/overview", params={"subject": "数学"}).json()
    assert [p["id"] for p in ov["points"]] == ["G-0001", "G-0002"]
    assert [p["score_rate"] for p in ov["points"]] == [75.0, 80.0]
    assert [p["delta_pp"] for p in ov["points"]] == [None, 5.0]
    assert ov["stats"]["average_rate"] == 77.5
    assert ov["latest"]["id"] == "G-0002"
    assert ov["terms"] == ["2026-2027 学年 秋季学期"]
    assert client.get("/api/grades/subjects", params={"scope": "real"}).json()["subjects"] == ["数学"]

    r = client.post("/api/grades/goals", json={"subject": "数学", "term": ov["terms"][0], "target_rate": 85})
    assert r.status_code == 200, r.text
    ov2 = client.get("/api/grades/overview", params={"subject": "数学"}).json()
    assert ov2["goal"]["target_rate"] == 85.0
    assert ov2["gap_to_goal_pp"] == 5.0


def test_grade_absence_is_not_zero_and_not_in_average(client):
    g = add_grade(client, exam_date="2026-10-09", exam_name="第二次月考",
                  score=None, full_score=100, status="absent", tags=[])
    assert g["status"] == "absent" and g["score"] is None and g["score_rate"] is None
    ov = client.get("/api/grades/overview", params={"subject": "数学"}).json()
    assert ov["stats"]["count"] == 1 and ov["stats"]["absent_count"] == 1
    assert ov["stats"]["normal_count"] == 0 and ov["stats"]["average_rate"] is None
    assert ov["points"] == []


def test_grade_validation_rejects_impossible_scores(client):
    r = client.post("/api/grades", json={"subject": "数学", "exam_name": "坏数据", "exam_date": "2026-09-23",
                                           "score": 120, "full_score": 100})
    assert r.status_code >= 400
    r2 = client.post("/api/grades", json={"subject": "数学", "exam_name": "坏数据", "exam_date": "2026-09-23",
                                            "score": -1, "full_score": 100})
    assert r2.status_code >= 400


# ---------------------------------------------------------------------------
# B01 CSV 预览：重复、非法、缺考
# ---------------------------------------------------------------------------

def test_b01_csv_preview_dedupe_and_commit(client):
    g2 = add_grade(client, exam_date="2026-09-30", score=96, full_score=120)
    csv = "\n".join([
        "日期,科目,测验名称,得分,满分,状态,知识点,备注",
        "2026-09-30,数学,函数单元测,96,120,,,",
        "2026-10-08,数学,第一次月考,80,100,,,",
        "2026-10-08,数学,第一次月考,82,100,,,",
        "2026-10-09,数学,第二次月考,,,缺考,,",
        "2026-10-10,数学,第三次月考,-5,100,,,",
        "2026-10-11,数学,第三次月考,121,120,,,",
        "2026-10-12,数学,第四次月考,50,0,,,",
    ])
    p = client.post("/api/grades/import/preview", json={"csv": csv})
    assert p.status_code == 200, p.text
    pv = p.json()
    assert pv["summary"] == {"total": 7, "ok": 1, "absent": 1, "duplicate": 2, "invalid": 3}
    assert pv["before_count"] == 1
    by_line = {r["line"]: r for r in pv["rows"]}
    assert by_line[2]["verdict"] == "duplicate" and by_line[2]["duplicate_of"] == g2["id"]
    assert by_line[3]["verdict"] == "ok"
    assert by_line[4]["verdict"] == "duplicate" and "第 3 行" in by_line[4]["duplicate_of"]
    assert by_line[5]["verdict"] == "absent"
    assert by_line[6]["verdict"] == "invalid" and any("负分" in x for x in by_line[6]["reasons"])
    assert by_line[7]["verdict"] == "invalid" and any("得分超过满分" in x for x in by_line[7]["reasons"])
    assert by_line[8]["verdict"] == "invalid" and any("满分为零" in x for x in by_line[8]["reasons"])

    # 取消 = 不调用 commit；库中仍只有 1 条
    assert client.get("/api/grades").json()["total"] == 1

    c = client.post("/api/grades/import/commit", json={"batch_id": pv["batch_id"], "lines": [3, 5]})
    assert c.status_code == 200, c.text
    cj = c.json()
    assert len(cj["created"]) == 2 and cj["before_count"] == 1 and cj["after_count"] == 3
    assert len(cj["skipped"]) == 0
    grades = client.get("/api/grades").json()["items"]
    assert len(grades) == 3
    absent = [g for g in grades if g["status"] == "absent"]
    assert len(absent) == 1 and absent[0]["score"] is None and absent[0]["score_rate"] is None
    ov = client.get("/api/grades/overview", params={"subject": "数学"}).json()
    assert ov["stats"]["normal_count"] == 2 and ov["stats"]["absent_count"] == 1


# ---------------------------------------------------------------------------
# A04 / A05 日程、双向关联、完成与日历
# ---------------------------------------------------------------------------

def seed_a04(client):
    g1, g2 = add_math_pair(client)
    p = client.post("/api/people", json={
        "name": "小林", "relation": "同学", "relations": ["同学"],
        "next_follow_up": "2026-09-30", "contact": "虚构联系方式 13800000000",
        "private_note": "NOTE_PRIVATE_42", "tags": [],
    }).json()
    ev = client.post("/api/events", json={
        "title": "数学 函数专题复习", "date": "2026-09-30",
        "start_time": "19:00", "end_time": "19:45",
        "grade_id": g2["id"], "attendee_ids": [p["id"]],
    }).json()
    return g1, g2, p, ev


def test_a04_event_inherits_grade_and_linked_both_ways(client):
    g1, g2, p, ev = seed_a04(client)
    assert p["id"] == "P-0001" and ev["id"] == "E-0001"
    assert ev["subject"] == "数学"            # 从 G2 自动带入科目
    assert ev["tags"] == ["函数"]              # 从 G2 的标签带入
    assert ev["planned_minutes"] == 45         # 19:00→19:45
    assert ev["grade"]["id"] == g2["id"]
    assert [a["id"] for a in ev["attendees"]] == [p["id"]]
    assert ev["status"] == "planned"

    e2 = client.get(f"/api/events/{ev['id']}").json()
    kinds = {(l["kind"], l["other_id"]) for l in e2["links"]}
    assert ("grade", g2["id"]) in kinds and ("attendee", p["id"]) in kinds

    g2d = client.get(f"/api/grades/{g2['id']}").json()
    assert any(l["kind"] == "grade" and l["other_id"] == ev["id"] for l in g2d["links"])
    pd = client.get(f"/api/people/{p['id']}").json()
    assert any(l["kind"] == "attendee" and l["other_id"] == ev["id"] for l in pd["links"])
    assert pd["private_note"] == "NOTE_PRIVATE_42"


def test_a05_complete_calendar_and_search_combination(client):
    g1, g2, p, ev = seed_a04(client)
    eid = ev["id"]
    r = client.post(f"/api/events/{eid}/complete", json={"actual_minutes": 40, "note": "第 3 题仍需重做"})
    assert r.status_code == 200
    done = r.json()
    assert done["status"] == "done" and done["actual_minutes"] == 40
    assert done["planned_minutes"] == 45 and done["note"] == "第 3 题仍需重做"

    t = client.get("/api/today", params={"date": "2026-09-30"}).json()
    assert t["summary"]["done"] == 1 and t["summary"]["actual_minutes"] == 40
    assert t["summary"]["planned_minutes"] == 45

    ov = client.get("/api/grades/overview", params={"subject": "数学"}).json()
    assert ov["actual_minutes"] == 40 and ov["planned_minutes"] == 45
    assert [e["id"] for e in ov["linked_events"]] == [eid]

    # 人物时间线仅一条对应互动
    pd = client.get(f"/api/people/{p['id']}").json()
    assert [e["id"] for e in pd["timeline"]] == [eid]

    # 条件组合筛选（09-30 + 数学 + 小林 + 函数）
    combo = client.get("/api/events", params={"date": "2026-09-30", "subject": "数学",
                                                 "person_id": p["id"], "tag": "函数"}).json()
    assert [e["id"] for e in combo["items"]] == [eid]
    none = client.get("/api/events", params={"date": "2026-09-30", "subject": "英语",
                                                "person_id": p["id"], "tag": "函数"}).json()
    assert none["total"] == 0

    s = client.get("/api/search", params={"q": "函数", "scope": "real"}).json()
    assert s["total"] >= 2
    assert any(x["id"] == g2["id"] for x in s["groups"]["grades"])
    assert any(x["id"] == eid for x in s["groups"]["events"])
    assert client.get("/api/search", params={"q": "无关科目"}).json()["total"] == 0

    m = client.get("/api/calendar/month", params={"year": 2026, "month": 9}).json()
    assert m["summary"]["done"] == 1 and m["summary"]["actual_minutes"] == 40
    d30 = next(d for d in m["days"] if d["date"] == "2026-09-30")
    assert d30["has_events"] is True and d30["done"] == 1 and d30["actual_minutes"] == 40


def test_b02_reschedule_keeps_status_and_id(client):
    g1, g2, p, ev = seed_a04(client)
    eid = ev["id"]
    client.post(f"/api/events/{eid}/complete", json={"actual_minutes": 40})

    # 整体改期到 10-01 同时段：保留 done 和 40 分钟，编号不变
    r = client.post(f"/api/events/{eid}/reschedule", json={"date": "2026-10-01"})
    assert r.status_code == 200
    j = r.json()
    assert j["moved_from"] == "2026-09-30" and j["moved_to"] == "2026-10-01"
    assert j["kept_status"] == "done" and j["kept_actual_minutes"] == 40
    assert j["event"]["id"] == eid and j["event"]["date"] == "2026-10-01"
    assert j["event"]["status"] == "done" and j["event"]["actual_minutes"] == 40
    assert j["event"]["start_time"] == "19:00" and j["event"]["end_time"] == "19:45"

    sep = client.get("/api/calendar/month", params={"year": 2026, "month": 9}).json()["summary"]
    octo = client.get("/api/calendar/month", params={"year": 2026, "month": 10}).json()["summary"]
    assert sep["done"] == 0 and sep["actual_minutes"] == 0
    assert octo["done"] == 1 and octo["actual_minutes"] == 40
    t30 = client.get("/api/today", params={"date": "2026-09-30"}).json()
    t01 = client.get("/api/today", params={"date": "2026-10-01"}).json()
    assert t30["summary"]["done"] == 0 and t30["summary"]["actual_minutes"] == 0
    assert t01["summary"]["done"] == 1 and t01["summary"]["actual_minutes"] == 40
    # 成绩 G2 留在 9 月
    assert client.get(f"/api/grades/{g2['id']}").json()["exam_date"] == "2026-09-30"


# ---------------------------------------------------------------------------
# 人际：多值关系、星图、跟进
# ---------------------------------------------------------------------------

def test_people_relations_graph_follow_up(client):
    p1 = client.post("/api/people", json={"name": "小林", "relation": "同学", "relations": ["同学", "学习搭子"],
                                            "next_follow_up": "2026-09-30"}).json()
    p2 = client.post("/api/people", json={"name": "张三", "relation": "同学", "relations": ["同学"]}).json()
    assert p1["relations"] == ["同学", "学习搭子"]
    link = client.post("/api/people/link", json={"a_id": p1["id"], "b_id": p2["id"], "label": "同班同学"}).json()
    assert link["id"] is not None

    g = client.get("/api/people/graph").json()
    assert g["people_count"] == 2 and g["edge_count"] == 1
    assert g["edges"][0]["kind"] == "peer" and g["edges"][0]["label"] == "同班同学"
    assert {g["edges"][0]["source"], g["edges"][0]["target"]} == {p1["id"], p2["id"]}
    p1d = client.get(f"/api/people/{p1['id']}").json()
    assert any(l["other_id"] == p2["id"] for l in p1d["links"])

    # 共同参与日程 → 星图共享事件边（未显式相连的一对）
    p3 = client.post("/api/people", json={"name": "王五", "relation": "同学"}).json()
    ev = client.post("/api/events", json={"title": "小组复习", "date": "2026-09-30",
                                            "attendee_ids": [p1["id"], p3["id"]]}).json()
    g2 = client.get("/api/people/graph").json()
    assert g2["edge_count"] == 2 and any(e["kind"] == "shared_event" for e in g2["edges"])

    # 到期待跟进
    client.patch("/api/settings", json={"test_clock": "2026-09-30T20:00:00+08:00"})
    due = client.get("/api/people", params={"due": "true"}).json()
    assert [x["id"] for x in due["items"]] == [p1["id"]]
    out = client.post(f"/api/people/{p1['id']}/follow-up", json={"date": None}).json()
    assert out["next_follow_up"] is None


# ---------------------------------------------------------------------------
# 稳定编号 & 重编号不回收
# ---------------------------------------------------------------------------

def test_ids_are_stable_and_never_reused(client):
    a = add_grade(client)
    assert a["id"] == "G-0001"
    client.delete(f"/api/grades/{a['id']}")
    b = add_grade(client)
    assert b["id"] == "G-0002"
    ev = client.post("/api/events", json={"title": "x", "date": "2026-09-30"}).json()
    assert ev["id"] == "E-0001"
    client.delete(f"/api/events/{ev['id']}")
    ev2 = client.post("/api/events", json={"title": "y", "date": "2026-09-30"}).json()
    assert ev2["id"] == "E-0002"
    p = client.post("/api/people", json={"name": "甲"}).json()
    assert p["id"] == "P-0001"


# ---------------------------------------------------------------------------
# 示例数据隔离 / 备份恢复 / 设置
# ---------------------------------------------------------------------------

def test_sample_scope_isolation(client):
    add_grade(client)
    r = client.post("/api/sample/load").json()
    assert r["created"] == 16
    assert client.get("/api/stats", params={"scope": "real"}).json()["counts"]["grades"] == 1
    assert client.get("/api/stats", params={"scope": "sample"}).json()["counts"]["grades"] == 7
    assert client.get("/api/today", params={"scope": "sample"}).status_code == 200
    assert client.get("/api/sample/status").json()["count"] == 16
    again = client.post("/api/sample/load").json()
    assert again["created"] == 0 and again.get("already") is True
    client.post("/api/sample/clear")
    assert client.get("/api/sample/status").json()["count"] == 0
    assert client.get("/api/stats", params={"scope": "real"}).json()["counts"]["grades"] == 1


def test_backup_export_restore_roundtrip(client, tmp_path):
    g1, g2, p, ev = seed_a04(client)
    payload = client.get("/api/backup/export").json()
    assert payload["format"] == "startrail.backup" and payload["counts"]["grades"] == 2

    # 改动：删除成绩；再恢复 → 编号、关联都回来
    client.delete(f"/api/grades/{g2['id']}")
    assert client.get("/api/grades").json()["total"] == 1
    r = client.post("/api/backup/restore", json={"payload": payload})
    assert r.status_code == 200
    assert r.json()["records_after"] == len(payload["tables"]["records"])
    assert client.get(f"/api/grades/{g2['id']}").json()["exam_name"] == "函数单元测"
    evd = client.get(f"/api/events/{ev['id']}").json()
    assert evd["grade"]["id"] == g2["id"] and any(a["id"] == p["id"] for a in evd["attendees"])

    f = client.post("/api/backup/file").json()
    assert Path(f["path"]).exists() and f["bytes"] > 0
    assert any(x["name"] == f["name"] for x in client.get("/api/backup/list").json()["items"])


def test_settings_test_clock_reduce_motion(client):
    r = client.patch("/api/settings", json={"test_clock": "2026-09-30T20:00:00+08:00", "reduce_motion": True})
    assert r.status_code == 200
    s = client.get("/api/settings").json()
    assert s["reduce_motion"] is True and s["test_clock"].startswith("2026-09-30")
    t = client.get("/api/today").json()
    assert t["date"] == "2026-09-30" and t["is_test_clock"] is True
    client.patch("/api/settings", json={"test_clock": ""})
    assert client.get("/api/settings").json()["test_clock"] == ""
