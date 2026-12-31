"""Run `python -X utf8 qa/motion_check.py` against a prebuilt frontend.

Requires the backend dependencies, Playwright with Chrome, and Pillow with WebP.
The browser, vault and SQLite data are disposable. Only QA outputs persist.
"""
import io
import json
import os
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
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'qa' / 'results-motion'
SIZES = [(1440, 960), (390, 844), (360, 800)]
READY = {'today': '.today-hero', 'grades': '.trend-svg', 'people': '.graph-wrap',
         'calendar': 'button.cal-cell.sel', 'settings': '[aria-label="减少动效开关"]'}


@contextmanager
def service():
    # app.main creates its default app at import time. Isolate it before importing.
    with tempfile.TemporaryDirectory(prefix='startrail-motion-') as tmp, patch.dict(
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
                        raise RuntimeError('Temporary ASGI server did not start')
                    time.sleep(.02)
                yield f'http://127.0.0.1:{port}'
            finally:
                server.should_exit = True
                thread.join(5)
                if thread.is_alive():
                    raise RuntimeError('Temporary ASGI server did not stop')


def seed(api, today):
    """Create a populated personal view in the temporary DB, without test-clock UI."""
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


def go(page, route):
    page.locator(f'.nav a[href="#/{route}"]').click()
    page.locator(f'.app[data-page="{route}"] main {READY[route]}').wait_for()
    page.mouse.move(0, 0)


LAYOUT = """() => {
    const count = s => document.querySelectorAll(s).length;
    const menu = document.querySelector('.nav');
    const previous = menu.scrollLeft;
    const blocked = [];
    for (const link of document.querySelectorAll('.nav a, .brand, .scope-toggle button, .topbar input')) {
        if (menu.contains(link)) link.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
        const r = link.getBoundingClientRect();
        if (!r.width || !link.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2)))
            blocked.push(link.textContent || link.name);
    }
    menu.scrollTo({left:previous,behavior:'instant'});
    window.scrollTo({top:0,behavior:'instant'});
    return {overflow:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-innerWidth,
            blocked, links:count('.nav a'), sky:count('.sky'), meteors:count('.sky .shoot'),
            hero:count('.today-hero'), orbit:count('.orbital-scene'), trend:count('.trend-svg'),
            graph:count('.graph-wrap'), active:count('.nav a.active'), main:count('main')};
}"""


def snapshot(page, name, route, report):
    width, height = page.viewport_size['width'], page.viewport_size['height']
    page.mouse.move(0, 0)
    page.evaluate('document.fonts.ready')
    page.wait_for_timeout(850)
    layout = page.evaluate(LAYOUT)
    label = f'{name}-{width}x{height}'
    report['screens'][label] = layout
    expected = dict(overflow=0, blocked=[], links=9, sky=1, meteors=3, main=1, active=1,
                    hero=int(route == 'today'), orbit=int(route == 'today'),
                    trend=int(route == 'grades'), graph=int(route == 'people'))
    for key, value in expected.items():
        if layout[key] != value:
            report['errors'].append(f'{label} {key}={layout[key]} expected {value}')
    # Settings echoes the absolute temp directory, which can include a Windows username.
    mask = [page.locator('main code')] if route == 'settings' else []
    page.screenshot(path=OUT / f'{label}.png', mask=mask, mask_color='#293754')


def probe(page, label, report, *, system=False, app=False):
    page.locator(f'html[data-reduce="{int(app)}"] .today-hero').wait_for()
    page.locator('.toast').first.wait_for(state='detached')
    page.wait_for_timeout(950)
    state = page.evaluate("""() => {
        const running = e => e.getAnimations({subtree:true}).filter(a =>
            a.playState === 'running' && a.playbackRate !== 0 && a.effect.getTiming().duration > 1);
        return {system:matchMedia('(prefers-reduced-motion: reduce)').matches,
                app:document.documentElement.dataset.reduce, sky:running(document.querySelector('.sky')).length,
                orbit:running(document.querySelector('.orbital-scene')).length,
                moving:!!document.querySelector('.orbital-scene[data-moving]'),
                all:running(document.documentElement).length};
    }""")
    # Also check rendered pixels so JS-driven motion cannot bypass the CSS checks.
    def frame():
        return Image.open(io.BytesIO(page.screenshot())).convert('RGB')

    first = frame()
    page.wait_for_timeout(480)
    diff = ImageChops.difference(first, frame()).convert('L')
    state['changed_pixels'] = sum(diff.histogram()[4:])
    report['motion'][label] = state
    if system or app:
        ok = not state['moving'] and state['all'] == 0 and state['changed_pixels'] == 0
    else:
        ok = state['moving'] and state['sky'] > 0 and state['orbit'] > 0 and state['changed_pixels'] > 50
    if not ok or state['system'] != system:
        report['errors'].append(f'{label}: {state}')


def observe(page):
    page.locator('[data-observe]').click()
    dialog = page.locator('dialog.observatory[open]')
    dialog.locator('.orbital-scene[data-moving]').wait_for()
    bounds = dialog.bounding_box()
    if any(abs(bounds[key] - page.viewport_size[key]) > 1 for key in ('width', 'height')):
        raise RuntimeError(f'Observatory does not fill viewport: {bounds}')
    launch_shower(page)


def launch_shower(page):
    page.mouse.click(page.viewport_size['width'] * .72, page.viewport_size['height'] * .26)
    shower = page.locator('dialog.observatory[open] .meteor-shower').last
    shower.wait_for(state='attached')
    if shower.locator('i').count() != 6:
        raise RuntimeError('Expected six meteors after clicking the sky')


def leave_observatory(page):
    page.keyboard.press('Escape')
    page.locator('dialog.observatory').wait_for(state='detached')
    page.locator('.today-hero .orbital-scene[data-moving]').wait_for()
    if (page.locator('.meteor-shower, .orbital-scene--immersive').count() or
            page.locator('.sky').count() != 1 or page.locator('.orbital-scene').count() != 1):
        raise RuntimeError('Observatory layers remained after Escape')


def check(page, url, report):
    errors = report['errors']
    page.set_default_timeout(7000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
    page.on('response', lambda r: errors.append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
    page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

    def api(path, **fields):
        response = page.request.fetch(url + '/api' + path, method='POST' if fields else 'GET',
                                      data=fields or None, fail_on_status_code=True, max_redirects=0)
        return response.json()

    def resize(w, h):
        page.set_viewport_size({'width': w, 'height': h})

    stats = api('/stats')
    if any(stats['counts'].values()):
        raise RuntimeError('Expected an empty database')
    page.goto(url + '/#/today')
    page.get_by_role('button', name='＋ 记成绩', exact=True).wait_for()
    for size in SIZES:
        resize(*size)
        snapshot(page, 'today-empty', 'today', report)

    seed(api, date.fromisoformat(stats['now'][:10]))
    page.request.post(url + '/api/sample/load', fail_on_status_code=True, max_redirects=0)
    page.get_by_role('button', name='虚构示例', exact=True).click()
    page.locator('.scope-banner').wait_for()
    page.locator('.timeline-item').first.wait_for()
    for size in SIZES:
        resize(*size)
        snapshot(page, 'today-sample', 'today', report)
    page.get_by_role('button', name='我的数据', exact=True).click()
    page.get_by_text('函数图像练习', exact=True).first.wait_for()
    for size in SIZES:
        resize(*size)
        for route in READY:
            go(page, route)
            snapshot(page, route, route, report)
            if route == 'today':
                observe(page)
                page.wait_for_timeout(2400)
                launch_shower(page)
                page.wait_for_timeout(350)
                page.screenshot(path=OUT / f'observatory-{size[0]}x{size[1]}.png')
                leave_observatory(page)
                report['observatory'].append(size)
        print('Checked', size, flush=True)

    resize(*SIZES[0])
    go(page, 'today')
    probe(page, 'normal', report)
    page.emulate_media(reduced_motion='reduce')
    probe(page, 'system-reduce', report, system=True)
    page.emulate_media(reduced_motion='no-preference')
    probe(page, 'system-restored', report)
    for enabled in (True, False):
        go(page, 'settings')
        page.locator(READY['settings']).click()
        page.locator(f'html[data-reduce="{int(enabled)}"]').wait_for()
        go(page, 'today')
        probe(page, 'app-reduce' if enabled else 'app-restored', report, app=enabled)
    if api('/settings')['reduce_motion']:
        raise RuntimeError('Motion setting did not reset')
    return capture(page)


def capture(page):
    """Measure each frame at capture time, deferring decoding and resizing until later."""
    shots = []
    # Start the preview just before the first meteor's 1.5 s delay elapses.
    page.locator('.sky .shoot').first.evaluate('el => el.getAnimations()[0].currentTime = 700')
    for route, length in [('today', 3.1), ('observatory', 2.6), ('people', 1.5)]:
        if route == 'observatory':
            observe(page)
        elif route == 'people':
            leave_observatory(page)
            go(page, route)
        start = time.perf_counter()
        while time.perf_counter() - start < length:
            before = time.perf_counter()
            data = page.screenshot(type='jpeg', quality=97)
            after = time.perf_counter()
            shots.append((route, (before + after) / 2, data))
            time.sleep(max(0, 1 / 16 - (after - before)))
    return shots


def encode(shots):
    times = [round((stamp - shots[0][1]) * 1000) for _, stamp, _ in shots]
    times.append(times[-1] + 63)
    home_ms = times[next(i for i, s in enumerate(shots) if s[0] != 'today')]
    if home_ms < 3000 or times[-1] > 9000:
        raise RuntimeError(f'Unexpected capture timing: home {home_ms} ms, total {times[-1]} ms')
    frames = [Image.open(io.BytesIO(data)).resize((1200, 800), Image.Resampling.LANCZOS)
              for _, _, data in shots]
    for quality, step in [(91, 1), (84, 1), (84, 2), (74, 2), (74, 3)]:
        # Retain all page cuts and elapsed time if reducing the frame count.
        indices = [i for i, shot in enumerate(shots) if i % step == 0 or shot[0] != shots[i - 1][0]]
        durations = [times[j] - times[i] for i, j in zip(indices, indices[1:] + [len(shots)])]
        out = io.BytesIO()
        frames[0].save(out, 'WEBP', save_all=True, append_images=[frames[i] for i in indices[1:]],
                       quality=quality, duration=durations, loop=0, method=4)
        if out.tell() < 8_000_000:
            with Image.open(out) as result:
                if result.n_frames < 3 or result.size != (1200, 800):
                    raise RuntimeError('Invalid WebP preview')
                total = 0
                for i in range(result.n_frames):
                    result.seek(i)
                    result.load()
                    total += result.info['duration']
                if total != times[-1]:
                    raise RuntimeError('WebP did not preserve captured timing')
                info = dict(frames=result.n_frames, total_ms=total, home_ms=home_ms,
                            bytes=out.getbuffer().nbytes, quality=quality)
            (OUT / 'motion-preview.webp').write_bytes(out.getvalue())
            return info
    raise RuntimeError('WebP exceeds 8 MB')


def main():
    if not (ROOT / 'frontend' / 'dist' / 'index.html').is_file():
        raise RuntimeError('Missing prebuilt frontend/dist/index.html')
    OUT.mkdir(exist_ok=True)
    report = {'screens': {}, 'motion': {}, 'observatory': [], 'errors': []}
    try:
        with service() as url, sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report['chrome'] = browser.version
                page = browser.new_page(reduced_motion='no-preference', service_workers='block')
                shots = check(page, url, report)
            finally:
                browser.close()
        report['preview'] = encode(shots)
    except Exception as e:
        report['errors'].append(str(e))
        raise
    finally:
        (OUT / 'motion.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(report['motion'], report['preview'])
    if report['errors']:
        raise SystemExit('\n'.join(report['errors']))


if __name__ == '__main__':
    main()
