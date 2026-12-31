#!/usr/bin/env python3
"""星轨 · MCP stdio 服务器（JSON-RPC 2.0，换行分隔）。

启动示例（Windows PowerShell）：
    $env:STARTRAIL_MCP_TOKEN = "<在星轨网页 → MCP 授权里生成的令牌>"
    python backend/mcp_server.py --db data/startrail.db

客户端配置（Claude Desktop / 任意 MCP 客户端）的 command 指向上面的 python，
args 为 ["backend/mcp_server.py", "--db", "data/startrail.db"]，env 里放 STARTRAIL_MCP_TOKEN。
令牌只从环境变量读，不写入日志。所有调用都实时回查数据库里的授权与撤销状态。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402
from app.services import mcp as mcp_svc  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "startrail-mcp"
SERVER_VERSION = "1.0.0"

try:  # Windows 控制台默认 cp936，必须显式 UTF-8
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(msg_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _open(db_path: str) -> sqlite3.Connection:
    conn = db.connect(db_path)
    db.init_db(conn)
    return conn


def handle_message(msg: dict, db_path: str, token: str) -> dict | None:
    """处理一条 JSON-RPC 消息；通知类（无 id）返回 None。"""
    if not isinstance(msg, dict):
        return None
    method = msg.get("method")
    msg_id = msg.get("id")
    is_notification = "id" not in msg or msg_id is None

    if method == "initialize":
        params = msg.get("params") or {}
        pv = params.get("protocolVersion") or PROTOCOL_VERSION
        return _result(msg_id, {
            "protocolVersion": pv,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": "星轨个人数据助手的只读查询与待确认写入候选。写入必须回到星轨网页内确认。",
        })
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "notifications/cancelled":
        return None
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": mcp_svc.TOOLS})

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name") or ""
        arguments = params.get("arguments") or {}
        conn = _open(db_path)
        try:
            payload, is_error = mcp_svc.execute_tool(conn, token, name, arguments)
        finally:
            conn.close()
        text = json.dumps(payload, ensure_ascii=False)
        return _result(msg_id, {"content": [{"type": "text", "text": text}], "isError": bool(is_error)})

    if is_notification:
        return None
    return _error(msg_id, -32601, "Method not found: %s" % method)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="星轨 MCP stdio server")
    default_db = str(db.get_data_dir() / "startrail.db")
    p.add_argument("--db", default=os.environ.get("STARTRAIL_DB_PATH", default_db), help="SQLite database path")
    p.add_argument("--token", default=os.environ.get("STARTRAIL_MCP_TOKEN", ""), help="MCP client token (default: env)")
    args = p.parse_args(argv)

    print("startrail-mcp ready on stdio (db=%s)" % args.db, file=sys.stderr, flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except Exception:
            _send(_error(None, -32700, "Parse error"))
            continue
        try:
            resp = handle_message(msg, args.db, args.token or "")
        except Exception as e:  # noqa: BLE001 — 协议层永远要有响应，不泄露 traceback
            if "id" in msg if isinstance(msg, dict) else False:
                resp = _error(msg.get("id"), -32603, "Internal error: %s" % str(e)[:200])
            else:
                resp = None
        if resp is not None:
            _send(resp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
