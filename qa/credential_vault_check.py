"""t6 独立复核：用真实 Windows 凭据管理器适配层做一次隔离验证。

只创建本脚本自己随机命名的 Startrail/<32hex> 测试目标；不枚举、不读取其它凭据。
只向隔离临时数据库写虚构配置；finally 中删除自己创建的目标并确认无残留。
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qa" / "results-check-creds"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "backend"))

import win32cred  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import credentials  # noqa: E402
from app.main import create_app  # noqa: E402

result: dict = {}


def save() -> None:
    (OUT / "vault.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)


def raw_read(ref: str) -> str:
    """Read only the single target this run created."""
    try:
        blob = win32cred.CredRead(ref, win32cred.CRED_TYPE_GENERIC, 0)["CredentialBlob"]
        return blob.decode("utf-16-le")
    except Exception:
        return ""


def child_read(ref: str, expected: str) -> bool:
    code = (
        "import sys,json;sys.path.insert(0,sys.argv[1]);"
        "from app import credentials;v=credentials.secret(sys.argv[2]);"
        "print(json.dumps(v==sys.argv[3]))"
    )
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code, str(ROOT / "backend"), ref, expected],
        capture_output=True, text=True, encoding="utf-8", timeout=30, cwd=str(ROOT),
    )
    return proc.returncode == 0 and proc.stdout.strip() == "true"


ref = "Startrail/" + secrets.token_hex(16)
v1 = "st6-vault-" + secrets.token_hex(12)
v2 = "st6-vault-" + secrets.token_hex(12)
v3 = "st6-ai-" + secrets.token_hex(12)
own_refs = [ref]

try:
    result["target_is_fresh_random"] = ref.startswith("Startrail/") and len(ref) == 42
    result["pre_existing_on_own_target"] = bool(raw_read(ref))

    # 1) 适配层 replace / secret 直测
    try:
        returned = credentials.replace(ref, v1)
    except Exception as exc:  # 环境受限时如实记录
        result["adapter_error"] = f"{type(exc).__name__}: {exc}"
        result["authoritative"] = False
        save()
        raise SystemExit(2)

    result["adapter_ok"] = returned == ref and credentials.secret(ref) == v1
    result["after_write_same_process_match"] = credentials.secret(ref) == v1
    try:
        result["after_write_cross_process_match"] = child_read(ref, v1)
    except Exception as exc:
        result["after_write_cross_process_match"] = f"err:{type(exc).__name__}"
    result["credential_blob_nonempty"] = bool(raw_read(ref))

    # 2) 更换同一目标的值
    returned2 = credentials.replace(ref, v2)
    result["replace_ok"] = returned2 == ref and credentials.secret(ref) == v2 and credentials.secret(ref) != v1
    result["replace_cross_process_match"] = child_read(ref, v2)

    # 3) 清除并确认本测试目标无残留
    cleared = credentials.replace(ref, "")
    result["clear_ok"] = cleared == "" and credentials.secret(ref) == "" and raw_read(ref) == ""
finally:
    # 无论通过或异常：只删自己新建的目标；不枚举其它凭据
    try:
        win32cred.CredDelete(ref, win32cred.CRED_TYPE_GENERIC, 0)
    except Exception as exc:
        result["cleanup_delete_name"] = type(exc).__name__
    result["cleanup_no_residue"] = raw_read(ref) == ""

try:
    # 4) 隔离临时库走应用服务的凭据引用路径（云库密码 → AI key）
    with tempfile.TemporaryDirectory(prefix="startrail-vault-review-", ignore_cleanup_errors=True) as td:
        db_path = Path(td) / "startrail.db"
        with TestClient(create_app(db_path, Path(td)), base_url="http://127.0.0.1:8000") as client:
            r = client.post("/api/cloud/config", json={"url": "http://127.0.0.1:65533/dav", "username": "vault-review", "password": v1})
            result["cloud_save_status"] = r.status_code
            result["cloud_password_set"] = r.json().get("password_set") if r.status_code == 200 else None
            with sqlite3.connect(db_path) as conn:
                cloud_ref = conn.execute("SELECT vault_password FROM integration_config WHERE id=1").fetchone()[0]
            own_refs.append(cloud_ref)
            result["cloud_db_is_ref_not_plaintext"] = cloud_ref.startswith("Startrail/") and v1 not in str(cloud_ref)
            result["cloud_secret_roundtrip"] = credentials.secret(cloud_ref) == v1
            result["cloud_secret_cross_process"] = child_read(cloud_ref, v1)
            r2 = client.post("/api/cloud/config", json={"password": v2})
            result["cloud_replace_status"] = r2.status_code
            result["cloud_replace_same_ref"] = cloud_ref == (sqlite3.connect(db_path).execute("SELECT vault_password FROM integration_config WHERE id=1").fetchone()[0])
            result["cloud_replace_ok"] = credentials.secret(cloud_ref) == v2
            r3 = client.delete("/api/cloud/config")
            result["cloud_clear_status"] = r3.status_code
            result["cloud_clear_no_secret"] = credentials.secret(cloud_ref) == "" and raw_read(cloud_ref) == ""

            r4 = client.post("/api/ai/config", json={"endpoint": "https://api.example.invalid/v1", "model": "st6-test-model", "api_key": v3})
            result["ai_save_status"] = r4.status_code
            with sqlite3.connect(db_path) as conn:
                ai_ref = conn.execute("SELECT ai_key FROM integration_config WHERE id=1").fetchone()[0]
            own_refs.append(ai_ref)
            result["ai_db_is_ref_not_plaintext"] = ai_ref.startswith("Startrail/") and v3 not in str(ai_ref)
            result["ai_secret_roundtrip"] = credentials.secret(ai_ref) == v3
            result["ai_secret_cross_process"] = child_read(ai_ref, v3)
            r5 = client.post("/api/ai/clear")
            result["ai_clear_status"] = r5.status_code
            result["ai_clear_no_secret"] = credentials.secret(ai_ref) == "" and raw_read(ai_ref) == ""
finally:
    # 本轮经应用路径新建的目标同样清理（先记录 ref，删除只针对它）
    for _local in ("cloud_ref", "ai_ref"):
        _r = locals().get(_local)
        if isinstance(_r, str) and _r.startswith("Startrail/") and raw_read(_r):
            try:
                win32cred.CredDelete(_r, win32cred.CRED_TYPE_GENERIC, 0)
            except Exception:
                pass
    result["all_own_targets_no_residue"] = all(raw_read(x) == "" for x in own_refs) and result.get("cleanup_no_residue", False)
    save()
