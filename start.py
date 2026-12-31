#!/usr/bin/env python3
r"""星轨 · 个人数据助手 —— 一条命令启动。

用法：
    python start.py                 # 打开 http://127.0.0.1:8000
    python start.py --port 8765     # 换端口
    python start.py --no-browser    # 不自动打开浏览器
    python start.py --data-dir D:\my-startrail-data

依赖：先运行 `python -m pip install -r backend/requirements.txt`；
前端构建：`cd frontend && npm install && npm run build`。
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="星轨 · 个人数据助手 本地启动器")
    parser.add_argument("--port", type=int, default=int(os.environ.get("STARTRAIL_PORT", "8000")))
    parser.add_argument("--data-dir", default=os.environ.get("STARTRAIL_DATA_DIR", ""),
                        help="数据目录（默认 ./data；可用 STARTRAIL_DATA_DIR 覆盖）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    if args.data_dir:
        os.environ["STARTRAIL_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())
    os.environ["STARTRAIL_PORT"] = str(args.port)

    sys.path.insert(0, str(ROOT / "backend"))
    try:
        import uvicorn
        from app.main import create_app
    except ImportError as exc:  # 友好提示，而不是直接 traceback
        print(f"缺少后端依赖：{exc}")
        print("请先运行： python -m pip install -r backend/requirements.txt")
        return 1

    dist = ROOT / "frontend" / "dist" / "index.html"
    if not dist.exists():
        print("提示：尚未发现前端构建产物 frontend/dist/index.html。")
        print("请先运行： cd frontend && npm install && npm run build")
        print("（现在仍会启动 API，可访问 /openapi.json 查看接口定义。）")

    app = create_app()
    url = f"http://127.0.0.1:{args.port}"
    print(f"星轨 · 个人数据助手 正在启动：{url}")
    print("按 Ctrl+C 停止。启用云库后会同步资料，AI 请求需预览和确认。")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
