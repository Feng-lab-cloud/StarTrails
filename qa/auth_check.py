"""Headless access-screen checks against a disposable local store.

Run `python -B -X utf8 qa/auth_check.py` against the regular build. For a
pre-release, build with `npm --prefix frontend run build -- --outDir
../qa/results-auth/dist` and pass --staged. Never takes a live service URL.
"""
import argparse
import json
import secrets
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from console_check import seed, service


OUT = Path(__file__).resolve().parent / 'results-auth'
SIZES = [(1440, 960), (1280, 720), (390, 844), (360, 800), (320, 568), (844, 390)]
FORM = '.access-form'
SUBMIT = FORM + ' button[type=submit]'
LOGOUT = 'button[aria-label="退出登录"]'
USER = '星轨演示'


def require(value, message):
    if not value:
        raise AssertionError(message)


def measure(page, label, report):
    layout = page.evaluate("""() => {
      const form = document.querySelector('.access-form');
      const outside = [...form.querySelectorAll('input,button,label,h1,p')].filter(el => {
        const r = el.getBoundingClientRect();
        return r.width && (r.left < -1 || r.right > innerWidth + 1);
      }).map(el => el.name || el.className || el.tagName);
      return {width:innerWidth, height:innerHeight, outside,
        overflow:Math.max(document.documentElement.scrollWidth - innerWidth,
          document.body.scrollWidth - innerWidth, form.scrollWidth - form.clientWidth),
        submitBottom:Math.round(form.querySelector('button[type=submit]').getBoundingClientRect().bottom)};
    }""")
    report['layouts'][label] = layout
    page.screenshot(path=OUT / (label + '.png'))
    if layout['outside'] or layout['overflow'] > 1:
        report['errors'].append(f'{label}: horizontal overflow {layout}')
    page.locator(SUBMIT).click(trial=True)  # Also reachable on short screens.


def screens(page, name, report):
    page.wait_for_function('() => document.querySelector(".access-planet img")?.naturalWidth > 0')
    page.evaluate('() => document.fonts.ready')
    for w, h in SIZES:
        page.set_viewport_size({'width': w, 'height': h})
        page.evaluate('window.scrollTo({top:0,behavior:"instant"}); document.activeElement.blur()')
        page.mouse.move(0, 0)
        page.wait_for_timeout(650 if w == 1440 else 320)
        measure(page, f'{name}-{w}', report)
    page.set_viewport_size({'width': 1440, 'height': 960})
    page.evaluate('window.scrollTo({top:0,behavior:"instant"})')
    print(name, 'screens saved', flush=True)


def motion(page, name, report):
    def probe(label, moving):
        page.wait_for_timeout(400)
        state = page.evaluate("""async () => {
          const items = document.getAnimations().filter(a => a.playState==='running' &&
            a.effect.getTiming().iterations === Infinity);
          const before = items.map(a => a.currentTime);
          await new Promise(resolve => setTimeout(resolve, 180));
          const running = items.filter((a,i) => a.currentTime > before[i]);
          return {count:running.length, names:[...new Set(running.map(a => a.animationName))]};
        }""")
        page.mouse.move(50, 120)
        page.wait_for_timeout(350)
        # Exclude the form's native text controls. Keep all sky and planet effects on the left.
        clip = {'x': 0, 'y': 0, 'width': int(page.locator('.access-panel').bounding_box()['x']), 'height': 960}
        first = Image.open(BytesIO(page.screenshot(clip=clip))).convert('RGB')
        page.mouse.move(750, 780)  # Keep both points off the form and interactive buttons.
        page.wait_for_timeout(360)
        second = Image.open(BytesIO(page.screenshot(clip=clip))).convert('RGB')
        state['changedBounds'] = ImageChops.difference(first, second).getbbox()
        state['pixelsChanged'] = state['changedBounds'] is not None
        report['motion'][f'{name}-{label}'] = state
        if bool(state['count']) != moving or state['pixelsChanged'] != moving:
            report['errors'].append(f'{name}-{label}: expected motion={moving}, got {state}')

    probe('normal', True)
    page.get_by_role('button', name='暂停动效').click()
    probe('paused', False)
    page.get_by_role('button', name='恢复动效').click()
    page.emulate_media(reduced_motion='reduce')
    probe('reduced', False)
    page.emulate_media(reduced_motion='no-preference')
    probe('restored', True)


def configure(context, url, report, staged, on_api):
    context.set_default_timeout(10000)
    # Detect even a short-lived console mount while the auth status is pending.
    context.add_init_script("""window.consoleWasMounted=false;
      new MutationObserver(records => {
        for (const rec of records) for (const el of rec.addedNodes) {
          if (el.matches?.('.console') || el.querySelector?.('.console')) window.consoleWasMounted=true;
        }
      }).observe(document,{childList:true,subtree:true});""")
    def route_request(route):
        req = route.request
        if not req.url.startswith(url + '/'):
            report['errors'].append('blocked external request')
            return route.abort()
        path = urlsplit(req.url).path
        if path.startswith('/api/'):
            if on_api(route, path):
                return
        elif staged and req.method == 'GET' and (path == '/' or path.startswith('/assets/')):
            # Keep the existing server's live frontend/dist untouched during staging.
            root = (OUT / 'dist').resolve()
            target = (root / (path.lstrip('/') or 'index.html')).resolve()
            require(target.is_relative_to(root) and target.is_file(), 'Missing staged asset ' + path)
            return route.fulfill(path=target)
        route.continue_()

    context.route('**/*', route_request)


def infall(page, report):
    points = page.locator('.access-infall > i')
    points.first.wait_for(state='attached')

    def sample_pair():
        return points.evaluate_all("""async nodes => {
          const r = document.querySelector('.access-beacon').getBoundingClientRect();
          const x = r.left + r.width/2, y = r.top + r.height/2;
          const sample = () => nodes.map(el => {
            const box = el.getBoundingClientRect(), style = getComputedStyle(el);
            return {distance: Math.hypot(box.left + box.width/2 - x, box.top + box.height/2 - y),
              transform:style.transform, opacity:style.opacity, visible:!!el.getClientRects().length,
              animation:style.animationName};
          });
          const before = sample(), t = performance.now();
          await new Promise(resolve => setTimeout(resolve, 170));
          return [before, sample(), Math.round(performance.now()-t)];
        }""")

    def compare(label):
        if label == 'active':
            page.screenshot(path=OUT / 'loading-infall-1.png')
        left, right, elapsed = sample_pair()
        if label == 'active':
            page.screenshot(path=OUT / 'loading-infall-2.png')
        require(len(left) == len(right) and len(left) > 0, 'Infall points disappeared')
        stats = {
            'total': len(left),
            'elapsedMs': elapsed,
            'inward': sum(a['distance'] - b['distance'] > .2 for a, b in zip(left, right)),
            'transformed': sum(a['transform'] != b['transform'] for a, b in zip(left, right)),
            'faded': sum(a['opacity'] != b['opacity'] for a, b in zip(left, right)),
            'visible': sum(a['visible'] for a in right),
            'animated': sum(a['animation'] != 'none' for a in right),
        }
        report.setdefault('infall', {})[label] = stats
        if label in ('active', 'resumed'):
            require(stats['inward'] > len(left)/2 and stats['transformed'] > len(left)/2
                    and stats['faded'] and stats['visible'], f'Expected converging points: {stats}')
        else:
            require(left == right, f'Unexpected point movement in {label}: {stats}')
            if label == 'reduced':
                require(not stats['visible'] and not stats['animated'], 'Points not suppressed by system preference')
            else:
                require(stats['visible'] and stats['animated'], 'Manual pause removed points')

    compare('active')
    page.get_by_role('button', name='暂停动效').click()
    page.wait_for_timeout(160)
    compare('paused')
    page.get_by_role('button', name='恢复动效').click()
    page.emulate_media(reduced_motion='reduce')
    page.wait_for_timeout(120)
    compare('reduced')
    page.emulate_media(reduced_motion='no-preference')
    page.wait_for_timeout(240)
    compare('resumed')


def loading(browser, url, report, staged, signed_session=None):
    # Only share the synthetic test profile in memory. This check never posts credentials.
    context = browser.new_context(viewport={'width': 1440, 'height': 960}, service_workers='block',
                                  storage_state=signed_session)
    waiting = []
    unexpected = []
    released = False

    def intercept(route, path):
        if released or path == '/api/health':
            return False
        if path == '/api/auth/status':
            waiting.append(route)  # Release from the main Playwright thread after capturing both sizes.
        else:
            unexpected.append(path)
            route.abort()
        return True

    def still_locked():
        require(waiting, 'Expected a pending status request')
        require(not unexpected, f'Unexpected requests during loading: {unexpected}')
        require(not console_chunks, 'Console code loaded before session verification')
        require(not page.evaluate('window.consoleWasMounted') and not page.locator('.console,.access-form').count(),
                'Private UI or form mounted while awaiting status')

    try:
        configure(context, url, report, staged, intercept)
        page = context.new_page()
        console_chunks = []
        page.on('request', lambda req: console_chunks.append(urlsplit(req.url).path)
                if req.url.startswith(url + '/assets/App-') and req.resource_type == 'script' else None)
        page.on('pageerror', lambda e: report['errors'].append(f'loading: {e}'))
        page.goto(url + '/#/calendar', wait_until='domcontentloaded')
        panel = page.locator('.access-loading')
        panel.wait_for()
        panel.get_by_role('progressbar').wait_for()
        require('正在接入星轨' in panel.inner_text() and '请稍后' in panel.inner_text(), 'Missing loading message')
        if not signed_session:
            for width, height in [(1440, 960), (390, 844)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.wait_for_timeout(720)
                still_locked()
                page.screenshot(path=OUT / f'loading-{width}.png')
                require(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Loading screen overflow')
                if width == 390:
                    points = page.locator('.access-infall > i')
                    require(points.evaluate_all('els => els.length && els.every((el, i) => (getComputedStyle(el).display === "none") === ((i+1)%3===0))'),
                            'Unexpected phone star density')
            report['checks'].append('loading blocks console and business data')
            print('loading screens saved', flush=True)
            for route in waiting:
                route.abort('internetdisconnected')
            page.get_by_role('alert').wait_for()
            still_locked()
            waiting.clear()
            page.get_by_role('button', name='重试').click()
            panel.wait_for()
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.wait_for_timeout(320)
            still_locked()
            infall(page, report)
        else:
            page.wait_for_timeout(450)
            still_locked()
        released = True
        for route in waiting:
            route.continue_()
        if signed_session:
            page.locator('.console[data-page=calendar] .cal-grid').wait_for()
            require(console_chunks, 'Missing dynamically imported console chunk')
            report['consoleChunksAfterAuth'] = console_chunks
            report['checks'].append('verified session opens console after loading')
        else:
            page.locator(FORM + ' [name=confirm]').wait_for()
            require(not console_chunks, 'Registration fetched the console bundle')
            require(not page.evaluate('window.consoleWasMounted'), 'Console flashed on retry')
            report['checks'].append('disconnection retry returns to registration')
        panel.wait_for(state='detached')
    finally:
        context.close()


def exercise(context, url, report, staged):
    password = 'Demo-' + secrets.token_urlsafe(18)
    early = []
    authenticated = False

    def track_api(route, path):
        if not authenticated and not path.startswith('/api/auth/') and path != '/api/health':
            early.append(path)

    def on_response(response):
        nonlocal authenticated
        path = urlsplit(response.url).path
        if path == '/api/auth/login' and response.ok:
            authenticated = True
        elif path == '/api/auth/logout' and response.ok:
            authenticated = False
        if response.status >= 400 and (path, response.status) != ('/api/auth/login', 401):
            report['errors'].append(f'HTTP {response.status} {path}')

    def on_console(message):
        # Chrome logs the deliberate invalid-password response as a resource error.
        if message.type == 'error' and not ('401' in message.text and
                urlsplit(message.location.get('url', '')).path == '/api/auth/login'):
            report['errors'].append('console: ' + message.text.replace(password, '[redacted]')[:160])

    configure(context, url, report, staged, track_api)
    context.on('response', on_response)
    context.on('console', on_console)
    context.on('weberror', lambda err: report['errors'].append('page error: ' + str(err.error).replace(password, '[redacted]')[:160]))

    def api(path, **fields):
        return context.request.fetch(url + '/api' + path, method='POST' if fields else 'GET', data=fields or None,
                                     fail_on_status_code=True, max_redirects=0).json()

    def status(label, registered, signed_in):
        session = api('/auth/status')
        require(session['registered'] is registered and session['authenticated'] is signed_in, label)
        if signed_in:
            require(session['username'] == USER and session['expires_at'] > 0, 'Incomplete session')
        else:
            require('username' not in session and 'expires_at' not in session, 'Session metadata disclosed')
        result = context.request.get(url + '/api/stats', max_redirects=0)
        require(result.status == (200 if signed_in else 401), f'{label}: unexpected stats status {result.status}')
        report['checks'].append(label)

    def locked(tab, register=False, fresh=False):
        tab.locator(FORM).wait_for()
        tab.locator('[name=confirm]').wait_for(state='visible' if register else 'detached')
        require(tab.locator('.console,.c-sidebar,.c-workspace').count() == 0, 'Protected UI still mounted')
        if fresh:
            require(not tab.evaluate('window.consoleWasMounted'), 'Console flashed before login')

    page = context.new_page()
    page.goto(url + '/#/calendar', wait_until='networkidle')
    report['assets'] = page.evaluate("""() => [...document.querySelectorAll('script[src],link[rel=stylesheet],.access-planet img')]
        .map(el => new URL(el.src || el.href).pathname)""")
    print('QA assets', report['assets'], flush=True)
    locked(page, register=True, fresh=True)
    status('initial deep link locked', False, False)
    screens(page, 'register', report)
    motion(page, 'register', report)

    username = page.locator(FORM + ' [name=username]')
    secret = page.locator(FORM + ' [name=password]')
    confirmation = page.locator(FORM + ' [name=confirm]')
    submit = page.locator(SUBMIT)
    alert = page.locator(FORM + ' [role=alert]')
    username.fill(USER)
    secret.fill(password)
    confirmation.fill(password + 'x')
    submit.click()
    alert.wait_for()
    status('confirmation mismatch rejected', False, False)
    confirmation.fill(password)
    submit.click()
    locked(page, fresh=True)
    require(username.input_value() == USER and not secret.input_value(), 'Registration did not clear password')
    status('registered but still locked', True, False)
    page.reload(wait_until='networkidle')
    locked(page, fresh=True)
    screens(page, 'login', report)
    motion(page, 'login', report)
    username.fill(USER)
    secret.fill(password + 'x')
    with page.expect_response(url + '/api/auth/login') as invalid:
        submit.click()
    require(invalid.value.status == 401, 'Expected rejected login')
    alert.wait_for()
    locked(page, fresh=True)
    status('invalid password rejected', True, False)
    secret.fill(password)
    secret.press('Enter')
    page.locator('.console[data-page=calendar] .cal-grid').wait_for()
    status('login restores calendar', True, True)
    require(not early, f'Pre-auth API calls: {early}')
    seed(api, date.fromisoformat(api('/stats')['now'][:10]))
    page.locator('.c-sidebar .c-nav-item[href="#/overview"]').click()
    page.reload(wait_until='networkidle')
    page.locator('.timeline-item').first.wait_for()
    page.mouse.move(0, 0)
    page.wait_for_timeout(600)
    page.screenshot(path=OUT / 'console.png')
    require(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Console overflow')
    status('signed-in reload', True, True)
    loading(context.browser, url, report, staged, context.storage_state())
    second = context.new_page()
    second.goto(url + '/#/grades', wait_until='networkidle')
    second.locator('.trend-svg').first.wait_for()
    second.locator(LOGOUT).click()
    locked(second)
    locked(page)
    require(all(not urlsplit(tab.url).fragment for tab in (page, second)), 'Logout left a private deep link')
    status('logout locks both tabs', True, False)
    second.close()
    page.goto(url + '/#/grades')
    page.reload(wait_until='networkidle')
    locked(page, fresh=True)
    require(not early, f'Locked API calls: {early}')
    report['checks'].append('direct link locked after logout')
    page.set_viewport_size({'width': 390, 'height': 844})
    username.fill(USER)
    secret.fill(password)
    submit.click()
    page.locator('.trend-svg').first.wait_for()
    page.locator('.c-menu-btn').click()
    page.locator(LOGOUT).click()
    locked(page)
    status('phone login and drawer logout', True, False)


def run(staged):
    OUT.mkdir(exist_ok=True)
    if staged:
        require((OUT / 'dist/index.html').is_file(), 'Build the staged frontend first')
    report = {'staged': staged, 'checks': [], 'layouts': {}, 'motion': {}, 'errors': [], 'ok': False}
    try:
        with service() as url, sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report['chrome'] = browser.version
                loading(browser, url, report, staged)
                context = browser.new_context(viewport={'width': 1440, 'height': 960}, service_workers='block',
                                              reduced_motion='no-preference')
                exercise(context, url, report, staged)
                context.close()
            finally:
                browser.close()
        report['ok'] = not report['errors']
    finally:
        (OUT / 'auth.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"{len(report['checks'])} checks, {len(report['layouts'])} layouts, {len(report['motion'])} motion states",
              OUT, 'ok=', report['ok'], 'errors=', report['errors'])
    if not report['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true')
    run(parser.parse_args().staged)
