"""Exercise the built sidebar in an isolated Chrome profile and temporary data store."""
import json
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

from console_check import seed, service, sign_in


OUT = Path(__file__).resolve().parent / 'results-sidebar'
DESKTOP = {'width': 1440, 'height': 960}
HANDLE = '.c-sidebar-resizer'
TOGGLE = '.c-sidebar-toggle'
MEASURE = """() => {
  const get = s => document.querySelector(s);
  const rect = s => get(s)?.getBoundingClientRect();
  const visible = s => {
    const r = rect(s);
    return !!(r && r.width && r.height && r.right > 0 && r.left < innerWidth &&
      r.bottom > 0 && r.top < innerHeight && getComputedStyle(get(s)).visibility !== 'hidden');
  };
  const side = rect('.c-sidebar'), handle = get('.c-sidebar-resizer');
  const overflow = [...document.querySelectorAll(
    'html,body,.c-workspace,.c-topbar,.c-main,.c-sidebar,.c-sections,.c-nav-item,.c-tabbar')]
    .filter(e => e.clientWidth && e.scrollWidth > e.clientWidth + 1)
    .map(e => [e.className || e.tagName, e.scrollWidth - e.clientWidth]);
  const main = rect('.c-main');
  const outside = [...document.querySelectorAll('.c-main *')].filter(e => {
    if (!e.clientWidth || !e.clientHeight || !(e instanceof HTMLElement)) return false;
    let r = e.getBoundingClientRect();
    for (let p = e.parentElement; p && !p.matches('.c-main'); p = p.parentElement) {
      if (getComputedStyle(p).overflowX !== 'visible') return false;
    }
    return r.left < main.left - 1 || r.right > main.right + 1;
  }).map(e => [e.className || e.tagName, e.getBoundingClientRect().x, e.clientWidth]).slice(0,10);
  return {
    width:innerWidth, height:innerHeight, route:get('.console').dataset.page,
    side:side.width, left:side.left, inView:visible('.c-sidebar'), overflow, outside,
    content:['.c-workspace','.c-topbar','.c-main'].map(s => [rect(s).x,rect(s).right]),
    drawer:visible('.c-drawer-scrim'), menu:visible('.c-menu-btn'), tabs:visible('.c-tabbar'),
    toggle:visible('.c-sidebar-toggle'), resize:visible('.c-sidebar-resizer'),
    min:Number(handle?.getAttribute('aria-valuemin')), max:Number(handle?.getAttribute('aria-valuemax')),
    now:Number(handle?.getAttribute('aria-valuenow')), links:document.querySelectorAll('.c-sidebar .c-nav-item').length,
    active:document.querySelectorAll('.c-sidebar .c-nav-item[aria-current=page]').length
  };
}"""


def exercise(page, url, report):
    sign_in(page.request, url)
    page.set_default_timeout(8000)
    errors = report['errors']
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
    page.on('response', lambda r: errors.append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
    page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

    def api(path, **fields):
        return page.request.fetch(url + '/api' + path, method='POST' if fields else 'GET', data=fields or None,
                                  fail_on_status_code=True, max_redirects=0).json()

    def check(label, expected=None, *, drawer=False, shot=False):
        page.locator('.console .c-workspace').wait_for()
        page.mouse.move(0, 0)
        page.wait_for_timeout(360)  # Allow the drawer and workspace transitions to settle.
        m = page.evaluate(MEASURE)
        report['states'][label] = m
        if shot:
            page.screenshot(path=OUT / f'{label}.png')

        def require(ok, reason):
            if not ok:
                errors.append(f'{label}: {reason}')

        mobile = m['width'] <= 980
        start = 0 if mobile else m['side']
        require(not m['overflow'], f"horizontal overflow {m['overflow']}")
        require(not m['outside'], f"content outside main {m['outside']}")
        require(all(abs(x - start) <= 1 and abs(right - m['width']) <= 1 for x, right in m['content']),
                f"workspace does not follow sidebar {m['content']}")
        require(m['menu'] == mobile and m['tabs'] == mobile, 'wrong mobile navigation visibility')
        require(m['drawer'] == drawer and m['inView'] == (drawer or not mobile), 'sidebar or scrim out of sync')
        if m['inView']:
            require(abs(m['left']) <= 1 and m['links'] == 10 and m['active'] == 1, 'missing or displaced navigation')
        if mobile:
            require(not m['toggle'] and not m['resize'], 'desktop controls on mobile')
            if drawer:
                require(72 < m['side'] < m['width'], 'drawer not expanded')
                page.locator('.c-drawer-close').click(trial=True)
        else:
            if expected is not None:
                require(abs(m['side'] - expected) <= 1, f"sidebar {m['side']} expected {expected}")
            collapsed = expected == 72
            name = '展开侧边栏' if collapsed else '收起侧边栏'
            require(m['toggle'] and page.get_by_role('button', name=name, exact=True, expanded=not collapsed).count() == 1,
                    f'missing {name} or stale aria-expanded')
            if not collapsed:
                require(m['resize'] and m['min'] == 192 and 192 <= m['side'] <= m['max'] <= 360 and
                        abs(m['now'] - m['side']) <= 1, 'invalid separator range or value')
            else:
                require(page.locator('.c-sidebar').get_by_role('link', name='学习成绩').count() == 1,
                        'icon-only link lacks accessible name')
        return m['side']

    def navigate(route):
        page.locator(f'.c-sidebar .c-nav-item[href="#/{route}"]').click()
        page.locator(f'.console[data-page="{route}"]').wait_for()
        page.locator({'overview': '.timeline-item', 'grades': '.trend-svg', 'calendar': '.cal-grid'}[route]).first.wait_for()

    def drag(dx, expected):
        rect = handle.bounding_box()
        x, y = rect['x'] + rect['width'] / 2, rect['y'] + rect['height'] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        try:
            page.mouse.move(x + dx, y + 35, steps=8)
            page.wait_for_function('w => Math.abs(document.querySelector(".c-workspace").getBoundingClientRect().x - w) <= 1', arg=expected)
        finally:
            page.mouse.up()

    seed(api, date.fromisoformat(api('/stats')['now'][:10]))
    page.goto(url + '/#/overview', wait_until='networkidle')
    report['assets'] = page.evaluate("""() => [...document.querySelectorAll('script[src],link[rel=stylesheet]')]
          .map(el => new URL(el.src || el.href).pathname)""")
    print('Isolated assets', report['assets'], flush=True)
    page.locator('.timeline-item').first.wait_for()
    handle, toggle = page.locator(HANDLE), page.locator(TOGGLE)
    check('expanded', 236, shot=True)
    page.locator(HANDLE + '[role="separator"][aria-orientation="vertical"]').wait_for()
    if handle.evaluate('el => el.tabIndex') < 0:
        errors.append('separator is outside keyboard tab order')
    drag(80, 316)
    check('dragged', 316)
    page.reload(wait_until='networkidle')
    check('drag-reload', 316)
    navigate('grades')
    check('grades', 316)
    navigate('overview')
    toggle.click()
    check('collapsed', 72, shot=True)
    page.reload(wait_until='networkidle')
    check('collapsed-reload', 72)
    navigate('grades')
    check('collapsed-grades', 72)
    navigate('overview')
    page.set_viewport_size({'width': 980, 'height': 760})
    check('compact-980')
    page.locator('.c-menu-btn').click()
    check('drawer-980', drawer=True, shot=True)
    page.set_viewport_size({'width': 981, 'height': 760})
    check('collapsed-981', 72)
    page.set_viewport_size(DESKTOP)
    toggle.press('Enter')
    check('restored', 316)

    handle.press('ArrowLeft')
    if check('arrow-left') >= 316:
        errors.append('ArrowLeft did not shrink sidebar')
    handle.press('ArrowRight')
    check('arrow-right', 316)
    handle.press('Home')
    check('minimum', 192, shot=True)
    drag(-120, 192)
    check('min-clamp', 192)
    handle.press('End')
    check('wide', 360, shot=True)
    drag(140, 360)
    check('max-clamp', 360)
    for vw in (981, 1121, 1440):
        page.set_viewport_size({'width': vw, 'height': 840})
        limit = min(360, vw - 760)
        check(f'overview-{vw}', limit, shot=True)
        for route in ('calendar', 'grades'):
            navigate(route)
            check(f'{route}-{vw}', limit, shot=True)
        navigate('overview')
    page.set_viewport_size(DESKTOP)
    check('desktop-return', 360)
    handle.dblclick()
    check('reset', 236)
    page.reload(wait_until='networkidle')
    check('reset-reload', 236)

    page.set_viewport_size({'width': 1280, 'height': 360})
    links = page.locator('.c-sidebar .c-nav-item')
    for label, width in [('short', 236), ('short-collapsed', 72)]:
        check(label, width)
        links.last.focus()
        links.last.click(trial=True)
        page.screenshot(path=OUT / f'{label}.png')
        links.first.click(trial=True)
        toggle.click()

    for width in (390, 360):
        page.set_viewport_size({'width': width, 'height': 844 if width == 390 else 800})
        check(f'phone-{width}', shot=True)
        page.locator('.c-menu-btn').tap()
        check('mobile' if width == 390 else 'mobile-360', drawer=True, shot=True)
        page.locator('.c-drawer-close').tap()
        check(f'closed-{width}')
        page.locator('.c-tabbar button').tap()
        navigate('grades')
        check(f'phone-grades-{width}')
        page.locator('.c-tabbar a[href="#/overview"]').click()
        page.locator('.timeline-item').first.wait_for()
    page.set_viewport_size(DESKTOP)
    check('after-mobile', 236)


def run():
    OUT.mkdir(exist_ok=True)
    report = {'states': {}, 'errors': [], 'ok': False}
    try:
        with service() as url, sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report['chrome'] = browser.version
                exercise(browser.new_page(viewport=DESKTOP, has_touch=True, service_workers='block'), url, report)
            finally:
                browser.close()
        report['ok'] = not report['errors']
    finally:
        (OUT / 'sidebar.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"{len(report['states'])} sidebar states in {OUT}, errors={report['errors']}")
    if not report['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
