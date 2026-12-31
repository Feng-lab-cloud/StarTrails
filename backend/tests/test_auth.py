"""以临时 SQLite 库验证登录边界、会话生命周期和旧库升级。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import pbkdf2_hmac, sha256
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import db
from app.api.auth import COOKIE
from app.main import create_app
from app.services import auth, backup
from auth_client import ORIGIN

ACCOUNT = {"username": "小星.A_2-", "password": " 密码12345 "}
LOCKED = {"registered": True, "authenticated": False}
STATUS = "/api/auth/status"
REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"


@pytest.fixture
def browser(tmp_path):
    with TestClient(create_app(data_dir=tmp_path), base_url=ORIGIN) as client:
        yield client


def test_all_business_routes_require_login_before_validation(browser):
    assert browser.get(STATUS).json() == dict(registered=False, authenticated=False)
    assert set(browser.get("/api/health").json()) == {"status", "app", "version"}
    # 基于实际路由清单覆盖下载、导出、备份列表、重置、MCP 等无请求体或无数据库依赖的端点。
    assert browser.app.docs_url is None and browser.app.redoc_url is None
    paths = browser.get("/openapi.json").json()["paths"]
    assert {"/api/files/{fid}/download", "/api/backup/export", "/api/mcp/tools"} <= paths.keys()
    for path, operations in paths.items():
        if path in {STATUS, LOGIN, REGISTER, LOGOUT, "/api/health"}:
            continue
        for method in operations:
            response = browser.request(method, path)
            assert response.status_code == 401, (path, method)
            assert response.json()["error"]["code"] == "auth_required"
            assert response.headers["cache-control"] == "no-store"


def test_register_requires_separate_login_and_logout_revokes_cookie(browser, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(auth, "time", lambda: now)
    registration = browser.post(REGISTER, json=ACCOUNT)
    assert registration.json() == LOCKED and COOKIE not in browser.cookies
    assert browser.get(STATUS).json() == LOCKED
    assert browser.get("/api/backup/export").status_code == 401
    assert browser.post(REGISTER, json=ACCOUNT).status_code == 409
    for invalid in [dict(ACCOUNT, username="其他"), dict(ACCOUNT, password=ACCOUNT["password"].strip())]:
        response = browser.post(LOGIN, json=invalid)
        assert response.status_code == 401 and response.json()["error"]["code"] == "invalid_credentials"
        assert ACCOUNT["username"] not in response.text and invalid["password"] not in response.text
    login = browser.post(LOGIN, json=ACCOUNT)
    assert login.json() == dict(registered=True, authenticated=True, username=ACCOUNT["username"],
                                expires_at=now + 12 * 3600)
    assert login.json() == browser.get(STATUS).json()
    cookie = login.headers["set-cookie"].lower()
    assert all(s in cookie for s in ("httponly", "samesite=strict", "max-age=43200", "path=/api"))
    assert "domain=" not in cookie
    token = browser.cookies[COOKIE]
    assert token not in login.text
    assert browser.get("/api/stats").is_success
    logout = browser.post(LOGOUT)
    assert logout.json() == LOCKED and COOKIE not in browser.cookies
    headers = {"Cookie": f"{COOKIE}={token}"}
    assert browser.get(STATUS, headers=headers).json() == LOCKED
    assert browser.get("/api/files/F-0001/download", headers=headers).status_code == 401
    assert all(r.headers["cache-control"] == "no-store" for r in (registration, login, logout))


def test_server_expiration_and_rotation(browser, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(auth, "time", lambda: now)
    browser.post(REGISTER, json=ACCOUNT)
    browser.post(LOGIN, json=ACCOUNT)
    old_cookie = {"Cookie": f"{COOKIE}={browser.cookies[COOKIE]}"}
    expires = browser.post(LOGIN, json=ACCOUNT).json()["expires_at"]
    assert browser.get("/api/settings", headers=old_cookie).status_code == 401
    now = expires - 1
    assert browser.get("/api/settings").is_success
    now = expires
    assert browser.get("/api/settings").status_code == 401
    assert browser.get(STATUS).json() == LOCKED


def test_only_one_owner_under_concurrent_registration(tmp_path):
    apps = [create_app(data_dir=tmp_path) for _ in range(2)]
    barrier = Barrier(2)

    def attempt(i):
        with TestClient(apps[i], base_url=ORIGIN) as client:
            barrier.wait(timeout=10)
            return client.post(REGISTER, json=dict(ACCOUNT, username=f"用户{i}")).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(attempt, range(2)))
    assert sorted(statuses) == [200, 409]
    with closing(db.connect(apps[0].state.db_path)) as conn:
        assert [r[0] for r in conn.execute("SELECT username FROM auth_owner")] == [f"用户{statuses.index(200)}"]


def test_input_limits_and_redaction(browser):
    bad_names = ("a", "a" * 33, "有 空格", "a/b", "a@b", "a\n")
    bad_passwords = ("a" * 7, "a" * 129, " " * 8, {"fake": "sensitive"})
    invalid_inputs = [dict(ACCOUNT, username=u) for u in bad_names]
    invalid_inputs.extend(dict(ACCOUNT, password=p) for p in bad_passwords)
    for invalid in invalid_inputs:
        response = browser.post(REGISTER, json=invalid)
        assert response.status_code == 422
        assert ACCOUNT["password"] not in response.text and "sensitive" not in response.text
    assert browser.post(REGISTER, json=dict(username="星" * 32, password="🌠" * 128)).is_success


def test_login_throttle_persists_across_clients_and_clears_after_wait(browser, tmp_path, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(auth, "time", lambda: now)
    browser.post(REGISTER, json=ACCOUNT)
    for i in range(5):
        assert browser.post(LOGIN, json=dict(ACCOUNT, username=f"未知{i}")).status_code == 401
    with TestClient(create_app(data_dir=tmp_path), base_url=ORIGIN) as other:
        denied = other.post(LOGIN, json=ACCOUNT)
        assert denied.status_code == 429 and denied.json()["error"]["code"] == "rate_limited"
        now += 60
        assert other.post(LOGIN, json=ACCOUNT).is_success


def test_guard_also_applies_to_public_auth_routes(browser):
    for headers in ({"Host": "testserver"}, {"Origin": "http://127.0.0.1:8001"},
                    {"Referer": "https://outside.example/"}, {"Sec-Fetch-Site": "same-site"}):
        assert browser.post(REGISTER, json=ACCOUNT, headers=headers).status_code == 403
    assert not browser.get(STATUS).json()["registered"]
    browser.post(REGISTER, json=ACCOUNT)
    browser.post(LOGIN, json=ACCOUNT)
    assert browser.post(LOGOUT, headers={"Origin": "null"}).status_code == 403
    assert browser.get(STATUS).json()["authenticated"]


def test_mounted_api_is_still_protected(browser):
    with TestClient(browser.app, base_url=ORIGIN, root_path="/startrail") as client:
        assert client.get("/startrail/api/settings").status_code == 401


def test_old_data_migrates_and_backup_restore_reset_keep_auth(tmp_path):
    path = db.db_path_for(tmp_path)
    with closing(db.connect(path)) as conn:
        for version, sql in db.MIGRATIONS:
            if version <= 2:
                conn.executescript(sql)
        conn.execute("INSERT INTO meta VALUES ('schema_version', '2')")
        db.set_setting(conn, "timezone", "UTC")
        old = backup.snapshot(conn)
    with TestClient(create_app(data_dir=tmp_path), base_url=ORIGIN) as client:
        assert client.post(REGISTER, json=ACCOUNT).is_success
        assert client.post(LOGIN, json=ACCOUNT).is_success
        assert client.get("/api/settings").json()["timezone"] == "UTC"
        with closing(db.connect(path)) as conn:
            owner = conn.execute("SELECT * FROM auth_owner").fetchone()
            assert len(owner["salt"]) >= 16 and owner["rounds"] >= 600_000
            assert owner["password_hash"] == pbkdf2_hmac(
                "sha256", ACCOUNT["password"].encode(), owner["salt"], owner["rounds"]
            )
            stored = conn.execute("SELECT token_hash FROM auth_sessions").fetchone()[0]
            assert stored == sha256(client.cookies[COOKIE].encode()).digest()
        exported = client.get("/api/backup/export")
        assert exported.headers["cache-control"] == "no-store"
        assert not {"auth_owner", "auth_sessions"}.intersection(exported.json()["tables"])
        assert not any(s in exported.text for s in (*ACCOUNT.values(), client.cookies[COOKIE]))
        for table in ("auth_owner", "auth_sessions"):
            injected = exported.json()
            injected["tables"][table] = []
            injected["counts"][table] = 0
            assert client.post("/api/backup/restore", json={"payload": injected, "mode": "replace"}).status_code == 400
        assert client.post("/api/backup/restore", json={"payload": old, "mode": "replace"}).is_success
        assert client.get("/api/settings").json()["schema_version"] == db.LATEST_SCHEMA_VERSION
        assert client.post("/api/reset", json={"scope": "all", "confirm": True}).is_success
        assert client.get(STATUS).json()["authenticated"]
        client.post(LOGOUT)
        assert client.post(REGISTER, json=ACCOUNT).status_code == 409
        assert client.post(LOGIN, json=ACCOUNT).is_success
