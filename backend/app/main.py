"""星轨 · FastAPI 入口。

启动：  uvicorn app.main:app --app-dir backend --port 8000
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import get_route_path

from . import db
from .api import calendar as calendar_api
from .api import archives as archives_api
from .api import atlas, auth
from .api import ai as ai_api
from .api import files as files_api
from .api import events, grades, mcp as mcp_api, people, reviews as reviews_api, system
from .core import AppError
from .services.auth import AuthStore

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

LOCAL_HOST = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?")
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PUBLIC_API = {
    ("GET", "/api/health"), ("GET", "/api/auth/status"),
    ("POST", "/api/auth/register"), ("POST", "/api/auth/login"), ("POST", "/api/auth/logout"),
}


def _guard_error(code: str, message: str, status: int = 403):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}},
                        headers={"Cache-Control": "no-store"})


def create_app(db_path: str | Path | None = None, data_dir: str | Path | None = None) -> FastAPI:
    if data_dir is None:
        data_dir = Path(db_path).parent if db_path else db.get_data_dir()
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    dbp = Path(db_path) if db_path else db.db_path_for(data_dir)

    conn = db.connect(dbp)
    db.init_db(conn)
    conn.close()

    # 仅保留本地 OpenAPI 定义，避免交互式文档在应用同源下执行第三方 CDN 脚本。
    app = FastAPI(title="星轨 · 个人数据助手", version=db.APP_VERSION, docs_url=None, redoc_url=None,
                  description="同一条记录贯通学习成绩、云端资料、人际网络、每日日程与日月复盘。")
    app.state.db_path = str(dbp)
    app.state.data_dir = str(data_dir)
    app.state.auth = AuthStore(dbp)

    # 只信任本机回环来源；不再使用通配 "*" 的 CORS。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[],
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$",
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def local_origin_guard(request: Request, call_next):
        """DNS rebinding / CSRF 边界：只接受本机 Host 与受信任本机来源的写请求。"""
        host_header = request.headers.get("host", "").lower()
        if not LOCAL_HOST.fullmatch(host_header):
            return _guard_error("host_not_allowed", "只接受本机回环地址访问")
        origin = request.headers.get("origin") or ""
        expected = request.url.scheme + '://' + host_header
        if origin and origin.lower() != expected:
            return _guard_error("origin_not_allowed", "不接受来自外部来源的请求")
        if request.method.upper() in UNSAFE_METHODS:
            site = (request.headers.get("sec-fetch-site") or "").lower()
            if site and site not in ("same-origin", "none"):
                return _guard_error("cross_site_blocked", "不接受跨站写入请求")
            referer = request.headers.get("referer") or ""
            if referer and not referer.lower().startswith(expected + '/'):
                return _guard_error("referer_not_allowed", "写请求来源不受信任")

        # 在路由解析请求体、执行依赖和读取业务数据之前，默认拒绝所有未授权 API 请求。
        path = get_route_path(request.scope)
        is_api = path == "/api" or path.startswith("/api/")
        if is_api and (request.method, path) not in PUBLIC_API:
            token = auth.session_token(request)
            if not token or not (await run_in_threadpool(app.state.auth.status, token))["authenticated"]:
                return _guard_error("auth_required", "请先登录。", 401)
        response = await call_next(request)
        if is_api or response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": exc.code, "message": exc.message}})

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        # 绝不回显 input/ctx：422 详情里可能含刚提交的密钥、密码等。
        safe = [{"type": str(e.get("type", "")), "loc": list(e.get("loc", [])), "msg": str(e.get("msg", ""))}
                for e in exc.errors()]
        return JSONResponse(status_code=422, content={
            "error": {"code": "validation_error", "message": "输入校验失败",
                      "details": safe}})

    for r in (auth.router, archives_api.router, archives_api.docs, atlas.router, grades.router, events.router, people.router, calendar_api.router, system.router,
              files_api.router, files_api.cloud_router, reviews_api.router, ai_api.router, mcp_api.router):
        app.include_router(r)

    # ---- 前端静态文件（若已构建）----
    # 只从规范的构建目录提供静态文件；绝不跟随 data_dir 里的任意文件。
    dist = FRONTEND_DIST
    if dist.exists() and (dist / "index.html").exists():
        dist_res = dist.resolve()
        assets = dist / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "接口不存在"}})
            try:
                target = (dist_res / full_path).resolve()
                target.relative_to(dist_res)
            except (ValueError, OSError):
                return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "文件不存在"}})
            if full_path and target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(dist_res / "index.html"))
    else:
        @app.get("/", include_in_schema=False)
        async def root_info():
            return {"app": "星轨 · 个人数据助手", "docs": "/openapi.json", "message": "前端尚未构建，请运行 npm run build"}

    return app


app = create_app()


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    port = int(os.environ.get("STARTRAIL_PORT", "8000"))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=False)
