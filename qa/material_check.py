"""午夜玻璃回归：独立临时数据、真实浏览器渲染与旧暖金残留审查。

Run: python -X utf8 qa/material_check.py
这是一份视觉回归辅助检查，不替代业务功能的接口/表单测试。
"""
import json
from datetime import date

from playwright.sync_api import sync_playwright

from console_check import MEASURE, ROOT, seed, service, sign_in

OUT = ROOT / 'qa' / 'results-materials'

STYLE_AUDIT = r"""() => {
  const visible = el => { const s = getComputedStyle(el), r = el.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
  const rgba = str => [...String(str).matchAll(/rgba?\(([^)]+)\)/g)].map(m => {
    const parts = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
    return parts.length >= 3 ? {r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1} : null;
  }).filter(c => c && c.a > .055);
  const props = ['color', 'backgroundColor', 'backgroundImage', 'borderTopColor', 'borderRightColor', 'borderBottomColor', 'borderLeftColor', 'boxShadow', 'textShadow', 'outlineColor', 'fill', 'stroke', 'filter'];
  const hits = [];
  for (const el of document.querySelectorAll('.console *')) {
    if (!visible(el)) continue;
  // 控制台外层的星空仍是独立夜空，星色属于有意保留的插画层，不算界面材质。
    if (el.closest('.sky')) continue;
    const s = getComputedStyle(el);
    for (const prop of props) {
      const value = s[prop];
      if (!value || value === 'none') continue;
      for (const c of rgba(value)) {
        // 只拦截旧版香槟金／鼠尾草残留；玫瑰色状态点和冷银蓝主色是现行规范。
        if (c.r - c.b > 24 && c.g - c.b > 12 && c.r - c.g < 30 && c.r > 100) {
          hits.push({el: el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0,3).join('.') : ''), prop, rgb: [Math.round(c.r), Math.round(c.g), Math.round(c.b)], a: Number(c.a.toFixed(2))});
        }
      }
    }
  }
  // Deduplicate by element + RGB, keeping the first property sample.
  const seen = new Set(), unique = [];
  for (const h of hits) {
    const k = h.el + '|' + h.rgb.join(',');
    if (!seen.has(k)) { seen.add(k); unique.push(h); }
  }
  const read = selector => {
    const el = document.querySelector(selector);
    if (!el) return null;
    const s = getComputedStyle(el);
    return {selector, background: s.backgroundImage.slice(0,220), backgroundColor: s.backgroundColor, color: s.color, border: s.borderTopColor, family: s.fontFamily.slice(0,50), animation: s.animationName, shadow: s.boxShadow.slice(0,140), filter: s.filter};
  };
  // Only the first layer matters here. A repeating grain image is legitimate,
  // but its 160px tile must not be inherited by a replacement gradient.
  const backgrounds = [];
  for (const selector of ['.today-hero', '.c-module', '.metrics .stat']) {
    for (const [index, el] of document.querySelectorAll('.console ' + selector).entries()) {
      if (!visible(el)) continue;
      const s = getComputedStyle(el);
      const image = s.backgroundImage.split('(', 1)[0];
      const size = s.backgroundSize.split(',', 1)[0].trim();
      const repeat = s.backgroundRepeat.split(',', 1)[0].trim();
      const [w, h] = size.split(/\s+/);
      const [x, y = x] = repeat.split(/\s+/);
      const tiled = image.endsWith('-gradient') && (
        (w === '160px' && x !== 'no-repeat' && x !== 'repeat-y') ||
        (h === '160px' && y !== 'no-repeat' && y !== 'repeat-x'));
      backgrounds.push({selector, index, image, size, repeat, tiled});
    }
  }
  return {
    stylesheets: [...document.styleSheets].map(sheet => sheet.href).filter(Boolean),
    warmHits: unique.slice(0, 40), warmHitCount: unique.length, backgrounds,
    samples: ['.console .today-hero','.console .shortcuts .btn-primary','.console .c-module','.console .metrics .stat','.console .card.task-box--focus','.console .task-box--stream','.console .task-box--done','.console .next-title','.console .tl-time','.console .c-topbar','.console .c-nav-item.active'].map(read).filter(Boolean),
    nightSky: read('.console .sky .star-plane'), dust: read('.console .sky .night-dust'), shoot: read('.console .sky .shoot'), toastNova: read('.console .nova'),
    taskCount: document.querySelectorAll('.task-box').length,
    animations: [...document.querySelectorAll('.console *')].filter(visible).map(el => ({el, n:getComputedStyle(el).animationName, d:getComputedStyle(el).animationDuration})).filter(x => x.n !== 'none' && x.d !== '0s' && !x.el.closest('.sky')).map(x => x.el.tagName.toLowerCase()+'.'+String(x.el.className).trim().replace(/\s+/g,'.')).slice(0,12),
  };
}"""

SHOTS = [
    ('overview-1440', 'overview', 1440, 960),
    ('overview-1280', 'overview', 1280, 800),
    ('overview-390', 'overview', 390, 844),
    ('overview-360', 'overview', 360, 800),
    ('calendar-1440', 'calendar', 1440, 960),
    ('calendar-390', 'calendar', 390, 844),
    ('grades-1440', 'grades', 1440, 960),
    ('grades-390', 'grades', 390, 844),
    ('people-1440', 'people', 1440, 960),
    ('files-1440', 'files', 1440, 960),
    ('reviews-1440', 'reviews', 1440, 960),
    ('ai-1440', 'ai', 1440, 960),
    ('settings-1440', 'settings', 1440, 960),
]


def run():
    OUT.mkdir(exist_ok=True)
    report = {'shots': [], 'errors': [], 'styles': {}}
    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce', service_workers='block')
            sign_in(page.request, url)
            page.set_default_timeout(12000)
            page.on('pageerror', lambda e: report['errors'].append('pageerror: ' + str(e)))
            page.on('console', lambda msg: report['errors'].append('console: ' + msg.text) if msg.type == 'error' else None)
            page.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())

            def api(path, **fields):
                response = page.request.fetch(url + '/api' + path, method='POST' if fields else 'GET',
                                              data=fields or None, fail_on_status_code=True, max_redirects=0)
                return response.json()

            def capture(name, route, vw, vh):
                page.set_viewport_size({'width': vw, 'height': vh})
                page.goto(url + '/#/' + route, wait_until='networkidle')
                if route == 'overview':
                    page.locator('.today-hero').first.wait_for()
                page.evaluate('document.fonts.ready')
                page.mouse.move(0, 0)
                page.wait_for_timeout(330)
                layout = page.evaluate(MEASURE)
                errors = []
                if layout['overflow'] > 1: errors.append(f"document overflow {layout['overflow']}px {layout['overflowNodes']}")
                if layout['sky'] != 1 or layout['starCanvas'] <= 0: errors.append('sky missing')
                if route == 'overview' and vw >= 1200 and layout['bodyText'] < 100: errors.append('overview body unexpectedly short')
                styles = page.evaluate(STYLE_AUDIT)
                if styles['warmHitCount']: errors.append(f"legacy warm colors: {styles['warmHitCount']}")
                for layer in styles['backgrounds']:
                    if layer['tiled']:
                        errors.append(f"{layer['selector']}[{layer['index']}] first-layer {layer['image']} "
                                      f"tiles at {layer['size']} ({layer['repeat']})")
                if styles['stylesheets'] and not any('index-' in x for x in styles['stylesheets']): errors.append('built asset missing')
                report['shots'].append({'name': name, 'route': route, 'viewport': [vw, vh], 'layout': layout, 'styleAudit': styles, 'errors': errors})
                for e in errors: report['errors'].append(name + ': ' + e)
                page.screenshot(path=OUT / (name + '.png'), full_page=False,
                                mask=[page.locator('.c-main code')] if route == 'settings' else [])
                # Preserve full page of narrow overview for review below the fold.
                if name in ('overview-390', 'overview-360', 'calendar-390'):
                    page.screenshot(path=OUT / (name + '-full.png'), full_page=True)

            stats = api('/stats')
            if any(stats['counts'].values()):
                raise RuntimeError('Expected empty temporary database before seeding')
            for vw, vh in [(1440, 960), (390, 844)]:
                capture(f'overview-empty-{vw}', 'overview', vw, vh)

            seed(api, date.fromisoformat(stats['now'][:10]))
            page.set_viewport_size({'width': 1440, 'height': 960})
            page.reload(wait_until='networkidle')
            page.locator('.task-box--stream').first.wait_for()
            report['styles']['overview'] = page.evaluate(STYLE_AUDIT)
            for shot in SHOTS:
                capture(*shot)
        finally:
            browser.close()
    report['ok'] = not report['errors']
    (OUT / 'materials.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'ok': report['ok'], 'shots': [{'name': s['name'], 'errors': s['errors'], 'warm': s['styleAudit']['warmHitCount']} for s in report['shots']], 'overview': {k:v for k,v in report['styles'].get('overview', {}).items() if k in ('stylesheets','samples','nightSky','dust','shoot','toastNova','taskCount','animations','warmHitCount')}}, ensure_ascii=False, indent=2))
    if report['errors']:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
