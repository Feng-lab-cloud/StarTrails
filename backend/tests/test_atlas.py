"""只使用新建的临时库，覆盖星图数据域、聚焦和隐私边界。"""
from contextlib import closing

import pytest
from auth_client import authenticated_client

from app import db
from app.api import deps
from app.core import jdump, register_record, shift_date
from app.main import create_app
from app.serializers import create_link
from app.services import events, grades, people, reviews, sample


TODAY = "2026-09-30"
PAGES = {"calendar", "grades", "files", "reviews", "people"}


@pytest.fixture
def store(tmp_path):
    app = create_app(data_dir=tmp_path)
    with closing(db.connect(app.state.db_path)) as conn, authenticated_client(app) as client:
        db.set_setting(conn, "test_clock", "2026-09-29T16:30:00+00:00")
        yield conn, client


def _get(client, **params):
    response = client.get("/api/atlas", params=params)
    assert response.status_code == 200, response.text
    result = response.json()
    assert set(result) == {"counts", "nodes", "edges", "byPage", "date", "weekday", "done", "total", "next"}
    assert set(result["counts"]) == set(result["byPage"]) == PAGES
    for page, rows in result["byPage"].items():
        assert len(rows) == min(result["counts"][page], 8)
        assert all(set(row) == {"id", "title", "page"} and row["page"] == page for row in rows)
    ids = {node["id"] for node in result["nodes"]}
    assert len(ids) == len(result["nodes"])
    assert all(set(node) == {"id", "title", "page"} and node["page"] in PAGES for node in result["nodes"])
    seen = set()
    for edge in result["edges"]:
        assert set(edge) == {"source", "target"}
        pair = frozenset(edge.values())
        assert len(pair) == 2 and pair <= ids and pair not in seen
        seen.add(pair)
    return result


def test_atlas_empty_scope_clock_and_next(store):
    conn, client = store
    empty = _get(client)
    assert empty["date"] == TODAY and empty["weekday"] == "周三"
    assert empty["nodes"] == empty["edges"] == [] and not any(empty["counts"].values())
    assert empty["done"] == empty["total"] == 0 and empty["next"] is None
    for scope in ("all", "invalid", ""):
        assert client.get("/api/atlas", params={"scope": scope}).status_code == 422
    events.create_event(conn, dict(date=shift_date(TODAY, 15), title="超出两周"))
    events.create_event(conn, dict(date=shift_date(TODAY, -1), title="昨天"))
    assert _get(client)["next"] is None
    later = events.create_event(conn, dict(date=shift_date(TODAY, 14), title="两周后"))
    assert _get(client)["next"] == {"id": later["id"], "title": "两周后"}
    events.create_event(conn, dict(date=TODAY, title="不定时", kind="task"))
    timed = events.create_event(conn, dict(date=TODAY, title="定时", start_time="08:00"))
    assert _get(client)["next"] == {"id": timed["id"], "title": "定时"}


def test_atlas_relations_private_fields_and_no_writes(store):
    conn, client = store
    grades.create_grade(conn, dict(subject="数学", exam_name="单元考", exam_date=TODAY, score=87, note="PRIVATE"))
    people.create_person(conn, dict(name="某同学", private_note="PRIVATE", contact="PRIVATE"))
    register_record(conn, "F-0001", "file")
    conn.execute("INSERT INTO files(id,name,description,created_at,updated_at) VALUES('F-0001','试卷','PRIVATE',?,?)",
                 (TODAY, TODAY))
    events.create_event(conn, dict(title="复习", date=TODAY, grade_id="G-0001", attendee_ids=["P-0001"],
                                   material_ids=["F-0001"]))
    events.complete_event(conn, "E-0001", 30, "PRIVATE 第 3 题")
    create_link(conn, "E-0001", "G-0001", "other", "PRIVATE")
    report = reviews.generate_review(conn, "daily", TODAY)["review"]
    reviews.confirm_suggestion(conn, report["suggestions"][0]["id"])
    reviews.update_review(conn, report["id"], {"user_text": "PRIVATE", "content": "PRIVATE"})
    before = conn.execute("PRAGMA data_version").fetchone()[0]
    result = _get(client)
    assert conn.execute("PRAGMA data_version").fetchone()[0] == before
    assert "PRIVATE" not in str(result)
    assert result["counts"] == dict(calendar=2, grades=1, people=1, files=1, reviews=1)
    assert result["done"] == result["total"] == 1 and result["next"]["id"] == "E-0002"
    assert result["byPage"]["grades"][0]["title"] == "数学 · 单元考"
    pairs = {frozenset(edge.values()) for edge in result["edges"]}
    for rid in ("G-0001", "P-0001", "F-0001"):
        assert {"E-0001", rid} in pairs and {"R-0001", rid} in pairs
    assert {"E-0001", "R-0001"} in pairs and {"E-0002", "R-0001"} in pairs
    assert len(pairs) == 8


def test_atlas_scope_isolation_even_with_broken_links(store):
    conn, client = store
    sample.seed_sample(conn)
    real = events.create_event(conn, dict(date=TODAY, title="仅限真实域"))["id"]
    report = reviews.generate_review(conn, "daily", TODAY)["review"]["id"]
    conn.execute("UPDATE reviews SET snapshot=? WHERE id=?",
                 (jdump({"events": [{"id": "E-0001"}, {"id": "E-9999"}], "metrics": None}), report))
    conn.execute("INSERT INTO links(a_id,b_id,kind,created_at) VALUES(?, 'P-0001','bad',?)", (real, TODAY))
    conn.commit()
    real_graph = _get(client)
    assert _get(client, focus="P-0001") == real_graph
    assert real_graph["counts"] == dict(calendar=1, grades=0, people=0, files=0, reviews=1)
    assert _get(client, focus=report)["edges"] == []
    demo = _get(client, scope="sample")
    assert _get(client, scope="sample", focus=real) == demo
    assert demo["counts"] == dict(grades=7, calendar=6, people=3, files=0, reviews=0)
    assert demo["total"] == 3 and demo["done"] == 0 and len(demo["edges"]) == 5
    assert "仅限真实域" not in str(demo) and "示例微信" not in str(demo) and "分享过函数笔记" not in str(demo)


def test_atlas_focus_overflow_and_recent(store, monkeypatch):
    conn, client = store
    for i in range(31):
        people.create_person(conn, dict(name=f"同学{i}"))
    for i in range(12):
        events.create_event(conn, dict(title=f"学习{i}", date=shift_date(TODAY, i - 11),
                                       attendee_ids=[f"P-{n:04d}" for n in range(1, 31)] if i == 0 else []))
    result = _get(client)
    assert result["counts"]["people"] == 31 and result["counts"]["calendar"] == 12
    assert len(result["nodes"]) == 16 and result["byPage"]["calendar"][0]["id"] == "E-0012"
    assert "E-0012" in {node["id"] for node in result["nodes"]}
    statements = []

    def trace_connection(path):
        traced = db.connect(path)
        traced.set_trace_callback(statements.append)
        return traced

    monkeypatch.setattr(deps, "connect", trace_connection)
    focused = _get(client, focus="E-0001")
    assert 0 < len(statements) <= 20  # 30 条关联也不逐条查询标题或邻居。
    assert focused["nodes"][0]["id"] == "E-0001" and len(focused["edges"]) == 24
    assert focused["byPage"] == result["byPage"]
    assert _get(client, focus="P-0001")["nodes"][0]["id"] == "P-0001"


def test_atlas_focus_finds_old_review_by_source_id(store):
    conn, client = store
    events.create_event(conn, dict(title="早期日程", date=shift_date(TODAY, -12)))
    for i in range(12):
        rid = f"R-{i+1:04d}"
        register_record(conn, rid, "review")
        raw = jdump({"metrics": [{"record_ids": ["E-0001"]}]}) if i == 0 else jdump({"notes": ["E-0001"]})
        conn.execute("INSERT INTO reviews(id,kind,period,snapshot,created_at,updated_at) VALUES(?,'daily',?,?,?,?)",
                     (rid, shift_date(TODAY, i - 12), raw, TODAY, TODAY))
    conn.commit()
    assert _get(client)["edges"] == []
    for focus in ("E-0001", "R-0001"):
        graph = _get(client, focus=focus)
        assert graph["nodes"][0]["id"] == focus
        assert graph["edges"] == [{"source": "E-0001", "target": "R-0001"}]
