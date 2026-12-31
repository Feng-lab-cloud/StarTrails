"""星轨 · 前端页面冒烟测试（Playwright + 本机 Chrome，无头）。

前提：后端已启动（默认 http://127.0.0.1:8000），已构建 frontend/dist，并已载入示例数据。
用法：python tools/ui_smoke.py [http://127.0.0.1:8000]
可选环境变量：STARTRAIL_CHROME 指定 Chrome/Edge 可执行文件路径。
"""
from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STARTRAIL_URL", "http://127.0.0.1:8000")).rstrip("/")
CHROME = os.environ.get("STARTRAIL_CHROME") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SHOT_DIR = os.environ.get("STARTRAIL_UI_SHOTS", "").strip()

PAGES = [
    ("#/today", "今日行动", ["今日行动", "今日安排", "下一项行动"]),
    ("#/grades", "学业星轨", ["学业星轨", "得分率", "目标"]),
    ("#/calendar", "日历与节奏", ["日历与节奏"]),
    ("#/people", "人际星图", ["人际星图"]),
    ("#/settings", "设置与数据", ["设置与数据", "备份"]),
    ("#/search?q=函数", "全局检索", ["全局检索"]),
    ("#/files", "资料库", ["资料库"]),
    ("#/reviews", "日月复盘", ["日月复盘"]),
    ("#/ai", "云端 AI", ["云端 AI"]),
    ("#/mcp", "MCP 授权", ["MCP 授权"]),
]


def main() -> int:
    errors: list[str] = []
    failures: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None, headless=True,
                                    args=["--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 1100})
        ctx.add_init_script("localStorage.setItem('startrail-scope', 'sample')")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        for i, (route, title, must) in enumerate(PAGES):
            page.goto(BASE + "/" + route)
            page.wait_for_timeout(1200)
            body = page.inner_text("body")
            if SHOT_DIR:
                os.makedirs(SHOT_DIR, exist_ok=True)
                page.screenshot(path=os.path.join(SHOT_DIR, f"{i}_{route.strip('#/').split('?')[0]}.png"), full_page=True)
            if title not in body:
                failures.append(f"{route}: missing title {title!r}")
            for m in must:
                if m not in body:
                    failures.append(f"{route}: missing text {m!r}")
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            print(f"{route:<16} text={len(body):<5} overflow={overflow}")
            if overflow > 1:
                failures.append(f"{route}: horizontal overflow {overflow}px at 1440")

        # 窄屏 390：不横向溢出
        page.set_viewport_size({"width": 390, "height": 900})
        for route in ("#/today", "#/grades", "#/calendar", "#/people", "#/files", "#/reviews", "#/ai", "#/mcp"):
            page.goto(BASE + "/" + route)
            page.wait_for_timeout(900)
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            print(f"narrow {route:<12} overflow={overflow}")
            if overflow > 1:
                failures.append(f"narrow {route}: horizontal overflow {overflow}px at 390")
        page.set_viewport_size({"width": 1440, "height": 1100})

        # 减少动效开关：点设置页的开关 → data-reduce=1 → 再点回 0
        page.goto(BASE + "/#/settings")
        page.wait_for_timeout(800)
        before = page.evaluate("document.documentElement.getAttribute('data-reduce')")
        btn = page.locator("button[aria-label='减少动效开关']")
        btn.click()
        page.wait_for_timeout(500)
        after = page.evaluate("document.documentElement.getAttribute('data-reduce')")
        print("reduce-motion", before, "->", after)
        if after != "1":
            failures.append("reduce-motion toggle did not set data-reduce=1")
        btn.click()
        page.wait_for_timeout(500)
        if page.evaluate("document.documentElement.getAttribute('data-reduce')") != "0":
            failures.append("reduce-motion toggle did not restore data-reduce=0")

        browser.close()

    print("console/page errors:", len(errors))
    for e in errors[:20]:
        print("  ERR", e)
    if errors:
        failures.append(f"{len(errors)} console/page errors")
    if failures:
        print("FAIL")
        for f in failures:
            print("  ", f)
        return 1
    print("OK: UI smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
