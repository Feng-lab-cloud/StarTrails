"""Check the production star map with `python -X utf8 qa/atlas_check.py`.

Use the temporary loopback server, mock vault, fixtures and WebP encoder from
motion_check. All browser contexts are fresh, headless and local-only.
"""
import io
import json
import math
import time
from datetime import date
from unittest.mock import patch

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

import motion_check as motion

OUT = motion.ROOT / 'qa' / 'results-atlas'
MAIN = '.atlas-panel main.page.atlas-content'
RECORD = '.atlas-node[data-record]'
READY = {
    'today': '.timeline-item', 'grades': '.trend-svg', 'calendar': 'button.cal-cell.sel',
    'people': '.graph-wrap', 'files': '[aria-label="资料搜索"]', 'reviews': '[aria-label="复盘类型"]',
    'ai': 'h1:has-text("AI")', 'mcp': 'h1:has-text("MCP")',
    'settings': '[aria-label="减少动效开关"]', 'search': '[aria-label="搜索关键词"]',
}


def require(value, reason):
    if not value:
        raise AssertionError(reason)


def fixtures(request, url, now):
    def api(path, **fields):
        return request.fetch(url + '/api' + path, method='POST' if fields else 'GET',
                             data=fields or None, fail_on_status_code=True, max_redirects=0).json()

    motion.seed(api, date.fromisoformat(now))
    api('/reviews/generate', kind='daily', period=now)
    request.post(url + '/api/sample/load', fail_on_status_code=True, max_redirects=0)
    groups = {}
    for scope in ('real', 'sample'):
        groups[scope] = {r['id']: r for kind in ('events', 'grades', 'people', 'reviews')
                         for r in api(f'/{kind}?scope={scope}')['items']}
    require(not groups['real'].keys() & groups['sample'].keys(), 'Overlapping fixture IDs')
    # List endpoints can omit links. Get canonical links for the record-star path.
    for record in groups['real'].values():
        if record['id'].startswith('E-'):
            record['links'] = api('/events/' + record['id'])['links']
    for record in groups['real'].values():
        record['neighbors'] = set()
    for edge in api('/atlas?scope=real')['edges']:
        a, b = edge['source'], edge['target']
        groups['real'][a]['neighbors'].add(b)
        groups['real'][b]['neighbors'].add(a)
    return groups


LAYOUT = """() => {
  const all = s => [...document.querySelectorAll(s)];
  const nodes = all('.atlas a[data-star]');
  const hit = el => {
    const b = el.getBoundingClientRect();
    return b.width > 0 && b.height > 0 && el.contains(document.elementFromPoint(
      b.x + b.width/2, b.y + b.height/2));
  };
  const panel = document.querySelector('.atlas-panel');
  const box = panel?.getBoundingClientRect();
  const surfaces = [document.documentElement,document.body,...all('.atlas-panel,main.atlas-content,.modal')];
  return {
    atlas: all('.atlas').length, maps: all('.atlas-map').length, panels: all('.atlas-panel').length,
    lines: all('.atlas-lines g').length,
    main: all('main.page.atlas-content').length, dialogs: all('.modal-back').length,
    overflow: Math.max(0,...surfaces.map(el=>el.scrollWidth-el.clientWidth)),
    nodes: nodes.map(el=>el.dataset.star).sort(),
    blocked: panel ? [] : nodes.filter(el=>!hit(el)).map(el=>el.dataset.star),
    records: all('.atlas-node[data-record]').map(el=>el.dataset.record),
    visibleRecords: all('.atlas-node[data-record]').filter(hit).map(el=>el.dataset.record),
    returnButton: all('button[data-home]').some(hit),
    expandButton: all('button.atlas-expand').some(hit),
    panelClipped: !!box && (box.left < -1 || box.right > innerWidth+1 || box.top < -1 || box.bottom > innerHeight+1),
  };
}"""


def night_sky(page, report, key, png, *, immersive=False):
    state = page.evaluate("""immersive => {
      const root = document.querySelector(immersive ? '.observatory[open]' : '.atlas');
      const canvases = root.querySelectorAll('canvas.night-dust');
      const canvas = canvases[0];
      const scale = Math.min(devicePixelRatio, 2);
      const bounds = canvas?.getBoundingClientRect();
      const pixels = canvas?.getContext('2d')?.getImageData(0,0,canvas.width,canvas.height).data;
      let ink = 0;
      if (pixels) for (let i=3;i<pixels.length;i+=4) if (pixels[i]) ink++;
      return {
        size: [canvas?.width,canvas?.height], ink,
        fullSize: canvases.length===1 && bounds.x===0 && bounds.y===0 &&
          bounds.width===innerWidth && bounds.height===innerHeight &&
          canvas.width===Math.floor(innerWidth*scale) && canvas.height===Math.floor(innerHeight*scale),
        lights: [...root.querySelectorAll('a[data-star] .star-light')].filter(el=>
          el.checkVisibility({opacityProperty:true,visibilityProperty:true}) && el.offsetWidth>0).length,
        localDust: root.querySelectorAll('canvas.local-dust').length,
        legacy: root.querySelectorAll('img,.orbital-scene,.planet-shell,.galaxy,.atlas-backdrop,canvas:not(.night-dust):not(.local-dust)').length,
        images: performance.getEntriesByType('resource').filter(e=>e.initiatorType==='img' ||
          /milky-way|planets|spiral|[.](png|webp|jpe?g)/i.test(e.name)).length,
      };
    }""", immersive)
    image = Image.open(io.BytesIO(png)).convert('RGB')
    r, g, b = image.split()
    black = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()[0]
    state['blackFraction'] = round(black / (image.width * image.height), 4)
    report['sky'][key] = state
    if (not state['fullSize'] or not state['ink'] or state['lights'] != (0 if immersive else len(READY))
            or state['localDust'] != (0 if immersive else 5)
            or state['legacy'] or state['images'] or state['blackFraction'] <= .5):
        report['errors'].append(f'Night sky {key}: {state}')
    print(key, state, flush=True)


def snapshot(page, report, name, *, panel=False, modal=False, overview=True):
    page.mouse.move(0, 0)
    page.evaluate('document.fonts.ready')
    page.wait_for_timeout(660)
    w, h = page.viewport_size['width'], page.viewport_size['height']
    key = f'{name}-{w}x{h}'
    layout = page.evaluate(LAYOUT)
    report['screens'][key] = layout
    expected = dict(atlas=1, maps=1, panels=int(panel), main=int(panel), dialogs=int(modal),
                    overflow=0, blocked=[])
    if not panel and overview:
        expected['nodes'] = sorted(READY)
    if not panel:
        expected['lines'] = 0
    if panel and not modal:
        expected.update(returnButton=True, expandButton=True, panelClipped=False)
    for k, v in expected.items():
        if layout[k] != v:
            report['errors'].append(f'{key}: {k}={layout[k]} expected {v}')
    # Settings includes the absolute temporary directory, potentially a username.
    png = page.screenshot(path=OUT / f'{key}.png', mask=[page.locator('main code')], mask_color='#233351')
    if not panel and overview:
        night_sky(page, report, key, png)
    return layout


def activate(page, target):
    if page.viewport_size['width'] < 600:
        target.tap()
    else:
        target.click()


def enter(page, route, *, sample=False):
    activate(page, page.locator(f'.atlas a[data-star="{route}"]'))
    page.wait_for_function('r => location.hash.split("?")[0] === "#/"+r', arg=route)
    ready = 'h2:has-text("虚构示例")' if sample and route == 'files' else READY[route]
    page.locator(MAIN).locator(ready).first.wait_for()


def home(page, *, esc=False):
    if esc:
        page.keyboard.press('Escape')
    else:
        activate(page, page.locator('button[data-home]:visible').first)
    page.locator('.atlas-panel').wait_for(state='detached')
    page.locator('.atlas a[data-star="today"]').wait_for()
    require(page.evaluate('window.qaMap === document.querySelector(".atlas")'), 'Atlas remounted')


def geometry(page):
    # Compare the distance between two actual nodes rather than a zoom indicator.
    page.wait_for_timeout(480)
    return page.evaluate("""() => {
        const center = key => {
            const b = document.querySelector(`.atlas a[data-star="${key}"]`).getBoundingClientRect();
            return [b.x+b.width/2,b.y+b.height/2];
        };
        const [x,y] = center('today');
        const radius = Math.max(...['grades','people','settings','mcp'].map(key=>{
          const [a,b] = center(key); return Math.hypot(a-x,b-y);
        }));
        return {x,y,radius};
    }""")


def empty_sky(page):
    return page.evaluate("""() => {
        const map = document.querySelector('.atlas-map');
        for (let y=innerHeight*.45;y<innerHeight*.8;y+=20)
          for(let x=innerWidth*.21;x<innerWidth*.72;x+=20) {
            const el = document.elementFromPoint(x,y);
            if (map.contains(el) && !el.closest('a,button,input,.atlas-node')) return [x,y];
          }
        throw Error('No empty sky for drag');
    }""")


def drag(page, x, y, *, pinch=False):
    if page.viewport_size['width'] >= 600:
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 68, y - 38, steps=10)
        page.mouse.up()
        return
    # Playwright's touchscreen only offers tap. Dispatch a drag inside headless Chrome.
    session = page.context.new_cdp_session(page)
    try:
        for i in range(11):
            points = [{'x': x + 6*i, 'y': y - 4*i}]
            if pinch:
                points = [{'id': j, 'x': x + sign*(35 + 4*i), 'y': y}
                          for j, sign in enumerate((-1, 1))]
            session.send('Input.dispatchTouchEvent', {
                'type': 'touchStart' if not i else 'touchMove',
                'touchPoints': points,
            })
        session.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    finally:
        session.detach()


def navigate_map(page, report):
    w = page.viewport_size['width']
    result = report['gestures'][str(w)] = {'start': geometry(page)}
    start = result['start']
    for direction in ('in', 'out'):
        activate(page, page.locator(f'[data-zoom="{direction}"]'))
        result[direction] = geometry(page)
    require(result['in']['radius'] > start['radius'] + 3 and
            result['out']['radius'] < result['in']['radius'] - 3, f'Zoom controls: {result}')
    # Use a genuinely unobstructed stretch of sky, away from controls and stars.
    x, y = empty_sky(page)
    page.mouse.move(x, y)
    page.mouse.wheel(0, -320)
    result['wheel'] = geometry(page)
    require(result['wheel']['radius'] > result['out']['radius'] + 3, f'Wheel zoom: {result}')
    drag(page, *empty_sky(page))
    result['drag'] = geometry(page)
    require(math.hypot(*(result['drag'][k] - result['wheel'][k] for k in ('x', 'y'))) > 14,
            f'Map did not move: {result}')
    if w < 600:
        drag(page, w/2, page.viewport_size['height']/2, pinch=True)
        result['pinch'] = geometry(page)
        require(result['pinch']['radius'] > result['drag']['radius'] + 20, f'Pinch: {result}')
    activate(page, page.locator('[data-reset]'))
    result['reset'] = geometry(page)
    require(all(abs(result['reset'][k] - start[k]) < 6 for k in start), f'Map reset: {result}')


# Resolve both endpoints from rendered SVG geometry, so a count alone cannot
# pass when lines connect unrelated records or a previous contact selection.
def direct_lines(page, report, label, source, limit, neighbors=None, contacts=None):
    pairs = page.evaluate("""contacts => {
        const nodes = [...document.querySelectorAll(contacts ? '.graph-wrap g[role=button] .node' :
          '.atlas-map a[data-record]')].map(el=>{
          const b = el.getBoundingClientRect();
          return {id:contacts ? contacts[el.closest('g[role=button]').getAttribute('aria-label')] : el.dataset.record,
                  x:b.x+b.width/2, y:b.y+b.height/2};
        });
        const selector = contacts ? '.graph-wrap g[data-relation]' : '.atlas-lines g';
        return [...document.querySelectorAll(selector)].map(group=>{
          const line = group.querySelector('path,line,polyline');
          if (!line || !line.getScreenCTM() || !line.getTotalLength()) return [null,null];
          const actual = [0,line.getTotalLength()].map(distance=>{
            const p = line.getPointAtLength(distance).matrixTransform(line.getScreenCTM());
            return nodes.find(n=>Math.hypot(n.x-p.x,n.y-p.y)<3)?.id || null;
          });
          const ids = [group.dataset.source,group.dataset.target];
          if (!ids.every(id=>id && actual.includes(id)) || ids[0]===ids[1])
            throw Error(`Connection ${ids} does not match SVG endpoints ${actual}`);
          return ids;
        });
    }""", contacts)
    report['quiet'][str(page.viewport_size['width'])][label] = pairs
    require(0 < len(pairs) <= limit, f'{label} expected 1–{limit} connections: {pairs}')
    for pair in pairs:
        require(None not in pair and pair.count(source) == 1, f'{label} not centered on {source}: {pairs}')
        if neighbors is not None:
            require(set(pair) - {source} <= neighbors, f'{label} unrelated records: {pair}')


def quiet_overview(page, report, real):
    width = page.viewport_size['width']
    state = report['quiet'][str(width)] = {}
    lines = page.locator('.atlas-lines g')
    page.mouse.move(0, 0)
    page.wait_for_timeout(400)
    require(not lines.count(), 'Overview connections visible at rest')
    if width < 600:
        return
    main = page.locator('a[data-star="calendar"]')
    for mode in ('hover', 'keyboard'):
        if mode == 'hover':
            main.hover()
        else:
            # Approach the star using a real Tab after moving off it.
            main.focus()
            page.keyboard.press('Shift+Tab')
            page.keyboard.press('Tab')
            require(main.evaluate('el=>document.activeElement===el'), 'Calendar did not receive keyboard focus')
        page.wait_for_timeout(300)
        lit = page.locator('.atlas-map .lit').evaluate_all('els=>els.map(e=>e.dataset.star || e.dataset.record)')
        state[mode] = dict(lights=lit, lines=lines.count())
        require(not lines.count() and 'calendar' in lit and any(r.startswith('E-') for r in lit)
                and all(r == 'calendar' or r.startswith('E-') for r in lit),
                f'Expected highlighted neighbors without lines on calendar {mode}: {state}')
        page.mouse.move(0, 0)
        main.blur()
    layout = page.evaluate(LAYOUT)
    visible = set(layout['records'])
    source = max(layout['visibleRecords'], key=lambda rid: (
        min(3, len(real[rid]['neighbors'] & visible)), rid.startswith('E-')))
    state['focus'] = source
    page.locator(f'{RECORD}[data-record="{source}"]').hover()
    page.wait_for_timeout(420)
    direct_lines(page, report, 'recordHover', source, 3, real[source]['neighbors'])
    page.screenshot(path=OUT / f"atlas-focus-{width}x{page.viewport_size['height']}.png")
    page.mouse.move(0, 0)
    page.wait_for_timeout(350)
    require(not lines.count(), 'Hover connections remained after moving off the record')


def record_jump(page, report, real):
    # Use a fixture relation, never just a plausible-looking hash or label.
    enter(page, 'calendar')
    page.locator(RECORD).first.wait_for()
    page.wait_for_timeout(660)
    layout = page.evaluate(LAYOUT)
    ids = layout['visibleRecords']
    edges = [(r, link['other_id']) for r in ids for link in real[r].get('links', [])
             if link['other_id'] in real]
    require(edges, f'No reachable linked star: {layout}')
    source = max(ids, key=lambda r: sum(current == r for current, _ in edges))
    star = page.locator(f'{RECORD}[data-record="{source}"]')
    star.hover()
    page.wait_for_timeout(420)
    size = f"{page.viewport_size['width']}x{page.viewport_size['height']}"
    page.screenshot(path=OUT / f'record-network-{size}.png')
    activate(page, star)
    main = page.locator(MAIN)
    main.get_by_text(f'编号 {source}', exact=True).wait_for()
    detail = snapshot(page, report, 'record-detail', panel=True)
    direct_lines(page, report, 'detail', source, 4, real[source]['neighbors'])
    linked = {other for current, other in edges if current == source}
    require(linked.intersection(detail['visibleRecords']), f'No reachable linked stars: {detail}')
    target = next(r for r in detail['visibleRecords'] if r in linked)
    main.locator(f'a[href="#/record?id={target}"]').first.wait_for()
    activate(page, page.locator(f'{RECORD}[data-record="{target}"]'))
    main.get_by_text(f'编号 {target}', exact=True).wait_for()
    page.mouse.move(0, 0)
    page.wait_for_timeout(800)
    direct_lines(page, report, 'linkedDetail', target, 4, real[target]['neighbors'])
    activate(page, main.locator(f'a[href="#/record?id={source}"]').first)
    main.get_by_text(f'编号 {source}', exact=True).wait_for()
    report['relations'][size] = dict(source=source, target=target, backlink=True)
    home(page, esc=True)
    activate(page, page.locator('[data-reset]'))
    page.wait_for_timeout(480)


def categories(page, report):
    results = report['categories'][str(page.viewport_size['width'])] = {}
    for key in ('grades', 'files', 'people', 'calendar', 'all'):
        activate(page, page.locator(f'button[data-category="{key}"]'))
        page.locator(f'button[data-category="{key}"][aria-pressed=true]').wait_for()
        if key == 'calendar':
            layout = snapshot(page, report, 'category-calendar', overview=False)
        else:
            page.wait_for_timeout(500)
            layout = page.evaluate(LAYOUT)
        active = set(layout['nodes']) & {'grades', 'files', 'people', 'calendar', 'reviews'}
        expected = {'calendar', 'reviews'} if key == 'calendar' else {key}
        if key == 'all':
            expected = set(READY)
            active = set(layout['nodes'])
        results[key] = sorted(active)
        require(not layout['lines'], f'Category {key} showed connections while idle')
        if active != expected or layout['blocked'] or layout['overflow']:
            report['errors'].append(f'Category {key}: {layout}')
        more = page.locator('.atlas-more')
        if key == 'calendar' and more.count():
            overlap = more.evaluate("""el => {
              const b = el.getBoundingClientRect();
              return [...document.querySelectorAll('.atlas-cluster .record-star span')].filter(s=>{
                const c = s.getBoundingClientRect();
                return b.left<c.right && c.left<b.right && b.top<c.bottom && c.top<b.bottom;
              }).map(s=>s.textContent);
            }""")
            if overlap:
                report['errors'].append(f"{page.viewport_size['width']} category button overlaps {overlap}")
            activate(page, more)
            require(set(page.evaluate(LAYOUT)['records']) != set(layout['records']), 'Same batch after click')


def scopes(page, report, groups):
    for scope, label in [('sample', '虚构示例'), ('real', '我的数据')]:
        activate(page, page.get_by_role('button', name=label, exact=True))
        page.wait_for_function('s => localStorage.getItem("startrail-scope")===s', arg=scope)
        layout = snapshot(page, report, f'atlas-{scope}')
        require(layout['records'] and set(layout['records']) <= groups[scope].keys(),
                f'{scope} has missing or foreign record stars')
        enter(page, 'today')
        page.wait_for_timeout(480)
        nodes = page.evaluate(LAYOUT)['records']
        require(set(nodes) <= groups[scope].keys(), f'{scope} leaked related records: {nodes}')
        text = page.locator(MAIN).inner_text()
        real, sample = '函数图像练习', '数学 函数专题复习'
        require((real in text) == (scope == 'real') and (sample in text) == (scope == 'sample'),
                f'{scope} leaked timeline records')
        counts = page.locator('.atlas-summary > div > a:first-child').evaluate_all(
            "links => Object.fromEntries(links.map(a=>[a.hash.slice(2), Number(a.querySelector('b').textContent)]))")
        expected = {key: sum(r[0] in letters for r in groups[scope]) for key, letters in
                    [('grades', 'G'), ('files', 'F'), ('people', 'P'), ('calendar', 'ER')]}
        require(counts == expected, f'Summary {scope}: {counts} != {expected}')
        report['summary'][scope] = counts
        home(page)
        if scope == 'sample':
            enter(page, 'files', sample=True)
            require(not page.locator(MAIN + ' input').count(), 'Exposed private file controls')
            home(page)


def observatory(page, report):
    activate(page, page.locator('[data-observe]'))
    dialog = page.locator('dialog.observatory[open]')
    dialog.wait_for()
    bounds = dialog.bounding_box()
    require(all(abs(bounds[k] - page.viewport_size[k]) < 1 for k in ('width', 'height')),
            f'Observatory out of bounds: {bounds}')
    motion.launch_shower(page)
    page.wait_for_timeout(420)
    key = f"{page.viewport_size['width']}x{page.viewport_size['height']}"
    png = page.screenshot(path=OUT / f'observatory-{key}.png')
    night_sky(page, report, 'observatory-' + key, png, immersive=True)
    if page.viewport_size['width'] < 600:
        page.locator('dialog.observatory button.observe').tap()
    else:
        page.keyboard.press('Escape')
    page.locator('dialog.observatory').wait_for(state='detached')
    require(not page.locator('.meteor-shower').count() and not page.evaluate(LAYOUT)['blocked'],
            'Observatory layers remained on the map')
    report['observatory'].append(key)


def expand(page, report):
    panel = page.locator('.atlas-panel')
    before = panel.bounding_box()
    activate(page, page.locator('.atlas-expand[aria-expanded=false]'))
    page.locator('.atlas-map[inert]').wait_for()
    snapshot(page, report, 'grades-wide', panel=True)
    enlarged = panel.bounding_box()
    require(not page.evaluate(LAYOUT)['panelClipped'], f'Enlarged panel out of bounds: {enlarged}')
    dimension = 'width' if page.viewport_size['width'] > 1000 else 'height'
    require(enlarged[dimension] > before[dimension] + 30, f'Panel was not enlarged: {enlarged}')
    activate(page, page.locator('.atlas-expand[aria-expanded=true]'))
    page.locator('.atlas-map:not([inert])').wait_for()
    page.wait_for_timeout(450)
    require(abs(before[dimension] - panel.bounding_box()[dimension]) < 1, 'Panel size not restored')


def motion_modes(page, report):
    def probe(name, system=False, app=False):
        page.mouse.move(0, 0)
        page.locator('.toast').first.wait_for(state='detached')
        page.wait_for_timeout(1000)
        state = page.evaluate("""() => ({
          system: matchMedia('(prefers-reduced-motion: reduce)').matches,
          app: document.documentElement.dataset.reduce,
          running: document.getAnimations().filter(a=>a.playState==='running' &&
            a.playbackRate!==0 && a.effect.getTiming().duration>1).length
        })""")
        first = Image.open(io.BytesIO(page.screenshot())).convert('RGB')
        page.wait_for_timeout(480)
        diff = ImageChops.difference(first, Image.open(io.BytesIO(page.screenshot())).convert('RGB'))
        state['pixels'] = sum(diff.convert('L').histogram()[4:])
        report['motion'][name] = state
        stopped = system or app
        if (state['system'] != system or state['app'] != str(int(app)) or
                (stopped and (state['running'] or state['pixels'])) or
                (not stopped and state['pixels'] < 50)):
            report['errors'].append(f'Motion {name}: {state}')
        if stopped:
            activate(page, page.locator('[data-observe]'))
            page.locator('dialog.observatory[open] .night-dust').wait_for()
            page.mouse.click(520, 340)
            page.wait_for_timeout(150)
            require(not page.locator('.meteor-shower').count(), f'Meteor rain during {name}')
            before = page.screenshot()
            page.wait_for_timeout(480)
            require(page.screenshot() == before, f'Observatory still moving during {name}')
            page.keyboard.press('Escape')
            page.locator('dialog.observatory').wait_for(state='detached')
            state['observatoryStatic'] = True

    probe('normal')
    page.emulate_media(reduced_motion='reduce')
    probe('system-reduce', system=True)
    page.emulate_media(reduced_motion='no-preference')
    probe('system-restored')
    for enabled in (True, False):
        enter(page, 'settings')
        activate(page, page.locator(MAIN).locator(READY['settings']))
        page.locator(f'html[data-reduce="{int(enabled)}"]').wait_for()
        home(page)
        probe('app-reduce' if enabled else 'app-restored', app=enabled)


def capture(page, pair, focus):
    shots = []
    fps = 16

    def segment(name, seconds):
        # Each scene gets its full frame budget. Keep Playwright's waits for
        # actions and network responses out of the exported timeline.
        for _ in range(round(seconds * fps)):
            before = time.perf_counter()
            data = page.screenshot(type='jpeg', quality=97)
            shots.append((name, len(shots) / fps, data))
            time.sleep(max(0, 1 / fps - (time.perf_counter() - before)))

    # The shared encoder calls its opening sequence 'today'. Here it is the atlas.
    page.mouse.move(0, 0)
    segment('today', 1.35)
    page.locator('.atlas a[data-star="calendar"]').hover()
    segment('today', .66)
    page.locator(f'{RECORD}[data-record="{focus}"]').hover()
    page.locator('.atlas-lines g').first.wait_for(state='attached')
    segment('today', 1.3)
    page.mouse.move(0, 0)
    segment('today', .26)
    page.locator('button[data-category=calendar]').click()
    segment('category', 1.18)
    for field in ('source', 'target'):
        rid = pair[field]
        page.locator(f'{RECORD}[data-record="{rid}"]').click()
        page.locator(MAIN).get_by_text(f'编号 {rid}', exact=True).wait_for()
        segment(field, 1.27)
    return shots


def new_page(browser, url, report, size):
    w, h = size
    page = browser.new_page(viewport={'width': w, 'height': h}, reduced_motion='no-preference',
                            is_mobile=w < 600, has_touch=w < 600, service_workers='block')
    page.set_default_timeout(6500)
    errors = report['errors']
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('response', lambda r: errors.append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
    page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())
    page.goto(url + '/')
    page.locator('.atlas a[data-star="today"]').wait_for()
    page.evaluate('() => {window.qaMap = document.querySelector(".atlas")}')
    return page


def check(browser, url, report):
    pages = [new_page(browser, url, report, size) for size in motion.SIZES]
    request = pages[0].request
    stats = request.get(url + '/api/stats', fail_on_status_code=True, max_redirects=0).json()
    require(not any(stats['counts'].values()), 'Expected empty temporary database')
    for page in pages:
        require(not snapshot(page, report, 'atlas-empty')['records'], 'Unexpected placeholder records')
    groups = fixtures(request, url, stats['now'][:10])
    for size, page in zip(motion.SIZES, pages):
        page.reload()
        page.locator('.atlas a[data-star="today"]').wait_for()
        page.evaluate('() => {window.qaMap = document.querySelector(".atlas")}')
        scopes(page, report, groups)
        navigate_map(page, report)
        quiet_overview(page, report, groups['real'])
        categories(page, report)
        observatory(page, report)
        record_jump(page, report, groups['real'])
        for route in READY:
            enter(page, route)
            if route == 'search':
                field = page.locator(MAIN).locator(READY['search'])
                field.fill('函数图像练习')
                field.press('Enter')
                page.locator(MAIN + ' a[href^="#/record?id=E-"]').first.wait_for()
            snapshot(page, report, route, panel=True)
            if route == 'people':
                graph = page.locator(MAIN + ' .graph-wrap')
                contacts = {r['name']: rid for rid, r in groups['real'].items() if rid.startswith('P-')}
                selected = graph.locator('g[aria-pressed=true]').get_attribute('aria-label')
                direct_lines(page, report, 'contactsInitial', contacts[selected], 4, contacts=contacts)
                name = '小舟' if graph.locator('g[aria-label="小岚"][aria-pressed=true]').count() else '小岚'
                activate(page, graph.get_by_role('button', name=name, exact=True))
                graph.locator(f'g[aria-label="{name}"][aria-pressed=true] .selected-orbit').wait_for()
                labels = graph.locator('text').filter(has_text='学习小组').count()
                require(labels == 1, f'Expected one selected relation label, got {labels}')
                graph.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                snapshot(page, report, 'people-selected', panel=True)
                direct_lines(page, report, 'contactsSelected', contacts[name], 4, contacts=contacts)
            if route == 'grades':
                expand(page, report)
                activate(page, page.locator(MAIN).get_by_role('button', name='＋ 录入成绩', exact=True))
                page.locator('.modal[role=dialog] input').first.wait_for()
                snapshot(page, report, 'grades-dialog', panel=True, modal=True)
                page.keyboard.press('Escape')
                page.locator('.modal-back').wait_for(state='detached')
                page.locator(MAIN + ' .trend-svg').wait_for()
            home(page, esc=route in ('grades', 'people'))
        print('Checked atlas', size, flush=True)
    for page in pages[1:]:
        page.context.close()
    motion_modes(pages[0], report)
    return capture(pages[0], report['relations']['1440x960'], report['quiet']['1440']['focus'])


def main():
    require((motion.ROOT / 'frontend/dist/index.html').is_file(), 'Build the frontend first')
    OUT.mkdir(exist_ok=True)
    report = dict(screens={}, gestures={}, relations={}, categories={}, summary={}, motion={},
                  sky={}, quiet={}, observatory=[], errors=[])
    try:
        with motion.service() as url, sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report['chrome'] = browser.version
                shots = check(browser, url, report)
            finally:
                browser.close()
        with patch.object(motion, 'OUT', OUT):
            report['preview'] = motion.encode(shots)
        (OUT / 'motion-preview.webp').replace(OUT / 'atlas-preview.webp')
    except Exception as exc:
        report['errors'].append(str(exc))
        raise
    finally:
        (OUT / 'atlas.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
    print(report['relations'], report['motion'], report['preview'])
    if report['errors']:
        raise SystemExit('\n'.join(report['errors']))


if __name__ == '__main__':
    main()
