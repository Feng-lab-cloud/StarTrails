"""t3 验收：资料库云盘同步、复盘快照建议、AI 隐私边界、MCP 授权链路。"""
from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from auth_client import authenticated_client

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import cloud_store  # noqa: E402
from app import db as dbmod  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import ai as ai_svc  # noqa: E402
from app.services import mcp as mcp_svc  # noqa: E402


PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Title (FILE_PRIVATE_42) >>\nendobj\nhello startrail\n%%EOF\n"


def _client(tmp_path: Path) -> TestClient:
    app = create_app(tmp_path / "test.db", tmp_path)
    return authenticated_client(app)


def _grade(client: TestClient, **over):
    body = {
        "subject": "数学", "exam_name": "函数单元测", "exam_date": "2026-09-23",
        "score": 75, "full_score": 100, "tags": ["函数"],
    }
    body.update(over)
    r = client.post("/api/grades", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _seed(client: TestClient):
    """A02 的两条数学成绩 + 九月三十日完成 45 分钟计划、实际 40 分钟的事件 + 联系人。"""
    g1 = _grade(client)
    g2 = _grade(client, exam_name="函数月考", exam_date="2026-09-30", score=96, full_score=120)
    p = client.post("/api/people", json={
        "name": "小林", "contact": "13800000000", "relationship": "同学", "tags": ["数学搭子"],
        "private_note": "NOTE_PRIVATE_42 只写给自己",
    }).json()
    ev = client.post("/api/events", json={
        "title": "数学 函数专题复习", "date": "2026-09-30", "start_time": "19:00", "end_time": "19:45",
        "grade_id": g2["id"], "attendee_ids": [p["id"]], "tag": "复习",
    }).json()
    r = client.post(f"/api/events/{ev['id']}/complete", json={"actual_minutes": 40, "note": "第 3 题仍需重做"})
    assert r.status_code == 200, r.text
    ev = r.json()
    return g1, g2, p, ev


def _fake_webdav(monkeypatch):
    """内存版 WebDAV：记录 writes，可逐次切换失败形态。"""
    store: dict[str, bytes] = {}
    state = {"mode": "ok", "puts": 0}

    def put(cfg, path, data):
        state["puts"] += 1
        if state["mode"] == "offline":
            raise cloud_store.CloudError("无法连接云端：ConnectionError")
        store[path] = data
        return {"status": 201, "path": path}

    def get(cfg, path):
        if state["mode"] == "corrupt":
            return store[path] + b"tampered"
        return store[path]

    def delete(cfg, path):
        store.pop(path, None)

    monkeypatch.setattr(cloud_store, "webdav_put", put)
    monkeypatch.setattr(cloud_store, "webdav_get", get)
    monkeypatch.setattr(cloud_store, "webdav_delete", delete)
    return store, state


def _configure_cloud(client: TestClient):
    r = client.post("/api/cloud/config", json={
        "url": "http://127.0.0.1:9/dav", "username": "tester", "password": "fake-password",
    })
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ CI2 资料库 / 云盘 / 版本 / 关联

def test_files_webdav_sync_versions_links(tmp_path, monkeypatch):
    store, state = _fake_webdav(monkeypatch)
    with _client(tmp_path) as client:
        g1, g2, p, ev = _seed(client)
        cfg = _configure_cloud(client)
        assert cfg["configured"] is True and cfg["password_set"] is True
        assert "fake-password" not in json.dumps(cfg, ensure_ascii=False)

        content = PDF_BYTES
        r = client.post("/api/files", json={
            "name": "函数错题.pdf", "mime": "application/pdf",
            "content_base64": base64.b64encode(content).decode("ascii"),
            "grade_id": g2["id"], "person_ids": [p["id"]], "description": "待复习错题",
        })
        assert r.status_code == 201, r.text
        f = r.json()
        assert f["id"].startswith("F-")
        assert f["subject"] == "数学" and "函数" in f["tags"]
        assert f["state"] == "synced"
        assert f["version_count"] == 1
        v = f["versions"][0]
        assert v["version_no"] == 1 and v["state"] == "synced" and v["attempts"] == 1
        assert v["sha256"] and v["remote_path"] and v["verified_at"]
        assert store[v["remote_path"]] == content

        linked = {l["other_id"] for l in f["links"]}
        assert g2["id"] in linked and p["id"] in linked
        g2d = client.get(f"/api/grades/{g2['id']}").json()
        assert any(l["other_kind"] == "file" and l["other_id"] == f["id"] for l in g2d["links"])

        dl = client.get(f"/api/files/{f['id']}/download")
        assert dl.status_code == 200 and dl.content == content
        assert dl.headers.get("X-File-Source") == "cloud"
        vv = client.post(f"/api/files/{f['id']}/versions/{v['id']}/verify").json()
        assert vv["ok"] is True
        assert client.get("/api/files", params={"linked_id": g2["id"], "subject": "数学", "tag": "函数"}).json()["total"] == 1

        # 第二版本：断网 -> 校验失败 -> 恢复重试，原版仍在可读。
        content2 = content + b"\nversion 2 bytes\n"
        state["mode"] = "offline"
        r = client.post(f"/api/files/{f['id']}/versions", json={
            "content_base64": base64.b64encode(content2).decode("ascii"), "note": "v2",
        })
        assert r.status_code == 200, r.text
        f2 = r.json()
        v2 = f2["versions"][-1]
        assert f2["version_count"] == 2 and v2["state"] == "failed" and v2["attempts"] == 1
        assert "无法连接云端" in (v2["error"] or "")

        state["mode"] = "corrupt"
        vv2 = client.post(f"/api/files/{f['id']}/versions/{v2['id']}/retry").json()["versions"][-1]
        assert vv2["state"] == "failed" and vv2["attempts"] == 2
        assert "校验失败" in (vv2["error"] or "")

        state["mode"] = "ok"
        vv3 = client.post(f"/api/files/{f['id']}/versions/{v2['id']}/retry").json()["versions"][-1]
        assert vv3["state"] == "synced" and vv3["attempts"] == 3
        assert client.get(f"/api/files/{f['id']}/download").content == content2
        v1 = f["versions"][0]["id"]
        dl1 = client.get(f"/api/files/{f['id']}/download", params={"version_id": v1})
        assert dl1.status_code == 200 and dl1.content == content
        assert client.get(f"/api/files/{f['id']}").json()["version_count"] == 2

        # 演示数据与真实数据不互连（t3 加固：示例成绩不能与真实资料建关联）。
        assert client.post("/api/sample/load").status_code == 200
        sg = client.get("/api/grades", params={"scope": "sample"}).json()["items"][0]
        conn = dbmod.connect(client.app.state.db_path)
        try:
            with pytest.raises(Exception) as ei:
                from app.serializers import create_link
                create_link(conn, sg["id"], f["id"], "related")
            assert getattr(ei.value, "status_code", None) == 400
        finally:
            conn.close()


# ------------------------------------------------------------------ A04/A05/A06 + B02 复盘

def test_review_lifecycle_snapshot_suggestion_and_staleness(tmp_path):
    with _client(tmp_path) as client:
        g1, g2, p, ev = _seed(client)

        d = client.post("/api/reviews/generate", json={"kind": "daily", "period": "2026-09-30"}).json()
        assert d["created"] is True
        r = d["review"]
        assert r["id"] == "R-0001" and r["kind"] == "review"
        snap = r["snapshot"]
        assert snap["completed_count"] == 1 and snap["actual_minutes"] == 40 and snap["planned_minutes"] == 45
        assert snap["event_count"] == 1 and snap["absent_count"] == 0
        assert snap["done_event_ids"] == [ev["id"]]
        gc = {x["id"]: x for x in snap["grade_changes"]}
        assert list(gc) == [g2["id"]] and gc[g2["id"]]["delta_pp"] == 5
        assert gc[g2["id"]]["score_rate"] == 80 and gc[g2["id"]]["prev_score_rate"] == 75
        assert "不推断因果" in r["content"] and "并列统计" in r["content"]
        assert any(s["text"] == "再练第 3 题" for s in r["suggestions"])
        assert r["stale"] is False

        m = client.post("/api/reviews/generate", json={"kind": "monthly", "period": "2026-09"}).json()
        assert m["created"] is True
        ms = m["review"]["snapshot"]
        assert ms["completed_count"] == 1 and ms["actual_minutes"] == 40
        again = client.post("/api/reviews/generate", json={"kind": "daily", "period": "2026-09-30"}).json()
        assert again["created"] is False and again["review"]["id"] == r["id"]
        assert len(client.get("/api/reviews").json()["items"]) == 2

        # B03 建议确认：只建这一条，重复确认不重复建。
        before = client.get("/api/events", params={"scope": "real"}).json()["total"]
        sid = r["suggestions"][0]["id"]
        c = client.post(f"/api/reviews/suggestions/{sid}/confirm").json()
        assert c["created"] is True and c["already"] is False
        assert c["event"]["date"] == "2026-10-01"
        assert c["event"]["title"] == "再练第 3 题"
        assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1
        c2 = client.post(f"/api/reviews/suggestions/{sid}/confirm").json()
        assert c2["created"] is False and c2["already"] is True
        assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1

        # 用户手写 + 导出。
        up = client.patch(f"/api/reviews/{r['id']}", json={"user_text": "今天的思路：先看错题，再限时练。"})
        assert up.status_code == 200 and up.json()["user_text"].startswith("今天的思路")
        ex = client.get(f"/api/reviews/{r['id']}/export")
        assert ex.status_code == 200 and "今天的思路" in ex.text
        assert "attachment" in ex.headers.get("content-disposition", "") or "attachment" in ex.headers.get("content-disposition", "").lower()

        # B02 跨月改期：归 10-01，原快照保留为版本 1，标 stale。
        mv = client.post(f"/api/events/{ev['id']}/reschedule", json={"date": "2026-10-01"})
        assert mv.status_code == 200 and mv.json()["moved_to"] == "2026-10-01"
        assert mv.json()["event"]["date"] == "2026-10-01" and mv.json()["kept_status"] == "done"
        after = client.get(f"/api/reviews/{r['id']}").json()
        assert after["stale"] is True and after["stale_hint"]
        assert after["snapshot"]["completed_count"] == 1  # 旧快照没被改写
        v1 = client.get(f"/api/reviews/{r['id']}/versions/1").json()
        assert v1["snapshot"]["completed_count"] == 1
        rg = client.post(f"/api/reviews/{r['id']}/regenerate").json()
        assert rg["changed"] is True
        assert rg["review"]["snapshot"]["completed_count"] == 0
        assert rg["review"]["snapshot"]["actual_minutes"] == 0
        assert rg["review"]["user_text"].startswith("今天的思路")
        assert len(rg["review"]["versions"]) == 2
        assert client.get(f"/api/reviews/{r['id']}", params={"version": 1}).json()["snapshot"]["completed_count"] == 1

        n = client.post("/api/reviews/generate", json={"kind": "daily", "period": "2026-10-01"}).json()
        assert n["created"] is True and n["review"]["snapshot"]["completed_count"] == 1
        assert n["review"]["snapshot"]["actual_minutes"] == 40
        old_month = client.get(f"/api/reviews/{m['review']['id']}").json()
        assert old_month["stale"] is True
        assert old_month["snapshot"]["completed_count"] == 1


def test_review_marks_absent_and_missing_tasks(tmp_path):
    with _client(tmp_path) as client:
        _grade(client, exam_name="缺考测", exam_date="2026-09-30", score=None, full_score=100, status="absent")
        client.post("/api/events", json={"title": "英语听力", "date": "2026-09-30", "start_time": "08:00", "end_time": "08:30"})
        r = client.post("/api/reviews/generate", json={"kind": "daily", "period": "2026-09-30"}).json()["review"]
        assert r["snapshot"]["absent_count"] == 1
        assert len(r["snapshot"]["absences"]) == 1
        assert r["snapshot"]["completed_count"] == 0
        assert any(x["title"] == "英语听力" for x in r["snapshot"]["missing"])


# ------------------------------------------------------------------ C01-C03 AI 隐私边界

def _boom(*a, **k):
    raise AssertionError("禁止调用真实网络")


def test_ai_privacy_snapshot_preview_confirm(tmp_path, monkeypatch):
    calls = []

    def fake_post(endpoint, key, body, timeout=30):
        calls.append({"endpoint": endpoint, "key": key, "body": json.loads(body)})
        return '{"choices":[{"message":{"content":"建议先补第 3 题。"}}]}'

    monkeypatch.setattr(ai_svc, "_post_chat", fake_post)
    with _client(tmp_path) as client:
        g1, g2, p, ev = _seed(client)
        r = client.post("/api/reviews/generate", json={"kind": "daily", "period": "2026-09-30"}).json()["review"]
        rid = r["id"]
        st = client.get("/api/ai/status").json()
        assert st["configured"] is False and st["confirmed"] is False and st["key_set"] is False
        assert client.post("/api/ai/previews", json={"review_id": rid}).status_code == 400

        secret = "sk-test-SECRET-abc123"
        cfg = client.post("/api/ai/config", json={"endpoint": "http://127.0.0.1:8765/v1", "model": "fake-model", "api_key": secret})
        assert cfg.status_code == 200, cfg.text
        c = cfg.json()
        assert c["configured"] is True and c["confirmed"] is True and c["key_set"] is True
        assert secret not in cfg.text and "api_key" not in json.dumps(c, ensure_ascii=False)

        # 换端点：确认失效；未确认前既不发送旧密钥，也不给发送。
        ch = client.post("/api/ai/config", json={"endpoint": "http://127.0.0.1:8766/v1"}).json()
        assert ch["needs_confirmation"] is True and ch["confirmed"] is False and ch["key_set"] is True
        n0 = len(calls)
        t = client.post("/api/ai/test").json()
        assert t["ok"] is False and "确认" in t["message"] and len(calls) == n0
        # 生成预览允许（仅本地记录）；确认发送必须被 ai_unconfirmed 拦截。
        pv_un = client.post("/api/ai/previews", json={"review_id": rid})
        assert pv_un.status_code == 201
        r_un = client.post(f"/api/ai/previews/{pv_un.json()['id']}/confirm")
        assert r_un.status_code == 400 and r_un.json()["error"]["code"] == "ai_unconfirmed"
        assert len(calls) == n0
        cf = client.post("/api/ai/confirm").json()
        assert cf["confirmed"] is True
        t2 = client.post("/api/ai/test").json()
        assert t2["ok"] is True and len(calls) == n0 + 1 and calls[-1]["key"] == secret

        # 立即清空密钥：状态不可用，test 不发请求。
        cl = client.post("/api/ai/clear").json()
        assert cl["key_set"] is False and cl["configured"] is False
        assert client.post("/api/ai/test").json()["ok"] is False and len(calls) == n0 + 1

        # 重新配置（同 URL 复用已确认地址，提交新 key）再生成预览。
        client.post("/api/ai/config", json={"endpoint": "http://127.0.0.1:8766/v1", "api_key": secret})
        assert client.get("/api/ai/status").json()["confirmed"] is True
        pv = client.post("/api/ai/previews", json={"review_id": rid})
        assert pv.status_code == 201, pv.text
        p0 = pv.json()
        assert p0["status"] == "pending" and p0["privacy"]["leak_scan"]["status"] == "passed"
        assert p0["privacy"]["leak_scan"]["leaks"] == 0
        assert p0["privacy"]["sensitive_marker_hits"]["people.name"] >= 1
        assert p0["privacy"]["sensitive_marker_hits"]["people.contact"] >= 1
        assert p0["privacy"]["sensitive_marker_hits"]["people.private_note"] >= 1
        # request_body 是实际 HTTP JSON：敏感值不能出现；载荷在 user message 的 JSON 文本里。
        blob = json.dumps(p0["request_body"], ensure_ascii=False)
        assert p0["request_body"]["model"] == "fake-model"
        payload = json.loads(p0["request_body"]["messages"][1]["content"])
        for forbidden in ("小林", "13800000000", "NOTE_PRIVATE_42"):
            assert forbidden not in blob
        assert payload["people_count"] == 1
        assert payload["stats"]["actual_minutes"] == 40

        # 取消后不发送。
        pv2 = client.post("/api/ai/previews", json={"review_id": rid}).json()
        ca = client.post(f"/api/ai/previews/{pv2['id']}/cancel").json()
        assert ca["status"] == "cancelled"
        n1 = len(calls)
        client.post(f"/api/ai/previews/{pv2['id']}/confirm")
        assert len(calls) == n1

        # 确认第一份：只发预览里同一份文本；重复确认不重复发。
        rs = client.post(f"/api/ai/previews/{p0['id']}/confirm")
        assert rs.status_code == 200, rs.text
        rsj = rs.json()
        assert rsj["status"] == "sent" and "建议先补第 3 题。" in rsj["result_text"]
        assert len(calls) == n1 + 1 and calls[-1]["body"] == p0["request_body"]
        client.post(f"/api/ai/previews/{p0['id']}/confirm")
        assert len(calls) == n1 + 1

        # AI 不修改任何学习事实。
        assert client.get("/api/grades/overview", params={"subject": "数学"}).json()["actual_minutes"] == 40

        # 超时：状态 failed、错误可见，本地统计不变。
        pv3 = client.post("/api/ai/previews", json={"review_id": rid}).json()
        monkeypatch.setattr(ai_svc, "_post_chat", lambda *a, **k: (_ for _ in ()).throw(ai_svc.AiCallError("AI 服务超时，未收到回复；本地统计未变。")))
        f3 = client.post(f"/api/ai/previews/{pv3['id']}/confirm").json()
        assert f3["status"] == "failed" and "超时" in f3["error"]
        assert client.get("/api/grades/overview", params={"subject": "数学"}).json()["actual_minutes"] == 40

        # 备份不含密钥、授权与待确认操作。
        monkeypatch.setattr(ai_svc, "_post_chat", fake_post)
        b = client.get("/api/backup/export")
        assert b.status_code == 200 and secret not in b.text
        assert "integration_config" in b.text and "ai_previews" not in json.loads(b.text)["tables"]
        assert "mcp_clients" in json.loads(b.text)["excluded_tables"]
        # 恢复：不引入任何旧密钥用途。
        rr = client.post("/api/backup/restore", json={"payload": json.loads(b.text)})
        assert rr.status_code == 200, rr.text
        assert client.get("/api/ai/status").json()["key_set"] is True  # 保护表原样保留


# ------------------------------------------------------------------ M01-M04 MCP 授权

def _mcp_client(client, scopes=None, name="测试客户端"):
    body = {"name": name}
    if scopes is not None:
        body["scopes"] = scopes
    r = client.post("/api/mcp/clients", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_mcp_scopes_redaction_and_audit(tmp_path):
    with _client(tmp_path) as client:
        g1, g2, p, ev = _seed(client)
        c = _mcp_client(client, ["grades", "events"])
        token = c["token"]
        assert token.startswith("stmc_") and c["token_notice"]
        items = client.get("/api/mcp/clients").json()["items"]
        assert len(items) == 1 and "token" not in items[0] and "token_hash" not in items[0]

        tools = client.get("/api/mcp/tools").json()["tools"]
        assert {t["name"] for t in tools} == {
            "search_records", "get_record", "grade_trends", "get_summary", "propose_event", "propose_link",
        }
        conn = dbmod.connect(client.app.state.db_path)
        try:
            out, is_err = mcp_svc.execute_tool(conn, token, "search_records", {"query": "函数"})
            assert not is_err and out["total"] >= 1
            out2, e2 = mcp_svc.execute_tool(conn, token, "get_record", {"id": p["id"]})
            assert e2 is True and out2["error"] == "not_found"
            out3, e3 = mcp_svc.execute_tool(conn, token, "grade_trends", {"subject": "数学"})
            assert not e3 and out3["points"]
            out4, e4 = mcp_svc.execute_tool(conn, token, "propose_event", {"title": "未授权写", "date": "2026-10-01"})
            assert e4 is True and out4["error"] == "forbidden"

            # 加 people 范围后可见，但只返脱敏视图。
            r = client.patch(f"/api/mcp/clients/{c['id']}", json={"scopes": ["grades", "events", "people"]})
            assert r.status_code == 200
            out5, e5 = mcp_svc.execute_tool(conn, token, "get_record", {"id": p["id"]})
            assert not e5
            blob = json.dumps(out5, ensure_ascii=False)
            assert "13800000000" not in blob and "NOTE_PRIVATE_42" not in blob
            assert out5.get("redacted_fields")

            # 撤销 people 立即生效。
            client.patch(f"/api/mcp/clients/{c['id']}", json={"scopes": ["grades", "events"]})
            out6, e6 = mcp_svc.execute_tool(conn, token, "get_record", {"id": p["id"]})
            assert e6 is True and out6["error"] == "not_found"

            # 轮换后旧 token 失效，新 token 可用；撤销后完全不可用。
            rot = client.post(f"/api/mcp/clients/{c['id']}/rotate").json()
            old, eo = mcp_svc.execute_tool(conn, token, "get_summary", {})
            assert eo is True and old["error"] == "unauthorized"
            newtok = rot["token"]
            ok, eok = mcp_svc.execute_tool(conn, newtok, "get_summary", {})
            assert not eok
            client.post(f"/api/mcp/clients/{c['id']}/revoke")
            dead, ed = mcp_svc.execute_tool(conn, newtok, "get_summary", {})
            assert ed is True and dead["error"] == "unauthorized"

            audit = client.get("/api/mcp/audit").json()["items"]
            assert audit
            assert newtok not in json.dumps(audit, ensure_ascii=False)
            assert token not in json.dumps(audit, ensure_ascii=False)
        finally:
            conn.close()


def test_mcp_pending_write_confirmation_only(tmp_path):
    with _client(tmp_path) as client:
        g1, g2, p, ev = _seed(client)
        c = _mcp_client(client, ["grades", "events", "write"], name="写入客户端")
        cid, token = c["id"], c["token"]
        conn = dbmod.connect(client.app.state.db_path)
        try:
            before = client.get("/api/events", params={"scope": "real"}).json()["total"]
            out, is_err = mcp_svc.execute_tool(conn, token, "propose_event", {"title": "再练第 3 题", "date": "2026-10-01"})
            assert not is_err and out["status"] == "pending" and out["candidate_id"]
            pend = client.get("/api/mcp/pending").json()["items"]
            assert any(x["id"] == out["candidate_id"] for x in pend)
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before  # 未确认前无变化

            cf = client.post(f"/api/mcp/pending/{out['candidate_id']}/confirm")
            assert cf.status_code == 200, cf.text
            cfj = cf.json()
            assert cfj["ok"] is True and cfj["status"] == "confirmed"
            assert cfj["result"]["record_id"]
            assert client.get(f"/api/events/{cfj['result']['record_id']}").json()["title"] == "再练第 3 题"
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1
            again = client.post(f"/api/mcp/pending/{out['candidate_id']}/confirm").json()
            assert again["ok"] is True and again["already_confirmed"] is True
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1

            # propose_link：两个尚未关联的对象；确认后才写关联。
            outl, el = mcp_svc.execute_tool(conn, token, "propose_link", {"a_id": g1["id"], "b_id": g2["id"], "kind": "related"})
            assert not el and outl["status"] == "pending"
            cfl = client.post(f"/api/mcp/pending/{outl['candidate_id']}/confirm").json()
            assert cfl["ok"] is True

            # 拒绝：不产生变化。
            outr, _ = mcp_svc.execute_tool(conn, token, "propose_event", {"title": "被拒绝的", "date": "2026-10-02"})
            rj = client.post(f"/api/mcp/pending/{outr['candidate_id']}/reject").json()
            assert rj["status"] == "rejected"
            assert client.post(f"/api/mcp/pending/{outr['candidate_id']}/confirm").json()["ok"] is False
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1

            # 过期：ttl_seconds=0 的候选确认不了。
            oute, _ = mcp_svc.execute_tool(conn, token, "propose_event", {"title": "过期的", "date": "2026-10-03", "ttl_seconds": 0})
            ce = client.post(f"/api/mcp/pending/{oute['candidate_id']}/confirm").json()
            assert ce["ok"] is False
            assert ce["status"] == "expired"
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1

            # 已提出的候选在撤权后确认不了。
            outw, _ = mcp_svc.execute_tool(conn, token, "propose_event", {"title": "撤权后", "date": "2026-10-04"})
            client.patch(f"/api/mcp/clients/{cid}", json={"scopes": ["grades", "events"]})
            cw = client.post(f"/api/mcp/pending/{outw['candidate_id']}/confirm").json()
            assert cw["ok"] is False
            assert client.get("/api/events", params={"scope": "real"}).json()["total"] == before + 1
        finally:
            conn.close()


def test_mcp_stdio_server_initialize_tools(tmp_path):
    db_path = tmp_path / "mcp.db"
    app = create_app(db_path, tmp_path)
    with authenticated_client(app) as client:
        c = _mcp_client(client, ["grades", "events"])
        token = c["token"]
        _grade(client)

    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_records", "arguments": {"query": "函数"}}},
    ]
    inp = "\n".join(json.dumps(m, ensure_ascii=False) for m in msgs) + "\n"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server.py"), "--db", str(db_path)],
        input=inp.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={"PYTHONIOENCODING": "utf-8", "STARTRAIL_MCP_TOKEN": token, "SYSTEMROOT": r"C:\Windows"},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    lines = [json.loads(l) for l in proc.stdout.decode("utf-8").splitlines() if l.strip()]
    by_id = {x.get("id"): x for x in lines if "id" in x}
    assert by_id[1]["result"]["serverInfo"]["name"] == "startrail-mcp"
    assert len(by_id[2]["result"]["tools"]) == 6
    assert "result" in by_id[3] and "函数" in json.dumps(by_id[3]["result"], ensure_ascii=False)


def test_local_origin_guard_and_validation_redaction(tmp_path):
    """本地信任边界：非本机 Host / 外站 Origin / 跨站写均拒绝，422 不回显输入密钥。"""
    app = create_app(tmp_path / "guard.db", tmp_path)
    good = authenticated_client(app)

    evil_host = TestClient(app, base_url="http://evil.example")
    r = evil_host.get("/api/health")
    assert r.status_code == 403 and r.json()["error"]["code"] == "host_not_allowed"

    r = good.get("/api/health", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin_not_allowed"

    r = good.get("/api/health", headers={"Origin": "http://127.0.0.1:8000"})
    assert r.status_code == 200 and r.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"

    r = good.post("/api/settings", json={"timezone": "UTC"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "cross_site_blocked"

    r = good.post("/api/settings", json={"timezone": "UTC"}, headers={"Referer": "http://evil.example/x"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "referer_not_allowed"

    secret = "sk-SECRET-INPUT-9f3a"
    r = good.post("/api/grades", json={"subject": "数学", "exam_date": "2026-09-23",
                                        "score": secret, "full_score": 100})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "validation_error"
    assert secret not in r.text and "input" not in json.dumps(body["error"].get("details", []), ensure_ascii=False)
    assert "nosniff" in good.get("/api/health").headers.get("x-content-type-options", "")
