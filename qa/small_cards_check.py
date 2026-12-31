"""Capture small dashboard and calendar cards. Run with --before for a baseline."""
import argparse
import calendar
import json
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

from console_check import ROOT, seed, service, sign_in
from task_surface_check import SIZES, capture


OUT = ROOT / 'qa' / 'results-small-cards'
HOME = [
    ('modules', '.c-modules', '.c-module', 4),
    ('metrics', '.today .metrics', '.stat', 4),
    ('timeline', '.task-panel', '.task-box--stream', 3),
    ('right', '.dashboard > .stack:last-child', ':scope > .card', 3),
]

LAYOUT = """(root, selector) => {
  const cards = [...root.querySelectorAll(selector)], errors = [];
  const rects = cards.map(el=>el.getBoundingClientRect()), outer = root.getBoundingClientRect();
  const overflow = document.documentElement.scrollWidth - innerWidth;
  const verticalExtra = cards.map(el => el.scrollHeight - el.clientHeight);
  if (overflow > 0) errors.push(`document overflow ${overflow}px`);
  if (root.scrollWidth > root.clientWidth + 1 || outer.left < -1 || outer.right > innerWidth+1)
    errors.push('panel overflow');
  for (const [i, box] of cards.entries()) {
    const r = rects[i];
    if (!r.width || !r.height || r.left < outer.left-1 || r.right > outer.right+1 ||
        r.top < outer.top-1 || r.bottom > outer.top+root.scrollHeight+1)
      errors.push(`card ${i+1} hidden or outside panel`);
    if (box.scrollWidth > box.clientWidth+1) errors.push(`card ${i+1} horizontal overflow`);
    // Text ink may extend past the numeric line box into the panel's padding.
    if (verticalExtra[i] > 1 && (getComputedStyle(box).overflowY !== 'visible' ||
        r.bottom + verticalExtra[i] > outer.top+root.scrollHeight+1))
      errors.push(`card ${i+1} vertical clipping or panel overrun`);
    if (rects.slice(0,i).some(p=>Math.min(r.right,p.right)>Math.max(r.left,p.left)+1 &&
                                Math.min(r.bottom,p.bottom)>Math.max(r.top,p.top)+1))
      errors.push(`card ${i+1} overlaps an earlier card`);
    for (const el of box.querySelectorAll('a, button, .task-title,.task-state,.chip,.c-module-label,.num,.d')) {
      const b = el.getBoundingClientRect();
      if (b.width && (b.left < r.left-1 || b.right > r.right+1 || b.top < r.top-1 || b.bottom > r.bottom+1))
        errors.push(`card ${i+1} has out-of-bounds ${el.className || el.tagName}`);
    }
  }
  return {overflow, verticalExtra, count:cards.length, columns:new Set(rects.map(r=>Math.round(r.left))).size,
    width:root.clientWidth, height:root.clientHeight, contentHeight:root.scrollHeight, errors};
}"""


def check_page(context, url, route, size, groups, out, report):
    w, h = size
    page = context.new_page()
    page.set_viewport_size({'width': w, 'height': h})
    errors = report['errors']

    def fail(message):
        errors.append(f'{route} {w}: {message}')

    page.on('pageerror', lambda exc: fail(str(exc)))
    page.on('console', lambda m: fail(m.text) if m.type == 'error' else None)
    page.on('response', lambda r: fail(f'{r.status} {r.url}') if r.status >= 400 else None)
    page.goto(url + '/#/' + route, wait_until='networkidle')
    page.locator('.task-box--stream' if route == 'overview' else '.day-panel .task-box').first.wait_for()
    page.evaluate('document.fonts.ready')
    report['assets'] = page.evaluate("""() => [...document.querySelectorAll('script[src],link[rel=stylesheet]')]
        .map(el=>new URL(el.src || el.href).pathname)""")
    if route == 'overview':
        links = page.locator('.c-module').evaluate_all("els => els.map(el => el.getAttribute('href'))")
        if links != ['#/grades', '#/files', '#/people', '#/calendar']:
            fail(f'bad module links {links}')
        if page.locator('.task-box--overdue').count() != 1:
            fail('missing overdue task')
    else:
        selected = page.locator('.cal-cell[aria-current=date][aria-pressed=true]')
        if selected.count() != 1 or selected.get_attribute('aria-label') != report['date']:
            fail('wrong selected date')
    for name, selector, item, count in groups:
        root = page.locator(selector)
        key = f'{name}-{w}'
        m = report['scenes'][key] = root.evaluate(LAYOUT, item)
        if m['count'] != count:
            m['errors'].append(f"expected {count} cards, found {m['count']}")
        if name == 'month' and m['columns'] != 7:
            m['errors'].append('month grid needs seven columns')
        errors.extend(f'{key}: {error}' for error in m['errors'])
        capture(page, root, out / f'{key}.png')
    page.close()


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    report = {'scenes': {}, 'errors': []}
    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            context = browser.new_context(reduced_motion='reduce', service_workers='block', device_scale_factor=2)
            sign_in(context.request, url)
            context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/')
                          and r.request.method == 'GET' else r.abort())

            def api(path, **fields):
                return context.request.fetch(url + '/api' + path, method='POST' if fields else 'GET',
                                             data=fields or None, fail_on_status_code=True, max_redirects=0).json()

            report['date'] = api('/stats')['now'][:10]
            today = date.fromisoformat(report['date'])
            seed(api, today)
            api('/events', title='整理上周实验报告', kind='task', date=(today - timedelta(days=1)).isoformat())
            month_days = calendar.monthrange(today.year, today.month)[1]
            calendar_groups = [('month', '.month-card', 'button.cal-cell', month_days),
                               ('day', '.day-panel', '.task-box--day', 3)]
            for size in SIZES:
                check_page(context, url, 'overview', size, HOME, out, report)
                check_page(context, url, 'calendar', size, calendar_groups, out, report)
        finally:
            browser.close()
    report['ok'] = not report['errors']
    (out / 'small-cards.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{len(report['scenes'])} scenes in {out}, {report['assets']}, errors={report['errors']}")
    return int(not report['ok'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', action='store_true')
    args = parser.parse_args()
    raise SystemExit(run(OUT / 'before' if args.before else OUT))
