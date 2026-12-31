import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from fastapi.testclient import TestClient
from app.main import create_app

tmp = tempfile.mkdtemp()
app = create_app(os.path.join(tmp, "t.db"), tmp)
c = TestClient(app)

print("health", c.get("/api/health").status_code, c.get("/api/health").json())

g1 = c.post("/api/grades", json={"subject": "数学", "exam_name": "函数单元测", "exam_date": "2026-09-23", "score": 75, "full_score": 100, "tags": ["函数"]})
print("g1", g1.status_code, g1.json().get("id"), g1.json().get("score_rate"))
g2 = c.post("/api/grades", json={"subject": "数学", "exam_name": "函数单元测", "exam_date": "2026-09-30", "score": 96, "full_score": 120, "tags": ["函数"]})
print("g2", g2.status_code, g2.json().get("id"), g2.json().get("score_rate"))
ov = c.get("/api/grades/overview", params={"subject": "数学"}).json()
print("overview keys", list(ov.keys()))
print("points", [(p["exam_date"], p["score_rate"], p["delta_pp"]) for p in ov.get("points", [])])
print("stats", ov.get("stats"))
print("goal", ov.get("goal"))
print("goalset", c.post("/api/grades/goals", json={"subject": "数学", "term": ov.get("terms", ["?"])[0] if ov.get("terms") else "2026-2027 学年 秋季学期", "target_rate": 85}).status_code)
ov2 = c.get("/api/grades/overview", params={"subject": "数学"}).json()
print("gap", ov2.get("gap_to_goal_pp"))

ev = c.post("/api/events", json={"title": "数学 函数专题复习", "date": "2026-09-30", "start_time": "19:00", "end_time": "19:45", "grade_id": g2.json()["id"], "attendee_ids": []})
print("ev", ev.status_code, ev.json().get("id"), ev.json().get("planned_minutes"), ev.json().get("subject"), ev.json().get("tags"), ev.json().get("grade"))
eid = ev.json()["id"]
print("complete", c.post(f"/api/events/{eid}/complete", json={"actual_minutes": 40}).json().get("actual_minutes"))
print("today", c.get("/api/today", params={"date": "2026-09-30"}).json().get("summary"))
print("cal", c.get("/api/calendar/month", params={"year": 2026, "month": 9}).json().get("summary"))
print("search", c.get("/api/search", params={"q": "函数"}).json().get("total"))

p = c.post("/api/people", json={"name": "林知夏", "relation": "学姐", "relations": ["学姐", "学习搭子"]})
print("person", p.status_code, p.json().get("id"))
pid = p.json()["id"]
print("graph", c.get("/api/people/graph").json().get("people_count"))
print("patch", c.patch("/api/people/" + pid, json={"next_follow_up": "2026-09-30"}).json().get("next_follow_up"))
print("sample", c.post("/api/sample/load").json())
print("sample status", c.get("/api/sample/status").json())
print("today sample", c.get("/api/today", params={"scope": "sample"}).status_code)
ex = c.get("/api/backup/export")
print("export", ex.status_code, len(ex.content))
print("restore", c.post("/api/backup/restore", json={"payload": ex.json()}).status_code)
print("settings", c.get("/api/settings").json().get("timezone"))
