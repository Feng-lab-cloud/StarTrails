"""Run python -B -X utf8 qa/task_surface_check.py [--before] against the local build."""
import argparse
import json
from datetime import date

from playwright.sync_api import sync_playwright

from console_check import ROOT, seed, service, sign_in


OUT = ROOT / 'qa' / 'results-task-surface'
SIZES = [(1440, 960), (390, 844)]
AGENDA = '.dashboard > .stack:first-child'
TITLE = '整理解析几何中的典型错题并核对每一道题的推导过程和易错步骤' + 'GeometryReview' * 5
TAG = 'AnalyticGeometry' * 7

# A card can clip its children while leaving the document's scrollWidth unchanged.
MEASURE = """root => {
  const errors = new Set(), cards = [], doc = document.documentElement;
  const overflow = doc.scrollWidth - innerWidth;
  if (overflow > 0) errors.add(`document overflow ${overflow}px`);
  if (root.scrollWidth > root.clientWidth + 1) errors.add('container overflow');
  for (const box of document.querySelectorAll('.task-box')) {
    const key = box.dataset.taskId || 'focus', b = box.getBoundingClientRect();
    const fail = what => errors.add(`${key} ${what}`);
    const outside = (r, p) => r.left < p.left-1 || r.right > p.right+1 ||
                              r.top < p.top-1 || r.bottom > p.bottom+1;
    if (b.left < -1 || b.right > innerWidth+1) fail('outside viewport width');
    for (const el of [box, ...box.querySelectorAll('*')]) {
      if (!(el instanceof HTMLElement) || !el.getClientRects().length) continue;
      const name = el.classList[0] || el.tagName;
      if (outside(el.getBoundingClientRect(), b)) fail(`${name} outside card`);
      if (el.clientWidth && el.scrollWidth > el.clientWidth+1)
        fail(`${name} overflow ${el.scrollWidth-el.clientWidth}px`);
      if (el.clientHeight && el.scrollHeight > el.clientHeight+1) fail(`${name} vertical overflow`);
    }
    const texts = [...box.querySelectorAll('.focus-title,.task-title,.task-tag')].map(el => {
      const range = document.createRange(); range.selectNodeContents(el);
      const lines = [...range.getClientRects()].filter(r=>r.width>0 && r.height>0);
      const bounds = el.parentElement.getBoundingClientRect();
      if (!lines.length || lines.some(r=>outside(r,b) || outside(r,bounds)))
        fail(`${el.classList[0]} text clipped`);
      return {text:el.textContent, lines:new Set(lines.map(r=>Math.round(r.top))).size};
    });
    cards.push({key, status:box.dataset.status, label:box.querySelector('.task-state')?.innerText,
      time:box.querySelector('.task-clock,.task-when,.focus-time strong')?.innerText,
      primary:!!box.querySelector('.task-tool--primary'), texts});
  }
  return {overflow, cards, errors:[...errors], height:root.clientHeight, contentHeight:root.scrollHeight};
}"""


def capture(page, root, path):
    # Only for the crop, remove overlaid bars and unroll the desktop day scroller.
    # All geometry checks above use the original viewport and unmodified styles.
    style = page.add_style_tag(content='''
        .c-topbar, .c-tabbar { visibility: hidden !important; }
        .calendar-layout .day-panel { height: auto !important; max-height: none !important; }
    ''')
    try:
        if root.evaluate('el => el.scrollHeight > el.clientHeight + 1'):
            raise RuntimeError(f'Incomplete crop: {path.name}')
        root.screenshot(path=path, animations='disabled')
    finally:
        style.evaluate('el => el.remove()')


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    results, errors = {}, []
    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            context = browser.new_context(reduced_motion='reduce', service_workers='block', device_scale_factor=2)
            sign_in(context.request, url)
            context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/')
                          and r.request.method == 'GET' else r.abort())

            def api(path, method=None, **fields):
                return context.request.fetch(url + '/api' + path, method=method or ('POST' if fields else 'GET'),
                                             data=fields or None, fail_on_status_code=True, max_redirects=0).json()

            def inspect(scene, width, height, route='overview'):
                name = f'{scene}-{width}'
                page = context.new_page()
                page.set_viewport_size({'width': width, 'height': height})
                page.on('pageerror', lambda e: errors.append(f'{name}: {e}'))
                page.on('console', lambda m: errors.append(f'{name}: {m.text}') if m.type == 'error' else None)
                page.on('response', lambda r: errors.append(f'{name}: {r.status} {r.url}') if r.status >= 400 else None)
                page.goto(url + '/#/' + route, wait_until='networkidle')
                home = route == 'overview'
                root = page.locator(AGENDA if home else '.day-panel')
                root.locator('.task-box--focus' if home else '.task-box--day').first.wait_for()
                page.evaluate('document.fonts.ready')
                m = results[name] = root.evaluate(MEASURE)
                cards = m['cards']
                if scene == 'empty':
                    if len(cards) != 1 or not root.locator('.focus-offer.begin .focus-cta').is_visible():
                        m['errors'].append('empty first action missing')
                    root = root.locator('.task-box--focus')
                elif scene.startswith('edge'):
                    for key, status, label in edge_cases:
                        match = next((c for c in cards if c['key'] == key), {})
                        if (match.get('status'), match.get('label'), match.get('primary')) != (status, label, status == 'planned'):
                            m['errors'].append(f'{key} wrong state or action')
                        if not any(t['text'].endswith(TITLE) and t['lines'] >= 2 for t in match.get('texts', [])):
                            m['errors'].append(f'{key} missing or unwrapped title')
                    for key in (['focus', task_id] if home else [task_id]):
                        c = next((c for c in cards if c['key'] == key), {})
                        if ('待办' if home and key != 'focus' else '随时') not in (c.get('time') or ''):
                            m['errors'].append(f'{key} missing untimed label')
                        for text in ((TITLE, TAG) if key == 'focus' else (TAG,)):
                            if not any(t['text'] == text and t['lines'] >= 2 for t in c.get('texts', [])):
                                m['errors'].append(f'{key} missing or unwrapped {text[:8]}')
                elif [c.get('status') for c in cards if c['key'] != 'focus'] != ['done', 'planned', 'planned']:
                    m['errors'].append('incomplete seeded agenda')
                errors.extend(f'{name}: {e}' for e in m['errors'])
                capture(page, root, out / f'{name}.png')
                page.close()

            today = date.fromisoformat(api('/stats')['now'][:10])
            for size in SIZES:
                inspect('empty', *size)
            seed(api, today)
            for size in SIZES:
                inspect('agenda', *size)
                inspect('day', *size, 'calendar')

            # Leave only the unclocked task pending so it is also the home focus.
            timed = [e for e in api('/events?date=' + today.isoformat())['items'] if e['status'] == 'planned']
            edge_cases = []
            for event, (state, label) in zip(timed, [('cancelled', '已取消'), ('missed', '未完成')], strict=True):
                api('/events/' + event['id'], method='PATCH', status=state, title=event['title'] + ' · ' + TITLE)
                edge_cases.append((event['id'], state, label))
            task_id = api('/events', date=today.isoformat(), kind='task', title=TITLE, tags=[TAG, '错题'])['id']
            edge_cases.append((task_id, 'planned', '待进行'))
            for size in SIZES:
                inspect('edge-agenda', *size)
                inspect('edge-day', *size, 'calendar')
        finally:
            browser.close()
    report = {'ok': not errors, 'scenes': results, 'errors': errors}
    (out / 'task-surface.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'{len(results)} scenes, {len(errors)} errors in {out}')
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', action='store_true', help='Save the comparison set separately')
    args = parser.parse_args()
    raise SystemExit(run(OUT / 'before' if args.before else OUT))
