"""Headless QA for the starry-background console redesign.

Run: python -X utf8 qa/console_check.py
Uses an isolated disposable database, mocked Windows credentials, and loopback
only. Screenshots contain synthetic records only.
"""
import json
import os
import secrets
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'qa' / 'results-console'
SIZES = [(1440, 960), (1280, 800), (390, 844), (360, 800)]
ROUTES = ['overview', 'grades', 'files', 'people', 'calendar', 'reviews', 'ai', 'mcp', 'search', 'settings']


@contextmanager
def service():
    with tempfile.TemporaryDirectory(prefix='startrail-console-') as tmp, patch.dict(
            os.environ, STARTRAIL_DATA_DIR=tmp, NO_PROXY='127.0.0.1', no_proxy='127.0.0.1'):
        sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'backend' / 'tests')]
        from fake_vault import FakeVault
        from app import credentials
        with patch.object(credentials, 'win32cred', FakeVault()), socket.socket() as sock:
            from app.main import app
            if Path(app.state.db_path).resolve().parent != Path(tmp).resolve():
                raise RuntimeError('Refusing to use a non-temporary database')
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started:
                    if not thread.is_alive() or time.monotonic() > deadline:
                        raise RuntimeError('Temporary server did not start')
                    time.sleep(.02)
                yield f'http://127.0.0.1:{port}'
            finally:
                server.should_exit = True
                thread.join(5)
                if thread.is_alive():
                    raise RuntimeError('Temporary server did not stop')


def sign_in(request, url, account=None):
    """Authenticate a Playwright context against the disposable service above."""
    endpoint = url + '/api/auth/'
    if account is None:
        account = {'username': '星轨测试', 'password': secrets.token_urlsafe(24)}
        request.post(endpoint + 'register', data=account, fail_on_status_code=True, max_redirects=0)
    request.post(endpoint + 'login', data=account, fail_on_status_code=True, max_redirects=0)
    return account


def seed(api, today):
    def day(offset):
        return (today + timedelta(days=offset)).isoformat()
    people = [api('/people', name=name, relation=role, next_follow_up=day(i // 2))['id']
              for i, (name, role) in enumerate([('小岚', '学习搭子'), ('小舟', '同桌'), ('小满', '组员'),
                                               ('小禾', '同学'), ('小川', '组员')])]
    for a, b in [(0, 2), (1, 3), (2, 4)]:
        api('/people/link', a_id=people[a], b_id=people[b], label='学习小组')
    for i, (exam, score) in enumerate([('单元测', 71), ('周测', 78), ('月考', 75),
                                       ('函数', 84), ('几何', 88), ('综合测', 93)]):
        grade = api('/grades', subject='数学', exam_name=exam, score=score,
                    full_score=100, exam_date=day(3 * (i - 5)), tags=['数学'])
    api('/grades/goals', subject='数学', term=grade['term'], target_rate=95)
    for offset, hour, title, group, actual in [
        (-4, 16, '回顾三角函数', [1, 4], 40), (-1, 19, '整理单元错题', [2, 3], 35),
        (0, 8, '函数图像练习', [0, 1], 42), (0, 14, '小组讨论解析几何', [1, 2], None),
        (0, 19, '复习错题与笔记', [], None), (1, 10, '绘制知识导图', [0, 3], None),
        (3, 15, '专题自测', [], None),
    ]:
        event = api('/events', title=title, date=day(offset), start_time=f'{hour:02}:00',
                    end_time=f'{hour:02}:45', grade_id=grade['id'], attendee_ids=[people[i] for i in group])
        if actual:
            api(f"/events/{event['id']}/complete", actual_minutes=actual)


MEASURE = """() => {
  const visible = el => { const s=getComputedStyle(el), r=el.getBoundingClientRect(); return s.display!=='none' && s.visibility!=='hidden' && r.width>0 && r.height>0; };
  const out = [...document.querySelectorAll('.c-main *')].filter(el => visible(el) && el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflowX === 'visible').map(el => el.tagName+'.'+el.className).slice(0,8);
  const canvas = document.querySelector('.sky canvas');
  const activeNav = [...document.querySelectorAll('.c-sections .c-nav-item.active')];
  const tabbar = document.querySelector('.c-tabbar');
  const side = document.querySelector('.c-sidebar');
  const main = document.querySelector('.c-main');
  const mainRect = main.getBoundingClientRect(), sideRect=side.getBoundingClientRect(), barRect=tabbar.getBoundingClientRect();
  return {
    overflow: document.documentElement.scrollWidth-innerWidth, overflowNodes:out,
    bodyText:(document.querySelector('main').innerText||'').trim().length,
    sky:document.querySelectorAll('.sky').length, starCanvas:canvas?canvas.width:0,
    modules:document.querySelectorAll('.c-modules .c-module').length,
    activeSide:activeNav.length, sideVisible:visible(side), sideInView:visible(side) && sideRect.x + sideRect.width > 0 && sideRect.x < innerWidth, sideRect:{x:sideRect.x,w:sideRect.width},
    tabVisible:visible(tabbar), tabRect:{top:barRect.top,h:barRect.height,w:barRect.width}, mainRect:{x:mainRect.x,w:mainRect.width},
    horizontalScroll:document.documentElement.scrollWidth>innerWidth,
    topbar:document.querySelector('.c-topbar').getBoundingClientRect().height,
    title:document.title,
  };
}"""


def run():
    OUT.mkdir(exist_ok=True)
    report = {'sizes': {}, 'routes': [], 'errors': [], 'interactions': {}, 'chrome': ''}
    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            report['chrome'] = browser.version
            page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='no-preference', service_workers='block')
            sign_in(page.request, url)
            page.set_default_timeout(10000)
            page.on('pageerror', lambda e: report['errors'].append('pageerror: ' + str(e)))
            page.on('console', lambda msg: report['errors'].append('console: ' + msg.text) if msg.type == 'error' else None)
            page.on('response', lambda r: report['errors'].append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
            page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

            def api(path, **fields):
                response = page.request.fetch(url + '/api' + path, method='POST' if fields else 'GET',
                                              data=fields or None, fail_on_status_code=True, max_redirects=0)
                return response.json()

            def check_layout(label, route, shot=True, wait='.c-main'):
                page.locator(wait).first.wait_for()
                page.mouse.move(0, 0)
                page.locator('.toast').first.wait_for(state='detached', timeout=5000) if page.locator('.toast').count() else None
                page.wait_for_timeout(450)
                m = page.evaluate(MEASURE)
                vw, vh = page.viewport_size['width'], page.viewport_size['height']
                compact = vw <= 980
                errs = []
                if m['overflow'] > 1: errs.append(f"overflow {m['overflow']}px {m['overflowNodes']}")
                if m['bodyText'] < 30 and route not in ('search',): errs.append('unexpectedly short main content')
                if m['sky'] != 1 or m['starCanvas'] <= 0: errs.append(f"star sky invalid {m}")
                if route == 'overview' and m['modules'] != 4: errs.append(f"modules {m['modules']} != 4")
                if compact:
                    if m['sideInView']: errs.append('mobile sidebar should be hidden')
                    if not m['tabVisible']: errs.append('mobile tabbar missing')
                    if abs(m['tabRect']['w'] - vw) > 1: errs.append('tabbar does not span viewport')
                    if m['tabRect']['top'] + m['tabRect']['h'] > vh + 1: errs.append('tabbar below viewport')
                    if m['mainRect']['x'] > 1: errs.append('main should use full mobile width')
                else:
                    if not m['sideInView'] or m['sideRect']['x'] < -1 or m['mainRect']['x'] < 200: errs.append('desktop sidebar missing/overlapping')
                    if m['tabVisible']: errs.append('desktop shows mobile tabbar')
                if route != 'record' and m['activeSide'] != 1: errs.append(f"active sidebar count {m['activeSide']}")
                report['routes'].append({'label': label, 'route': route, 'layout': m, 'errors': errs})
                for e in errs: report['errors'].append(label + ': ' + e)
                if shot: page.screenshot(path=OUT / f'{label}.png', mask=[page.locator('.c-main code')] if route == 'settings' else [])

            # Empty real data on the overview: guided first-run experience.
            page.goto(url + '/', wait_until='networkidle')
            page.get_by_role('button', name='＋ 记成绩', exact=True).wait_for()
            for vw, vh in [(1440, 960), (360, 800)]:
                page.set_viewport_size({'width': vw, 'height': vh})
                check_layout(f'empty-overview-{vw}', 'overview')

            # Populate and sample records in isolated DB.
            stats = api('/stats')
            seed(api, date.fromisoformat(stats['now'][:10]))
            page.request.post(url + '/api/sample/load', fail_on_status_code=True, max_redirects=0)
            page.emulate_media(reduced_motion='reduce')
            page.reload(wait_until='networkidle')
            page.locator('.timeline-item').first.wait_for()
            for vw, vh in SIZES:
                page.set_viewport_size({'width': vw, 'height': vh})
                check_layout(f'overview-real-{vw}x{vh}', 'overview')
            for route in ROUTES:
                page.set_viewport_size({'width': 1440, 'height': 960})
                page.goto(url + '/#/' + route, wait_until='networkidle')
                if route == 'grades':
                    page.locator('.trend-svg').wait_for()
                check_layout('route-' + route + '-1440', route)
                page.set_viewport_size({'width': 390, 'height': 844})
                check_layout('route-' + route + '-390', route)
            report['interactions']['routes_checked'] = len(ROUTES)

            # Card -> category, search -> shared result, detail -> back.
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.locator('.c-module').filter(has_text='学习成绩').click()
            page.wait_for_url('**/#/grades')
            page.locator('.trend-svg').wait_for()
            report['interactions']['module_grades'] = page.locator('.hero h1').first.inner_text()
            page.locator('.c-topbar input').fill('数学')
            page.locator('.c-topbar input').press('Enter')
            page.wait_for_url('**/#/search?q=*')
            page.wait_for_timeout(500)
            report['interactions']['search_url'] = page.url
            report['interactions']['search_text'] = page.locator('main').inner_text()[:200]
            check_layout('search-results-1440', 'search')
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.locator('.tl-title a').first.click()
            page.wait_for_url('**/#/record?id=*')
            page.wait_for_function("() => { const t = document.querySelector('main').innerText; return t.includes('编号 E-') && !t.includes('正在读取'); }")
            report['interactions']['record'] = page.locator('main').inner_text()[:220]
            check_layout('record-detail-1440', 'record')

            # Mobile drawer and bottom shortcuts are operable.
            page.set_viewport_size({'width': 360, 'height': 800})
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.get_by_role('button', name='打开全部功能').click()
            page.locator('.c-sidebar.open').wait_for()
            page.wait_for_timeout(300)
            report['interactions']['drawer_nav_links'] = page.locator('.c-sidebar.open .c-nav-item').count()
            page.screenshot(path=OUT / 'mobile-drawer-360.png')
            page.locator('.c-sidebar.open .c-nav-item').filter(has_text='日月复盘').click()
            page.wait_for_url('**/#/reviews')
            page.locator('.c-sidebar.open').wait_for(state='detached')
            check_layout('mobile-reviews-after-drawer-360', 'reviews')
            page.locator('.c-tabbar a').filter(has_text='资料库').click()
            page.wait_for_url('**/#/files')
            page.wait_for_function("() => document.querySelector('.c-main .hero h1')?.textContent === '资料库'")
            report['interactions']['mobile_tab_files'] = page.locator('.hero h1').inner_text()

            # Sample scope is visibly marked and barred from real-only records by the scope.
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.get_by_role('button', name='虚构示例', exact=True).click()
            page.get_by_role('button', name='虚构示例', exact=True).get_attribute('aria-pressed')
            page.locator('.timeline-item').first.wait_for()
            page.wait_for_timeout(400)
            report['interactions']['sample_pressed'] = page.get_by_role('button', name='虚构示例', exact=True).get_attribute('aria-pressed')
            report['interactions']['sample_module_counts'] = page.locator('.c-module-count').all_inner_texts()
            page.screenshot(path=OUT / 'overview-sample-1440.png')
            page.goto(url + '/#/ai', wait_until='networkidle')
            page.locator('.console-notice').wait_for()
            report['interactions']['sample_ai_notice'] = page.locator('.console-notice').inner_text()

            # Normal motion: background alive, observatory dialog opens and closes without losing sky.
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.emulate_media(reduced_motion='no-preference')
            page.get_by_role('button', name='我的数据', exact=True).click()
            page.locator('.timeline-item').first.wait_for()
            first = page.screenshot()
            page.wait_for_timeout(650)
            second = page.screenshot()
            report['interactions']['sky_animates'] = first != second
            if first == second: report['errors'].append('sky did not animate with reduced motion disabled')
            page.locator('[data-observe]').click()
            dialog = page.locator('dialog.observatory[open]')
            dialog.wait_for()
            page.wait_for_timeout(600)
            page.mouse.click(1030, 260)
            dialog.locator('.meteor-shower').last.wait_for(state='attached')
            report['interactions']['observatory'] = dialog.inner_text()
            page.screenshot(path=OUT / 'observatory-1440.png')
            page.keyboard.press('Escape')
            page.locator('dialog.observatory').wait_for(state='detached')
            if page.locator('.sky').count() != 1: report['errors'].append('sky layers after closing observatory')
            report['interactions']['sky_after_observatory'] = page.locator('.sky').count()
        finally:
            browser.close()
    report['ok'] = not report['errors'] and all(i['errors'] == [] for i in report['routes'])
    (OUT / 'console.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('routes',)}, ensure_ascii=False, indent=2))
    print(f"Checked {len(report['routes'])} layouts; errors: {len(report['errors'])}")
    if report['errors']:
        print('\n'.join(report['errors']))
        raise SystemExit(1)


if __name__ == '__main__':
    run()
