"""云端 AI 网关：配置只回显状态、字段清单式预览、逐字段确认后外发、失败不污染本地统计。"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ..core import AppError, jdump, jloads, now_iso
from .reviews import get_review
from .. import credentials

AI_SYSTEM_PROMPT = (
    "你是星轨的学习复盘助手。只能依据给定统计做并列解读，不得推断因果，"
    "不得编造未给出的成绩、时长、人名或事件。"
)

INCLUDED_FIELDS = ['stats', 'grade_changes', 'people_count', 'material_count']
EXCLUDED_FIELDS = [
    {"field": "people.name", "reason": "联系人真实姓名默认不发送"},
    {"field": "people.contact", "reason": "联系方式默认不发送"},
    {"field": "people.private_note", "reason": "私密备注默认不发送"},
    {"field": "events.attendees", "reason": "只保留人数，不发送与会者名单"},
    {"field": "files.content", "reason": "原始文件及其编码内容默认不发送"},
    {"field": "files.sha256", "reason": "文件哈希默认不发送"},
]


# ---------------------------------------------------------------- config

def _config_row(conn) -> dict:
    row = conn.execute("SELECT * FROM integration_config WHERE id = 1").fetchone()
    config = dict(row) if row else {}
    config['key_ref'] = config.get('ai_key') or ''
    config['ai_key'] = credentials.secret(config['key_ref'])
    return config


def ai_public(conn) -> dict:
    """公开视图：永不含 ai_key。"""
    c = _config_row(conn)
    url = (c.get("ai_url") or "").strip()
    key = (c.get("ai_key") or "").strip()
    confirmed = bool(key and url and (c.get("ai_confirmed_url") or "") == url)
    return {
        "configured": bool(url and key),
        "endpoint": url,
        "model": (c.get("ai_model") or "deepseek-chat"),
        "key_set": bool(key),
        "confirmed": confirmed,
        "needs_confirmation": bool(key and url and not confirmed),
        "confirmed_at": (c.get("ai_confirmed_at") or "") if confirmed else "",
        "storage_note": "密钥由 Windows 凭据管理器托管。更换地址后需重新确认。",
    }


def _valid_ai_url(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url.strip())
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def save_ai_config(conn, endpoint: str | None = None, model: str | None = None,
                   api_key: str | None = None) -> dict:
    """保存设置。换端点不会把旧凭据带过去：确认标记仍指向旧 URL 时 needs_confirmation 为真。
    用户主动提交新 api_key 视为对该端点的凭据确认。"""
    cur = _config_row(conn)
    now = now_iso()
    conn.execute("INSERT OR IGNORE INTO integration_config(id, updated_at) VALUES (1, ?)", (now,))
    cur = _config_row(conn)
    new_url = cur.get("ai_url") or ""
    new_model = cur.get("ai_model") or "deepseek-chat"
    new_key = cur['key_ref']
    confirmed_url = cur.get("ai_confirmed_url") or ""
    confirmed_at = cur.get("ai_confirmed_at") or ""

    if endpoint is not None:
        new_url = (endpoint or "").strip()
        if new_url:
            credentials.validate_url(new_url)
        if new_url != (cur.get("ai_url") or ""):
            # 端点换了：原凭据确认作废（保留旧 key 但不会在重新确认前外发）
            confirmed_url = confirmed_at = ""
    if model is not None:
        new_model = (model or "").strip() or "deepseek-chat"
    if api_key is not None and str(api_key).strip() != "":
        new_key = credentials.replace(new_key, str(api_key).strip())
        if new_url:
            confirmed_url = new_url
            confirmed_at = now

    conn.execute(
        "UPDATE integration_config SET ai_url=?, ai_model=?, ai_key=?, ai_confirmed_url=?, "
        "ai_confirmed_at=?, updated_at=? WHERE id=1",
        (new_url, new_model, new_key, confirmed_url, confirmed_at, now),
    )
    conn.commit()
    return ai_public(conn)


def confirm_ai_credentials(conn) -> dict:
    """重新确认：把当前凭据绑定到当前端点；此前该端点不会收到旧凭据。"""
    c = _config_row(conn)
    url = (c.get("ai_url") or "").strip()
    key = (c.get("ai_key") or "").strip()
    if not url or not key:
        raise AppError("尚未配置 AI 端点或密钥，无法确认凭据", 400, "ai_not_configured")
    now = now_iso()
    conn.execute("UPDATE integration_config SET ai_confirmed_url=?, ai_confirmed_at=?, updated_at=? WHERE id=1",
                 (url, now, now))
    conn.commit()
    return ai_public(conn)


def clear_ai_credentials(conn) -> dict:
    """清除密钥与确认状态，保留端点/模型显示，之后不可继续使用。"""
    credentials.replace(_config_row(conn)['key_ref'], '')
    now = now_iso()
    conn.execute("UPDATE integration_config SET ai_key='', ai_confirmed_url='', ai_confirmed_at='', updated_at=? WHERE id=1",
                 (now,))
    conn.commit()
    return ai_public(conn)


def clear_ai_all(conn) -> dict:
    credentials.replace(_config_row(conn)['key_ref'], '')
    now = now_iso()
    conn.execute("UPDATE integration_config SET ai_url='', ai_key='', ai_model='deepseek-chat', "
                 "ai_confirmed_url='', ai_confirmed_at='', updated_at=? WHERE id=1", (now,))
    conn.commit()
    return ai_public(conn)


# ---------------------------------------------------------------- transport

class AiCallError(Exception):
    pass


def _chat_url(endpoint: str) -> str:
    e = (endpoint or "").strip().rstrip("/")
    if e.endswith("/chat/completions"):
        return e
    if e.endswith("/v1"):
        return e + "/chat/completions"
    return e + "/v1/chat/completions"


def _scrub(text: str, key: str = "") -> str:
    t = str(text or "")
    if key:
        t = t.replace(key, "***")
    return t[:800]


def _post_chat(endpoint: str, key: str, body_text: str, timeout: int = 30) -> str:
    url = _chat_url(endpoint)
    req = urllib.request.Request(
        url,
        data=body_text.encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                 "Accept": "application/json"},
    )
    try:
        with credentials.open_request(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace").replace(key, '***')
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        raise AiCallError("AI 服务返回 HTTP %s：%s" % (e.code, _scrub(body, key)))
    except urllib.error.URLError as e:
        raise AiCallError("无法连接 AI 服务：%s" % _scrub(str(getattr(e, "reason", e)), key))
    except TimeoutError:
        raise AiCallError("AI 服务超时，未得到回复；本地统计未变。")
    except Exception as e:  # noqa: BLE001
        raise AiCallError("AI 调用失败：%s" % _scrub(str(e), key))


def _extract_text(raw: str) -> str:
    try:
        data = json.loads(raw)
    except Exception:
        return ''
    if isinstance(data, dict):
        ch = data.get("choices")
        if isinstance(ch, list) and ch:
            first = ch[0] if isinstance(ch[0], dict) else {}
            msg = first.get("message") if isinstance(first.get("message"), dict) else {}
            if isinstance(msg.get("content"), str):
                return msg["content"]
            if isinstance(first.get("text"), str):
                return first["text"]
        msg = data.get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            return msg["content"]
        for k in ("content", "text", "output_text", "result", "answer"):
            v = data.get(k)
            if isinstance(v, str):
                return v
    return ''


def test_ai(conn) -> dict:
    """发一条最小请求验证连通性；未确认凭据时绝不外发。"""
    c = _config_row(conn)
    url = (c.get("ai_url") or "").strip()
    key = (c.get("ai_key") or "").strip()
    if not url or not key:
        return {"ok": False, "message": "尚未配置 AI 端点或密钥"}
    if (c.get("ai_confirmed_url") or "") != url:
        return {"ok": False, "message": "新端点尚未确认凭据，请先确认凭据后再测试"}
    body = {"model": c.get("ai_model") or "deepseek-chat",
            "messages": [{"role": "user", "content": "ping"}], "max_tokens": 8}
    try:
        raw = _post_chat(url, key, json.dumps(body, ensure_ascii=False), timeout=20)
        txt = _extract_text(raw)
        if not txt.strip():
            raise AiCallError('服务未返回有效回复')
        return {"ok": True, "message": "连接成功", "text": txt[:200]}
    except AiCallError as e:
        return {"ok": False, "message": str(e)}


# ---------------------------------------------------------------- preview

def _s(v) -> str:
    return str(v) if v is not None else ""


def build_payload(review: dict, fields=None) -> dict:
    snap = review.get("snapshot") or {}
    if isinstance(snap, str):
        snap = jloads(snap) or {}
    fields = INCLUDED_FIELDS if fields is None else fields
    if not isinstance(fields, list) or not fields or any(k not in INCLUDED_FIELDS for k in fields):
        raise AppError('请至少选择一项可外发的统计')
    stats = {k:int(snap.get(k) or 0) for k in ('completed_count','actual_minutes','planned_minutes','event_count','absent_count')}
    stats['missing_count'] = len(snap.get('missing', []))
    changes = [{k:g[k] for k in ('score_rate','prev_score_rate','delta_pp') if type(g.get(k)) in (float,int)}
               for g in snap.get('grade_changes', [])]
    data = dict(stats=stats, grade_changes=changes, people_count=len(snap.get('people', [])),
                material_count=len(snap.get('materials', [])))
    return {k:data[k] for k in fields}


def _privacy_stats(conn, review: dict, payload: dict) -> dict:
    snap = review.get("snapshot") or {}
    if isinstance(snap, str):
        snap = jloads(snap) or {}
    people = snap.get("people") or []
    count_name = count_contact = count_note = 0
    vals: list[str] = []
    for p in people:
        if not isinstance(p, dict):
            continue
        pid = p.get("id")
        row = conn.execute("SELECT name, contact, private_note FROM people WHERE id=?", (pid,)).fetchone()
        if row:
            v = row["name"] or ""
            if v.strip():
                count_name += 1
                vals.append(v)
            v2 = row["contact"] or ""
            if v2.strip():
                count_contact += 1
                vals.append(v2)
            v3 = row["private_note"] or ""
            if v3.strip():
                count_note += 1
                vals.append(v3)
    files = snap.get("materials") or []
    count_file = len(files)
    text = json.dumps(payload, ensure_ascii=False)
    leaks = sum(1 for v in vals if v and v in text)
    return {
        "excluded_fields": EXCLUDED_FIELDS,
        "included_fields": list(payload), 'policy': 2,
        "sensitive_marker_hits": {
            "people.name": count_name,
            "people.contact": count_contact,
            "people.private_note": count_note,
            "files.content": count_file,
        },
        "sensitive_marker_total": count_name + count_contact + count_note + count_file,
        "leak_scan": {"checked_values": len(vals), "leaks": leaks, "status": "passed" if leaks == 0 else "failed"},
        "note": "仅显示字段清单与敏感标记命中数，不显示任何原值。",
    }


def _row_out(conn, row) -> dict:
    if row is None:
        raise AppError("AI 预览不存在", 404, "not_found")
    d = dict(row)
    try:
        body = json.loads(d.get("payload_json") or "{}")
    except Exception:
        body = {}
    try:
        privacy = json.loads(d.get("privacy_json") or "{}")
    except Exception:
        privacy = {}
    result_text = ""
    if d.get("response_json"):
        try:
            result_text = _extract_text(d["response_json"])
        except Exception:
            result_text = ""
    return {
        "id": d["id"], "review_id": d.get("review_id", ""), "purpose": d.get("purpose", "review_summary"),
        "status": d.get("status", "pending"), "endpoint": d.get("endpoint", ""),
        "model": d.get("model", ""), "request_body": body, "preview_fields": privacy.get('included_fields', []),
        "privacy": privacy, "result_text": result_text, "error": d.get("error", ""),
        "created_at": d.get("created_at", ""), "updated_at": d.get("updated_at", ""),
    }


def create_preview(conn, review_id: str, fields=None) -> dict:
    review = get_review(conn, review_id)
    c = _config_row(conn)
    url = (c.get("ai_url") or "").strip()
    key = (c.get("ai_key") or "").strip()
    if not url:
        raise AppError("请先在设置中配置 AI 端点", 400, "ai_not_configured")
    if not key:
        raise AppError("尚未配置 AI 密钥，仅可使用本地统计和手写复盘", 400, "ai_not_configured")
    payload = build_payload(review, fields)
    model = c.get("ai_model") or "deepseek-chat"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    privacy = _privacy_stats(conn, review, payload)
    now = now_iso()
    pid = "AIP-" + uuid.uuid4().hex[:10].upper()
    conn.execute(
        "INSERT INTO ai_previews(id, review_id, purpose, payload_json, endpoint, model, status, "
        "response_json, error, privacy_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, review_id, "review_summary", json.dumps(body, ensure_ascii=False), url, model,
         "pending", "", "", json.dumps(privacy, ensure_ascii=False), now, now),
    )
    conn.commit()
    return _row_out(conn, conn.execute("SELECT * FROM ai_previews WHERE id=?", (pid,)).fetchone())


def get_preview(conn, preview_id: str) -> dict:
    return _row_out(conn, conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone())


def list_previews(conn, review_id: str | None = None) -> list[dict]:
    if review_id:
        rows = conn.execute("SELECT * FROM ai_previews WHERE review_id=? ORDER BY created_at DESC, id DESC",
                            (review_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM ai_previews ORDER BY created_at DESC, id DESC LIMIT 100").fetchall()
    return [_row_out(conn, r) for r in rows]


def cancel_preview(conn, preview_id: str) -> dict:
    row = conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone()
    if row is None:
        raise AppError("AI 预览不存在", 404, "not_found")
    if row["status"] == "pending":
        now = now_iso()
        conn.execute("UPDATE ai_previews SET status='cancelled', updated_at=? WHERE id=? AND status='pending'", (now, preview_id))
        conn.commit()
        row = conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone()
    return _row_out(conn, row)


def confirm_preview(conn, preview_id: str) -> dict:
    """确认发送。同一预览只发一次；凭据未确认 / 端点已变 / 已取消都不外发。"""
    conn.execute('BEGIN IMMEDIATE')
    row = conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone()
    if row is None:
        raise AppError("AI 预览不存在", 404, "not_found")
    d = dict(row)
    if d["status"] != "pending":
        # 已发送、已取消、已失败：重复确认不再外发（幂等返回现状）
        return _row_out(conn, row)
    c = _config_row(conn)
    if not (c.get("ai_key") or "").strip():
        raise AppError("尚未配置 AI 密钥，仅可使用本地统计和手写复盘", 400, "ai_not_configured")
    if (c.get("ai_url") or "").strip() != (d.get("endpoint") or "").strip():
        raise AppError("AI 端点已变更，此预览已失效，请重新生成预览", 409, "preview_stale")
    if (c.get("ai_confirmed_url") or "").strip() != (c.get("ai_url") or "").strip():
        raise AppError("新端点尚未确认凭据，请先确认凭据后再发送", 400, "ai_unconfirmed")
    privacy = jloads(d['privacy_json'], {})
    if privacy.get('policy') != 2 or privacy.get('leak_scan', {}).get('status') != 'passed':
        raise AppError('预览未通过隐私检查，请重新生成', 409, 'privacy_check')
    review = get_review(conn, d['review_id'])
    payload = build_payload(review, privacy['included_fields'])
    if (json.loads(d['payload_json'])['messages'][1]['content'] != json.dumps(payload, ensure_ascii=False)
            or _privacy_stats(conn, review, payload)['leak_scan']['status'] != 'passed'):
        raise AppError('数据或隐私检查结果发生变化，请重新预览', 409, 'preview_stale')
    now = now_iso()
    conn.execute("UPDATE ai_previews SET status='sending', updated_at=? WHERE id=?", (now,preview_id))
    conn.commit()
    try:
        raw = _post_chat(d["endpoint"], c["ai_key"], d["payload_json"], timeout=45)
        if not _extract_text(raw).strip():
            raise AiCallError('服务没有返回有效解读，本地复盘已保留。')
    except AiCallError as e:
        conn.execute("UPDATE ai_previews SET status='failed', error=?, updated_at=? WHERE id=?",
                     (str(e)[:800], now, preview_id))
        conn.commit()
        return _row_out(conn, conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone())
    text = _extract_text(raw)
    conn.execute("UPDATE ai_previews SET status='sent', response_json=?, error='', updated_at=? WHERE id=?",
                 (json.dumps({'text':text[:50000]},ensure_ascii=False), now_iso(), preview_id))
    conn.commit()
    out = _row_out(conn, conn.execute("SELECT * FROM ai_previews WHERE id=?", (preview_id,)).fetchone())
    if not out.get("result_text"):
        out["result_text"] = text
    return out
