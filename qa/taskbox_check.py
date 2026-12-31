"""Visual + interaction check for the starry task boxes (disposable data only).

Run: python -X utf8 qa/taskbox_check.py
Covers Today's agenda/focus state, an overdue item, Calendar plan cards,
synthetic notes/links, wide and phone layouts, and both completion entry points.
"""
import json
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

from console_check import ROOT, service, seed, sign_in

OUT = ROOT / 'qa' / 'results-tasks'
SIZES = [(1440, 960), (1280, 800), (390, 844), (360, 800)]

MEASURE = """() => {
  const isVisible = el => { const s=getComputedStyle(el), r=el.getBoundingClientRect(); return s.display!=='none' && s.visibility!=='hidden' && r.width>0 && r.height>0; };
  const rect = el => { if(!el) return null; const r=el.getBoundingClientRect(); return {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height),bottom:Math.round(r.bottom),right:Math.round(r.right)}; };
  const q = sel => document.querySelector(sel);
  const overflowNodes = [...document.querySelectorAll('.c-main *')].filter(el => isVisible(el) && el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflowX === 'visible').map(el => el.tagName+'.'+el.className).slice(0,12);
  const boxes = [...document.querySelectorAll('.task-box')].filter(isVisible);
  const controls = [...document.querySelectorAll('.task-tool')].filter(isVisible);
  const tooSmall = controls.filter(el => {const r=el.getBoundingClientRect(); return r.height < 27 || r.width < 24;}).map(el=>el.textContent.trim());
  return {
    width: innerWidth, viewportHeight: innerHeight,
    documentWidth: document.documentElement.scrollWidth,
    overflow: document.documentElement.scrollWidth - innerWidth,
    overflowNodes,
    boxes: boxes.length,
    streams: boxes.filter(el=>el.classList.contains('task-box--stream')).length,
    focus: q('.task-box--focus') ? {rect:rect(q('.task-box--focus')), title:q('.task-box--focus .focus-title')?.textContent, actions:[...q('.task-box--focus').querySelectorAll('button,a')].map(el=>el.textContent.trim()).filter(Boolean)} : null,
    overdue: [...document.querySelectorAll('.task-box--overdue')].filter(isVisible).map(el=>el.textContent.replace(/\\s+/g,' ').trim()),
    month: rect(q('.month-card')), day:rect(q('.day-panel')),
    dayScroll: q('.day-panel') ? {client:q('.day-panel').clientHeight,scroll:q('.day-panel').scrollHeight} : null,
    dayTitles: [...document.querySelectorAll('.day-panel .task-title')].map(el=>el.textContent),
    dayMeta: [...document.querySelectorAll('.day-panel .task-facts')].slice(0,2).map(el=>el.innerText),
    controls: controls.length,
    minControlHeight: controls.length ? Math.min(...controls.map(el=>el.getBoundingClientRect().height)) : null,
    tooSmall,
    tinyFonts: [...document.querySelectorAll('.c-main .task-box *')].filter(el=>isVisible(el) && el.children.length===0 && el.textContent.trim() && parseFloat(getComputedStyle(el).fontSize)<10).map(el=>el.textContent.trim()).slice(0,10),
  };
}"""


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {'layouts': {}, 'interactions': {}, 'errors': [], 'chrome': ''}

    def check(condition, label, detail=None):
        if not condition:
            report['errors'].append(f'{label}: {detail}')

    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            report['chrome'] = browser.version
            page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce', service_workers='block')
            sign_in(page.request, url)
            page.set_default_timeout(12000)
            page.on('pageerror', lambda e: report['errors'].append('pageerror: ' + str(e)))
            page.on('console', lambda msg: report['errors'].append('console: ' + msg.text) if msg.type == 'error' else None)
            page.on('response', lambda r: report['errors'].append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
            page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

            def call(method, path, fields=None):
                response = page.request.fetch(url + '/api' + path, method=method, data=fields, fail_on_status_code=True, max_redirects=0)
                return response.json()

            def api(path, **fields):
                return call('POST' if fields else 'GET', path, fields or None)

            stats = call('GET', '/stats')
            today = date.fromisoformat(stats['now'][:10])
            seed(api, today)
            people = call('GET', '/people')['items']
            grades = call('GET', '/grades')['items']
            gid = grades[-1]['id']
            overdue_title = '整理上周实验报告'
            overdue = call('POST', '/events', dict(title=overdue_title, date=(today - timedelta(days=1)).isoformat(), kind='task', planned_minutes=30, subject='化学', note='补上实验记录，并核对数据。'))
            overdue_id = overdue['id']

            def rich(title, minutes, note, grade=False):
                return call('POST', '/events', dict(title=title, date=today.isoformat(), kind='task', planned_minutes=minutes,
                                                     subject='化学', tags=['实验', '整理'], note=note,
                                                     attendee_ids=[people[0]['id'], people[1]['id']], grade_id=gid if grade else None))

            stream_id = rich('收集下周实验数据并核对各组员的记录', 25, '先核对原始记录，再整理到云端资料库。', grade=True)['id']
            day_id = rich('订正实验报告里的两处计算', 15, '把错误原因写回复盘。', grade=True)['id']
            bottom_note = '把老师批注的三条建议贴到笔记首页，并给下一次练习留一条可执行的提醒。'
            call('PATCH', '/events/' + day_id, dict(note=bottom_note))

            def measure(label, route, shot=True, full=False):
                page.wait_for_timeout(420)
                m = page.evaluate(MEASURE)
                report['layouts'][label] = {'route': route, **m}
                check(m['overflow'] <= 1, label + ' horizontal overflow', m['overflow'])
                check(not m['overflowNodes'], label + ' clipped text', m['overflowNodes'])
                check(not m['tooSmall'], label + ' tiny task controls', m['tooSmall'])
                check(not m['tinyFonts'], label + ' microscopic task text', m['tinyFonts'])
                if route == 'overview':
                    check(m['streams'] == 5, label + ' stream count', m['streams'])
                    check(m['focus'] and any('完成并记录' in action for action in m['focus']['actions']), label + ' focus completion action', m['focus'])
                    check(len(m['overdue']) == 1 and overdue_title in m['overdue'][0], label + ' overdue card', m['overdue'])
                if route == 'calendar':
                    check(len(m['dayTitles']) == 5, label + ' day cards', m['dayTitles'])
                    if m['width'] > 980 and m['day'] and m['month']:
                        check(abs(m['day']['bottom'] - m['month']['bottom']) <= 7, label + ' aligned calendar bottoms', {'month':m['month'],'day':m['day']})
                    if day_id in [el.get_attribute('data-task-id') for el in page.locator('.day-panel .task-box').all()]:
                        card = page.locator('.day-panel .task-box[data-task-id="' + day_id + '"]')
                        check(card.locator('.task-note').inner_text() == bottom_note, label + ' full note', card.locator('.task-note').inner_text())
                        check(card.locator('.task-ref--grade').count() == 1, label + ' grade link')
                        check(card.locator('.task-ref--file').count() == 0, label + ' unexpected file')
                        check(card.locator('.task-tool--primary').inner_text() == '完成并记时长', label + ' day primary label')
                        check(all(card.locator('.task-tool').all_inner_texts()[i] == t for i,t in enumerate(['完成并记时长','改期','编辑','删除'])), label + ' day tools', card.locator('.task-tool').all_inner_texts())
                if shot:
                    page.screenshot(path=OUT / (label + '.png'))
                    if full:
                        page.screenshot(path=OUT / (label + '-full.png'), full_page=True)

            page.goto(url + '/', wait_until='networkidle')
            page.locator('.task-box--focus').wait_for()
            for width, height in SIZES:
                page.set_viewport_size({'width': width, 'height': height})
                page.goto(url + '/#/overview', wait_until='networkidle')
                page.locator('.task-box--focus').wait_for()
                measure(f'overview-{width}x{height}', 'overview', full=width == 1440)
                if width <= 390:
                    page.locator('.task-panel').scroll_into_view_if_needed()
                    page.evaluate("window.scrollBy(0, -72)")
                    page.wait_for_timeout(250)
                    page.screenshot(path=OUT / f'overview-{width}x{height}-tasks.png')
                page.goto(url + '/#/calendar', wait_until='networkidle')
                page.locator('.day-panel .task-box').first.wait_for()
                measure(f'calendar-{width}x{height}', 'calendar', full=width == 1440)
                if width <= 390:
                    page.locator('.day-panel').scroll_into_view_if_needed()
                    page.evaluate("window.scrollBy(0, -72)")
                    page.wait_for_timeout(250)
                    page.screenshot(path=OUT / f'calendar-{width}x{height}-day.png')

            # Overdue star opens the right date and shows the same task card.
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.goto(url + '/#/overview', wait_until='networkidle')
            page.locator('.overdue-card .task-box--overdue').click()
            page.wait_for_timeout(450)
            report['interactions']['overdue_url'] = page.url
            report['interactions']['overdue_route_card'] = page.locator('.day-panel .task-title').all_inner_texts()
            check((today - timedelta(days=1)).isoformat() in page.url, 'overdue route date', page.url)
            check(overdue_title in report['interactions']['overdue_route_card'], 'overdue card reached', report['interactions']['overdue_route_card'])
            page.screenshot(path=OUT / 'overdue-target-day.png')

            # Finish the no-time task from Today (stream variant).
            page.goto(url + '/#/overview', wait_until='networkidle')
            row = page.locator(f'.task-panel .task-box[data-task-id="{stream_id}"]')
            check(row.locator('.task-clock-start').inner_text() == '待办', 'untimed clock')
            check(row.locator('.task-state').inner_text() == '待进行', 'untimed status')
            check(row.locator('.task-title').inner_text() == '收集下周实验数据并核对各组员的记录', 'untimed title')
            check(all(name in row.inner_text() for name in ['计划 25 分钟', '化学', '实验', '整理', '小岚', '小舟', '成绩']), 'rich facts', row.inner_text())
            row.locator('.task-tool--primary').click()
            dialog = page.locator('.modal[role=dialog]')
            dialog.wait_for()
            dialog.locator('input').first.fill('26')
            dialog.locator('textarea').fill('核对完成，已放入资料库。')
            dialog.get_by_role('button', name='完成并记录', exact=True).click()
            dialog.wait_for(state='hidden')
            page.wait_for_timeout(300)
            completed = call('GET', '/events/' + stream_id)
            report['interactions']['stream_completed'] = {k: completed.get(k) for k in ['id','status','actual_minutes','note']}
            check(completed['status'] == 'done' and completed['actual_minutes'] == 26 and '核对完成' in completed['note'], 'stream completion', completed)
            check('已完成' in row.inner_text() and row.locator('.task-tool--primary').count() == 0, 'stream reflects completion', row.inner_text())
            page.screenshot(path=OUT / 'overview-after-completion.png')

            # Finish the richer task from Calendar (day variant).
            page.goto(url + '/#/calendar', wait_until='networkidle')
            card = page.locator(f'.day-panel .task-box[data-task-id="{day_id}"]')
            card.locator('.task-tool--primary').click()
            dialog.wait_for()
            dialog.locator('input').first.fill('18')
            dialog.get_by_role('button', name='完成并记录', exact=True).click()
            dialog.wait_for(state='hidden')
            page.wait_for_timeout(300)
            completed = call('GET', '/events/' + day_id)
            report['interactions']['day_completed'] = {k: completed.get(k) for k in ['id','status','actual_minutes','note']}
            check(completed['status'] == 'done' and completed['actual_minutes'] == 18, 'day completion', completed)
            check('已完成' in card.inner_text() and '实际 18 分钟' in card.inner_text() and card.locator('.task-tool--primary').count() == 0, 'day reflects completion', card.inner_text())
            page.screenshot(path=OUT / 'calendar-after-completion.png')
        finally:
            browser.close()

    report['ok'] = not report['errors']
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'ok': report['ok'], 'errors': report['errors'], 'interactions': report['interactions'], 'layouts': {k: {'boxes': v['boxes'], 'overflow': v['overflow'], 'controls': v['controls'], 'minControlHeight': v['minControlHeight'], 'calendarBottomGap': (v['day']['bottom']-v['month']['bottom']) if v['day'] and v['month'] else None} for k,v in report['layouts'].items()}}, ensure_ascii=False, indent=2))
    if report['errors']:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
