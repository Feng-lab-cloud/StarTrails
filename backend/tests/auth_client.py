"""业务测试通过真实的注册与登录接口取得会话，仅供临时数据库使用。"""
from fastapi.testclient import TestClient

ORIGIN = "http://127.0.0.1:8000"


def authenticated_client(app) -> TestClient:
    client = TestClient(app, base_url=ORIGIN)
    account = {"username": "本机_test", "password": "pytest-only-password"}
    assert client.post("/api/auth/register", json=account).is_success
    assert client.post("/api/auth/login", json=account).json()["authenticated"]
    return client
