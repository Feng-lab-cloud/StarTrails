"""Check the live celestial motion and its reduced-motion fallback.

Run: python -X utf8 qa/task_glamour_check.py
Uses only a disposable database, synthetic records, and headless Chrome.
The screenshots freeze CSS animations at a chosen phase so the moving light
is visible in a still image; this never changes the product's settings.
"""
import json
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

from console_check import ROOT, service, seed, sign_in

OUT = ROOT / 'qa' / 'results-tasks-glow'
DECOR = ['task-twinkle', 'task-sheen', 'task-ring-glint', 'task-comet-fly', 'task-glint-twinkle']
SIZES = [(1440, 960), (390, 844)]

MOTION = """() => {
  const animations = document.getAnimations({subtree: true}).filter(a => a.animationName);
  const counts = {};
  for (const a of animations) counts[a.animationName] = (counts[a.animationName] || 0) + 1;
  return {
    counts,
    boxes: [...document.querySelectorAll('.task-box')].map(box => ({
      variant: box.className,
      decoration: box.querySelector('.task-constellation')?.getAttribute('aria-hidden') || null,
      glints: box.querySelectorAll('.task-glint').length,
      ring: box.querySelector('.task-constellation') ? getComputedStyle(box.querySelector('.task-constellation'), '::before').animationName : null,
      pointerEvents: box.querySelector('.task-constellation') ? getComputedStyle(box.querySelector('.task-constellation')).pointerEvents : null,
      title: box.querySelector('.task-title,.focus-title')?.textContent || box.textContent.trim().slice(0, 24),
    })),
  };
}"""

FREEZE = """() => {
  const phases = {'task-sheen': .76, 'task-comet-fly': .845, 'task-ring-glint': .30, 'task-glint-twinkle': .50, 'task-twinkle': .50};
  for (const a of document.getAnimations({subtree: true})) {
    const phase = phases[a.animationName];
    if (phase === undefined) continue;
    a.pause();
    a.currentTime = a.effect.getTiming().duration * phase;
  }
  return true;
}"""

REDUCED = """() => {
  const box = document.querySelector('.task-box--focus');
  const glint = box.querySelector('.task-glint--a');
  const comet = box.querySelector('.task-comet');
  const ring = box.querySelector('.task-constellation');
  return {
    decorativeAnimations: document.getAnimations({subtree: true}).filter(a => ['task-twinkle', 'task-sheen', 'task-ring-glint', 'task-comet-fly', 'task-glint-twinkle'].includes(a.animationName)).length,
    starOpacity: parseFloat(getComputedStyle(glint).opacity),
    cometOpacity: parseFloat(getComputedStyle(comet).opacity),
    sheenOpacity: parseFloat(getComputedStyle(box, '::after').opacity),
    ringAnimation: getComputedStyle(ring, '::before').animationName,
  };
}"""


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {'screens': {}, 'errors': [], 'chrome': ''}

    def check(ok, label, detail=None):
        if not ok:
            report['errors'].append(f'{label}: {detail}')

    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            report['chrome'] = browser.version
            ctx = browser.new_context(viewport={'width': 1440, 'height': 960}, service_workers='block')
            account = sign_in(ctx.request, url)
            page = ctx.new_page()
            page.set_default_timeout(12000)
            page.on('pageerror', lambda e: report['errors'].append('pageerror: ' + str(e)))
            page.on('console', lambda msg: report['errors'].append('console: ' + msg.text) if msg.type == 'error' else None)
            page.on('response', lambda r: report['errors'].append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
            ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

            def call(method, path, fields=None):
                return page.request.fetch(url + '/api' + path, method=method, data=fields, fail_on_status_code=True, max_redirects=0).json()

            def api(path, **fields):
                return call('POST' if fields else 'GET', path, fields or None)

            stats = call('GET', '/stats')
            today = date.fromisoformat(stats['now'][:10])
            seed(api, today)
            people = call('GET', '/people')['items']
            grades = call('GET', '/grades')['items']
            gid = grades[-1]['id']

            def rich(title, minutes, note, grade=False):
                return call('POST', '/events', dict(title=title, date=today.isoformat(), kind='task', planned_minutes=minutes, subject='化学', tags=['实验', '整理'], note=note, attendee_ids=[people[0]['id'], people[1]['id']], grade_id=gid if grade else None))

            rich('收集下周实验数据并核对各组员的记录', 25, '先核对原始记录，再整理到云端资料库。', grade=True)
            day_id = rich('订正实验报告里的两处计算', 15, '把错误原因写回复盘。', grade=True)['id']
            call('PATCH', '/events/' + day_id, dict(note='把老师批注的三条建议贴到笔记首页，并给下一次练习留一条可执行的提醒。'))

            for route, width, height in [('overview', 1440, 960), ('overview', 390, 844), ('calendar', 1440, 960)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.goto(url + '/#/' + route, wait_until='networkidle')
                page.locator('.task-box--focus' if route == 'overview' else '.day-panel .task-box').first.wait_for()
                if route == 'overview':
                    page.locator('.task-box--focus').scroll_into_view_if_needed()
                else:
                    page.locator('.day-panel').scroll_into_view_if_needed()
                info = page.evaluate(MOTION)
                key = f'{route}-{width}'
                report['screens'][key] = info
                for name in DECOR:
                    check(info['counts'].get(name, 0) > 0, key + ' running ' + name, info['counts'])
                for box in info['boxes']:
                    if box['decoration'] is None:
                        # The compact overdue button keeps the dust / sheen only.
                        continue
                    check(box['decoration'] == 'true' and box['glints'] == 5, key + ' decorative layer', box)
                    check(box['pointerEvents'] == 'none', key + ' decoration must not intercept input', box)
                    check(box['ring'] in ['task-ring-glint', 'none'], key + ' ring animation', box)
                page.evaluate(FREEZE)
                page.wait_for_timeout(180)
                measure = page.evaluate("""() => ({width: innerWidth, overflow: document.documentElement.scrollWidth - innerWidth,
                    glints: [...document.querySelectorAll('.task-glint')].every(el => el.getBoundingClientRect().width > 0)})""")
                check(measure['overflow'] <= 1, key + ' overflow while decorated', measure)
                check(measure['glints'], key + ' glint layout', measure)
                # Full page shows all cards; the phone view is positioned on its tasks.
                page.screenshot(path=OUT / f'{key}-glow.png', full_page=(width == 1440))
            ctx.close()

            rctx = browser.new_context(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce', service_workers='block')
            sign_in(rctx.request, url, account)
            rpage = rctx.new_page()
            rctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())
            rpage.goto(url + '/#/overview', wait_until='networkidle')
            rpage.locator('.task-box--focus').wait_for()
            report['reduced'] = rpage.evaluate(REDUCED)
            check(report['reduced']['decorativeAnimations'] == 0, 'reduced motion still animates task boxes', report['reduced'])
            check(report['reduced']['starOpacity'] > .8, 'static stars remain visible', report['reduced'])
            check(report['reduced']['cometOpacity'] == 0 and report['reduced']['sheenOpacity'] == 0, 'moving sheen hidden when reduced', report['reduced'])
            check(report['reduced']['ringAnimation'] == 'none', 'ring static when reduced', report['reduced'])
            rctx.close()
        finally:
            browser.close()
    report['ok'] = not report['errors']
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'ok': report['ok'], 'errors': report['errors'], 'motionCounts': {k: v['counts'] for k, v in report['screens'].items()}, 'reduced': report.get('reduced')}, ensure_ascii=False, indent=2))
    if not report['ok']:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
