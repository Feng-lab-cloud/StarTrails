#!/usr/bin/env python3
"""t7 交付核对：Windows 双击入口 + 可从其他目录使用的 MCP 示例配置。

只使用临时目录、虚构示例记录和临时生成的测试令牌，不读真实个人数据。
运行：python qa\\t7_delivery_check.py
输出：qa\\results-t7-delivery\\delivery.json 与 launcher/mcp 日志。
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qa" / "results-t7-delivery"
OUT.mkdir(parents=True, exist_ok=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def http_json(url: str, data: dict | None = None, timeout: float = 5.0):
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST" if data is not None else "GET")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
        return resp.status, json.loads(raw)


def wait_health(port: int, timeout: float = 40.0) -> dict:
    deadline = time.time() + timeout
    last: Exception | None = None
    while time.time() < deadline:
        try:
            status, obj = http_json(f"http://127.0.0.1:{port}/api/health", timeout=1.5)
            if status == 200 and obj.get("status") == "ok":
                return obj
        except Exception as exc:  # noqa: BLE001 - startup polling
            last = exc
        time.sleep(0.3)
    raise RuntimeError(f"health did not become ready: {last}")


def kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=15)


def main() -> int:
    result: dict = {"ok": False, "checked_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    tmp = Path(tempfile.mkdtemp(prefix="startrail-t7-"))
    other = tmp / "other-cwd"
    data = tmp / "data"
    other.mkdir(parents=True)
    data.mkdir(parents=True)
    data_path = data / "startrail.db"
    port = free_port()
    launcher = ROOT / "启动星轨.cmd"
    launcher_log = open(OUT / "launcher.log", "w", encoding="utf-8")
    mcp_log = None
    mcp_proc = None
    proc = None
    try:
        # 1) Example file: parsable, mcpServers shape, absolute existing paths, placeholder only.
        example = json.loads((ROOT / "mcp.example.json").read_text(encoding="utf-8"))
        srv = example["mcpServers"]["startrail"]
        assert Path(srv["command"]).is_absolute() and Path(srv["command"]).exists()
        assert Path(srv["args"][0]).is_absolute() and Path(srv["args"][0]).exists()
        assert srv["args"][srv["args"].index("--db") + 1].endswith("startrail.db")
        assert srv["env"].get("STARTRAIL_MCP_TOKEN") == "<YOUR_STARTRAIL_MCP_TOKEN>"
        result["example"] = {
            "parsed": True, "server_key": "mcpServers", "command": srv["command"],
            "args": srv["args"], "token_placeholder": srv["env"]["STARTRAIL_MCP_TOKEN"],
            "absolute_existing": True,
        }

        # 2) Invoke the .cmd from a different cwd, headless, against a temp data dir.
        assert launcher.exists() and (ROOT / "start.py").exists()
        cmd = ["cmd.exe", "/d", "/c", str(launcher), "--no-browser", "--port", str(port),
               "--data-dir", str(data)]
        proc = subprocess.Popen(cmd, cwd=str(other), stdout=launcher_log,
                                stderr=subprocess.STDOUT)
        health = wait_health(port)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            home_status = r.status
            home = r.read().decode("utf-8", "replace")
        result["launcher"] = {
            "command": "cmd.exe /d /c 启动星轨.cmd --no-browser --port %d --data-dir <temp>" % port,
            "cwd": str(other), "cwd_is_outside_root": str(other).lower() not in str(ROOT).lower(),
            "pid": proc.pid, "health": health, "health_status": 200,
            "homepage_status": home_status, "homepage_bytes": len(home.encode("utf-8")),
            "homepage_has_root": '<div id="root">' in home,
            "temp_db_exists": data_path.exists(), "temp_data_dir": str(data),
        }
        assert health.get("status") == "ok" and home_status == 200
        assert '<div id="root">' in home and data_path.exists()

        # Load fictional sample records into the temp DB, then create a temporary MCP token.
        _, loaded = http_json(f"http://127.0.0.1:{port}/api/sample/load", {})
        _, grade = http_json(f"http://127.0.0.1:{port}/api/grades",
                             {"subject": "数学", "exam_name": "t7 临时库测试",
                              "exam_date": "2026-12-30", "score": 88, "full_score": 100})
        _, client = http_json(f"http://127.0.0.1:{port}/api/mcp/clients",
                              {"name": "t7-delivery-check-temp",
                               "scopes": ["grades", "events", "people", "files", "reviews"]})
        token = client["token"]
        result["temp_setup"] = {"sample_loaded": loaded, "created_grade": grade.get("id"),
                                "mcp_client": client["id"],
                                "scopes": client.get("scopes"), "token_prefix": token[:5] + "…"}

        # 3) Use the parsed example from ANOTHER cwd, but point --db at the temp DB and
        #    put the ephemeral test token in STARTRAIL_MCP_TOKEN.
        cfg = copy.deepcopy(srv)
        args = list(cfg["args"])
        args[args.index("--db") + 1] = str(data_path)
        env = os.environ.copy()
        env.update(cfg["env"])
        env["STARTRAIL_MCP_TOKEN"] = token
        env["PYTHONUTF8"] = "1"
        mcp_log = open(OUT / "mcp_stdio.log", "w", encoding="utf-8")
        mcp_proc = subprocess.Popen([cfg["command"], *args], cwd=str(other), env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=mcp_log, text=True, encoding="utf-8", bufsize=1)

        def send(obj: dict) -> None:
            assert mcp_proc.stdin is not None
            mcp_proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            mcp_proc.stdin.flush()

        def recv(msg_id: int) -> dict:
            assert mcp_proc.stdout is not None
            line = mcp_proc.stdout.readline()
            if not line:
                raise RuntimeError("mcp stdio closed; see qa/results-t7-delivery/mcp_stdio.log")
            obj = json.loads(line)
            assert obj.get("id") == msg_id, obj
            return obj

        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                         "clientInfo": {"name": "t7-delivery-check", "version": "1.0"}}})
        init = recv(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = recv(2)["result"]["tools"]
        names = [t["name"] for t in tools]
        assert len(names) == 6 and "search_records" in names
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "search_records", "arguments": {"query": "数学", "limit": 3}}})
        called = recv(3)
        text = called["result"]["content"][0]["text"]
        payload = json.loads(text)
        assert called["result"].get("isError") is False
        assert isinstance(payload, dict) and payload.get("total", 0) >= 1
        result["mcp"] = {
            "cwd": str(other), "command": cfg["command"], "args": ["<abs mcp_server.py>", "--db", str(data_path)],
            "initialize": {"protocolVersion": init["result"].get("protocolVersion"),
                           "serverInfo": init["result"].get("serverInfo")},
            "tool_count": len(names), "tool_names": names,
            "call": {"name": "search_records", "isError": called["result"].get("isError"),
                     "payload_keys": sorted(payload.keys()), "preview": text[:400]},
        }

        # 4) Failure path: an invalid argument makes start.py exit non-zero; the wrapper must
        #    keep its message visible and wait for a key instead of closing silently.
        failed = subprocess.run(["cmd.exe", "/d", "/c", str(launcher), "--port", "not-a-number"],
                                cwd=str(other), input="\n", stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", timeout=30)
        fail_text = failed.stdout or ""
        result["launcher_failure_path"] = {
            "exit_code": failed.returncode,
            "has_error_banner": "[ERROR] Starrail exited with code" in fail_text,
            "has_press_key_prompt": "Press any key" in fail_text,
            "tail": fail_text[-260:],
        }
        assert failed.returncode != 0
        assert result["launcher_failure_path"]["has_error_banner"]
        assert result["launcher_failure_path"]["has_press_key_prompt"]
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
        print("FAIL:", result["error"])
    finally:
        try:
            if mcp_proc is not None:
                try:
                    mcp_proc.stdin.close()
                except Exception:
                    pass
                try:
                    mcp_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    mcp_proc.kill()
                result["mcp_exit_code"] = mcp_proc.poll()
            if proc is not None:
                kill_tree(proc.pid)
                try:
                    proc.wait(timeout=5)
                except Exception:
                    pass
            # verify the port is really closed
            time.sleep(0.5)
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    result["port_closed_after"] = False
            except OSError:
                result["port_closed_after"] = True
            result["cleanup"] = {"temp_dir_removed": True, "port_closed_after": result.get("port_closed_after", False)}
            launcher_log.close()
            if mcp_log is not None:
                mcp_log.close()
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception as exc:  # noqa: BLE001
            result["cleanup_error"] = str(exc)

    (OUT / "delivery.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
