"""t6 复核：用真实 `python start.py` 入口验证首次空数据目录与既有数据目录重启。"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qa" / "results-check-startup"
OUT.mkdir(parents=True, exist_ok=True)
result: dict = {}
log = (OUT / "startup.log").open("w", encoding="utf-8")


def save() -> None:
    (OUT / "startup.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def get(url: str, timeout: float = 2.0):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def post(url: str):
    req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.read().decode("utf-8", "replace")


def wait(url: str, attempts: int = 80) -> bool:
    for _ in range(attempts):
        try:
            status, body = get(url)
            if status == 200:
                return True
        except Exception:
            time.sleep(0.25)
    return False


def run_once(data_dir: Path, label: str) -> dict:
    port = free_port()
    p = subprocess.Popen(
        [sys.executable, "-X", "utf8", str(ROOT / "start.py"), "--port", str(port), "--no-browser", "--data-dir", str(data_dir)],
        cwd=str(ROOT), stdout=log, stderr=log,
    )
    try:
        ok = wait(f"http://127.0.0.1:{port}/api/health")
        rec = {"pid": p.pid, "port": port, "health": ok}
        if ok:
            hs, hb = get(f"http://127.0.0.1:{port}/api/health")
            rec["health_json"] = json.loads(hb)
            rs, rb = get(f"http://127.0.0.1:{port}/")
            rec["index_status"] = rs
            rec["index_has_root"] = 'id="root"' in rb
            rec["index_bytes"] = len(rb)
            ss, sb = get(f"http://127.0.0.1:{port}/api/stats?scope=real")
            rec["stats_real"] = json.loads(sb)
            ss2, sb2 = get(f"http://127.0.0.1:{port}/api/stats?scope=sample")
            rec["stats_sample"] = json.loads(sb2)
            rec["db_exists"] = (data_dir / "startrail.db").exists()
        return rec
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
        log.write(f"\n[{label}] exit={p.returncode}\n")
        log.flush()


with tempfile.TemporaryDirectory(prefix="startrail-t6-startup-") as td:
    d = Path(td) / "fresh-data"
    first = run_once(d, "first-use")
    result["first_use"] = first
    # Load sample in first-run data dir and confirm response via a second run below.
    # Use one more short subprocess through the same start.py entry to persist the sample.
    port = free_port()
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(ROOT / "start.py"), "--port", str(port), "--no-browser", "--data-dir", str(d)], cwd=str(ROOT), stdout=log, stderr=log)
    try:
        if wait(f"http://127.0.0.1:{port}/api/health"):
            st, body = post(f"http://127.0.0.1:{port}/api/sample/load")
            result["first_use_sample_load_status"] = st
            try:
                result["first_use_sample_load"] = json.loads(body)
            except Exception:
                result["first_use_sample_load"] = {}
    finally:
        p.terminate(); p.wait(timeout=10); log.write(f"\n[seed] exit={p.returncode}\n"); log.flush()

    second = run_once(d, "existing-data")
    result["existing_data_restart"] = second
    result["existing_data_counts_after_restart"] = second.get("stats_sample", {}).get("counts")
    result["db_exists_after_restart"] = second.get("db_exists", False)

save()
print(json.dumps(result, ensure_ascii=False)[:2000])
