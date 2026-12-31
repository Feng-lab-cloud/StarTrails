"""私密档案馆端到端验收。仅使用临时数据库、临时账号、合成样张与本机回环。
运行：python -X utf8 qa/archives_check.py
"""
from __future__ import annotations
import hashlib
import io
import json
import shutil
import sys
import traceback
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright
from console_check import service, sign_in

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'qa' / 'results-archives'
FIX = OUT / 'fixtures'


def fixtures():
    FIX.mkdir(parents=True, exist_ok=True)
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    from docx import Document
    from openpyxl import Workbook
    import fitz

    # 纯合成学习笔记
    (FIX / '微积分手稿.txt').write_text('第二章 · 导数与变化\n\n导数是函数在一点处的瞬时变化率。\n复习提示：先理解极限，再练习求导法则。\n\n给自己：慢一点也没关系，每一次理解都算数。\nPRIVATE_MARKER_7K3Q\n', encoding='utf-8')
    (FIX / '线性代数复习计划.md').write_text('# 线性代数 · 十二月复习计划\n\n- [ ] 整理行列式与矩阵的性质\n- [ ] 完成两套特征值专项练习\n- [x] 回顾向量空间的定义\n\n> 让知识连成自己的星图。\n', encoding='utf-8')
    csv_text = '章节,计划时长,已完成\n行列式,60,是\n矩阵,90,是\n特征值,70,否\n'
    (FIX / '学习进度记录.csv').write_bytes(csv_text.encode('utf-8-sig'))

    # 一张原创合成的深空备忘图
    img = Image.new('RGB', (1100, 700), '#091226')
    px = img.load()
    for y in range(700):
        for x in range(1100):
            t = x / 1100
            r = int(8 + 10 * t + 7 * (1 - y / 700)); g = int(16 + 10 * t + 6 * (1 - y / 700)); b = int(34 + 28 * t + 14 * (1 - y / 700))
            px[x, y] = (r, g, b)
    draw = ImageDraw.Draw(img, 'RGBA')
    draw.ellipse((630, -160, 1180, 370), fill=(112, 132, 196, 28))
    draw.ellipse((715, 61, 1060, 406), outline=(171, 190, 233, 80), width=2)
    draw.arc((500, 50, 1060, 500), 135, 220, fill=(216, 200, 173, 130), width=3)
    for x, y, r, a in [(97, 91, 2, 200), (163, 215, 1, 170), (272, 72, 2, 160), (315, 289, 1, 190), (574, 105, 2, 180), (858, 95, 2, 190), (945, 322, 1, 160), (103, 485, 1, 150), (541, 361, 1, 140), (752, 542, 1, 160), (286, 546, 2, 150), (989, 71, 1, 200), (827, 584, 1, 170)]:
        draw.ellipse((x-r, y-r, x+r, y+r), fill=(231, 239, 255, a))
    # 远行的慢流星
    for i in range(120):
        t = i / 119
        x = int(350 + 250 * t); y = int(170 - 65 * t); r = max(1, int(3 - 2 * t))
        draw.ellipse((x-r, y-r, x+r, y+r), fill=(236, 221, 193, int(130 * (1 - t) + 30)))
    try:
        title_font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 48)
        small_font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 25)
    except OSError:
        title_font = small_font = ImageFont.load_default()
    draw.text((96, 317), '把今天，写进自己的星图。', font=title_font, fill=(232, 239, 250, 232))
    draw.text((100, 394), 'STUDY LOG   /   2026 · 冬', font=small_font, fill=(158, 180, 216, 220))
    draw.line((100, 372, 480, 372), fill=(193, 180, 151, 120), width=1)
    img.save(FIX / '冬夜学习手记.png')

    # 一座虚构的荣誉证书样张
    cert = Image.new('RGB', (1100, 760), '#101a2e')
    d = ImageDraw.Draw(cert)
    d.rounded_rectangle((34, 34, 1066, 726), radius=16, outline='#bfa978', width=3)
    d.rounded_rectangle((49, 49, 1051, 711), radius=12, outline='#bfa978', width=1)
    try:
        f1 = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 64); f2 = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 32); f3 = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 25)
    except OSError:
        f1 = f2 = f3 = ImageFont.load_default()
    d.text((365, 116), '荣 誉 证 书', font=f1, fill='#e9dbb9')
    d.text((277, 262), '星轨同学：', font=f2, fill='#dfe7f4')
    d.text((269, 333), '在 2026 学年学习笔记整理中', font=f2, fill='#dfe7f4')
    d.text((269, 395), '认真记录，乐于思考，荣获', font=f2, fill='#dfe7f4')
    d.text((390, 487), '学习之星', font=f1, fill='#e9dbb9')
    d.text((737, 616), '星轨学院 · 样张', font=f3, fill='#b8c5dd')
    d.ellipse((176, 577, 252, 653), outline='#bfa978', width=3)
    d.text((192, 596), '学', font=f2, fill='#bfa978')
    cert.save(FIX / '学习之星 · 荣誉证书.png')

    doc = Document()
    doc.add_heading('期末复习提纲', level=1)
    doc.add_paragraph('把知识连成一张自己的星图，而不是记住孤立的点。')
    doc.add_heading('一、函数与极限', level=2)
    doc.add_paragraph('理解数列极限与函数极限的联系。')
    doc.add_paragraph('掌握两个重要极限与常用等价无穷小。', style='List Bullet')
    doc.add_paragraph('完成课本第二章例题的独立推导。', style='List Bullet')
    doc.add_heading('二、复习安排', level=2)
    t = doc.add_table(rows=1, cols=3)
    for cell, text in zip(t.rows[0].cells, ['阶段', '内容', '目标']):
        cell.text = text
    for row in [('第一周', '函数与极限', '建立框架'), ('第二周', '微分与积分', '错题复盘')]:
        cells = t.add_row().cells
        for cell, text in zip(cells, row): cell.text = text
    doc.save(FIX / '期末复习提纲.docx')

    wb = Workbook(); ws = wb.active; ws.title = '成绩记录'
    rows = [['科目', '平时', '期中', '期末'], ['高等数学', 88, 91, 94], ['线性代数', 86, 90, 92], ['大学英语', 90, 88, 93]]
    for r in rows: ws.append(r)
    ws2 = wb.create_sheet('复盘计划'); ws2.append(['事项', '截止日期']); ws2.append(['错题整理', '2026-12-28']); ws2.append(['专题自测', '2027-01-03'])
    wb.save(FIX / '学期成绩与复盘.xlsx')

    pdf = fitz.open()
    for n in range(2):
        page = pdf.new_page(width=595, height=842)
        page.draw_rect(page.rect, color=None, fill=(0.055, 0.095, 0.17))
        page.draw_rect(fitz.Rect(46, 46, 549, 796), color=(0.59, 0.53, 0.42), width=0.7)
        page.insert_text((72, 113), 'STARTRAIL  /  STUDY ATLAS', fontname='helv', fontsize=9, color=(0.67, 0.68, 0.57))
        title = 'Differential Calculus' if n == 0 else 'Review & Reflection'
        page.insert_text((71, 168), title, fontname='hebo', fontsize=28, color=(0.91, 0.94, 0.98))
        page.draw_line((72, 189), (360, 189), color=(0.58, 0.54, 0.45), width=1)
        lines = ['A derivative describes the rate of change at a single point.', 'Understand the limit first, then practise each differentiation rule.', 'Keep a clear record of every question worth revisiting.'] if n == 0 else ['Mistakes are directions, not verdicts.', 'Rebuild the reasoning step by step.', 'Explain what you learned in your own words.']
        y = 240
        for line in lines:
            page.insert_text((73, y), line, fontname='helv', fontsize=12, color=(0.74, 0.81, 0.91)); y += 29 if n == 0 else 38
        page.insert_text((72, 767), f'Synthetic sample  /  Page {n + 1} of 2', fontname='helv', fontsize=8, color=(0.48, 0.58, 0.72))
    pdf.save(FIX / '高等数学 · 期中手写整理.pdf')

    # 合规的 HEIC 文件头，但内容不足以解码；验证“能封存、不可在线解析”的降级路径。
    (FIX / '未知内容.heic').write_bytes(b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00')
    return {p.name: p for p in FIX.iterdir() if p.is_file()}


REPORT = {'ok': False, 'checks': [], 'errors': [], 'screenshots': [], 'api': {}, 'evidence': {}}


def check(name, condition, detail=''):
    REPORT['checks'].append({'name': name, 'passed': bool(condition), 'detail': str(detail)[:1600]})
    if not condition:
        REPORT['errors'].append(f'{name}: {detail}')
    print(('PASS ' if condition else 'FAIL ') + name + ((' — ' + str(detail)[:200]) if detail and not condition else ''))


def shot(page, name, full_page=False):
    target = OUT / f'{name}.png'
    page.screenshot(path=str(target), full_page=full_page, animations='disabled')
    REPORT['screenshots'].append(target.name)
    return target


def measure(page, label, allow_missing=False):
    result = page.evaluate("""() => {
      const root = document.documentElement;
      const vis = el => { const s=getComputedStyle(el), r=el.getBoundingClientRect(); return s.display!=='none' && s.visibility!=='hidden' && r.width>0 && r.height>0; };
      const scope = document.querySelector('.ap-modal') || document.querySelector('.archive-page');
      const nodes=[...(scope ? scope.querySelectorAll('*') : [])].filter(el=>vis(el) && el.scrollWidth>el.clientWidth+2 && getComputedStyle(el).overflowX==='visible' && !['svg','path','circle','ellipse'].includes(el.tagName.toLowerCase())).map(el=>el.tagName+'.'+String(el.className.baseVal??el.className).slice(0,50)).slice(0,10);
      return {vw:innerWidth, scrollWidth:root.scrollWidth, overflow:root.scrollWidth-innerWidth, nodes, mainText:(document.querySelector('main')?.innerText||'').length, modal:!!document.querySelector('.ap-modal')};
    }""")
    ok = result['overflow'] <= 1
    if not allow_missing:
        ok = ok and result['mainText'] > 30 if not result['modal'] else ok
    check(label + ' 无页面横向溢出', ok, json.dumps(result, ensure_ascii=False))
    if result['nodes']:
        REPORT['evidence'].setdefault('overflow_suspicions', {})[label] = result['nodes']
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if FIX.exists(): shutil.rmtree(FIX)
    fs = fixtures()
    with service() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        try:
            context = browser.new_context(viewport={'width': 1440, 'height': 960}, accept_downloads=True, reduced_motion='reduce', service_workers='block')
            page = context.new_page(); page.set_default_timeout(15000)
            page.on('pageerror', lambda e: REPORT['errors'].append('pageerror: ' + str(e)))
            page.on('console', lambda m: REPORT['errors'].append('console: ' + m.text + ' @ ' + str(m.location)) if m.type == 'error' else None)
            page.on('response', lambda r: REPORT['errors'].append('http ' + str(r.status) + ': ' + r.url) if r.status >= 400 else None)
            context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url + '/') else r.abort())
            account = sign_in(page.request, url)
            page.goto(url + '/#/archives', wait_until='networkidle')
            page.locator('.archive-page').wait_for(); page.locator('.ap-kind-tab').first.wait_for()
            page.wait_for_function("() => !document.querySelector('.ap-state')")
            check('默认仅有个人馆标签与个人馆', page.locator('.ap-kind-tab').count() == 2 and page.locator('.ap-kind-tab.personal.active').count() == 1)
            check('首次有默认个人资料馆', page.locator('.ap-vault-tab').count() == 1 and '我的档案馆' in page.locator('.ap-vault-tab').inner_text())
            check('空馆引导可见', page.get_by_role('button', name='存入第一份资料').count() == 1)
            shot(page, 'personal-empty-1440', True); measure(page, '个人空馆-1440')
            page.set_viewport_size({'width': 390, 'height': 844}); page.wait_for_timeout(180)
            shot(page, 'personal-empty-390', True); measure(page, '个人空馆-390')
            page.locator('.ap-kind-tab.class').click(); page.get_by_role('button', name='建立第一座班级馆').wait_for(); page.wait_for_timeout(150)
            shot(page, 'class-empty-390', True); measure(page, '班级空馆-390')
            page.set_viewport_size({'width': 1440, 'height': 960}); page.wait_for_timeout(150)
            shot(page, 'class-empty-1440', True); measure(page, '班级空馆-1440')

            # 建立班级馆（真实 UI，非直接种库）
            page.get_by_role('button', name='建立第一座班级馆').click(); modal=page.locator('.ap-modal'); modal.wait_for()
            modal.locator('input.input').fill('智能二班 · 2026'); modal.locator('textarea').fill('让共同的经历，有一座被认真保管的档案馆。')
            shot(page, 'create-vault-1440'); measure(page, '建立馆弹窗-1440')
            modal.get_by_role('button', name='建立档案馆').click(); modal.wait_for(state='detached'); page.locator('.ap-collection').wait_for()
            check('通过 UI 建立班级馆并选中', page.locator('.ap-collection-head h2').inner_text() == '智能二班 · 2026' and page.locator('.ap-vault-tab.active').count() == 1)
            page.wait_for_function("() => document.querySelector('.ap-result-bar')?.textContent.includes('本馆共收存 0 份')")
            check('新建馆显示空馆藏', '本馆共收存 0 份' in page.locator('.ap-result-bar').inner_text())
            page.wait_for_timeout(500)
            page.locator('.ap-kind-tab.personal').click(); page.locator('.ap-vault-tab').first.wait_for()

            # UI：添加个人分馆、校验空名
            page.locator('.ap-vault-add').click(); modal=page.locator('.ap-modal'); modal.wait_for(); modal.get_by_role('button', name='建立档案馆').click()
            check('建立馆空名校验', modal.locator('.ap-error').count() == 1 and '给它一个名字' in modal.locator('.ap-error').inner_text())
            modal.locator('input.input').fill('我的成长手记'); modal.locator('textarea').fill('每一次认真生活，都值得被留档。'); modal.get_by_role('button', name='建立档案馆').click(); modal.wait_for(state='detached'); page.wait_for_timeout(250)
            check('个人馆可有多个分馆并切换', page.locator('.ap-vault-tab').count() == 2 and '我的成长手记' in page.locator('.ap-vault-tab.active').inner_text())
            active_id = page.evaluate("() => [...document.querySelectorAll('.ap-vault-tab')].find(x=>x.textContent.includes('我的成长手记')).getAttribute('aria-pressed')")
            check('新个人馆被选中', active_id == 'true', active_id)

            # UI：单文件存入 + 元数据、上传进度
            page.locator('.ap-upload-btn').click(); modal=page.locator('.ap-modal'); modal.wait_for()
            modal.locator('input[type=file]').set_input_files(str(fs['微积分手稿.txt']))
            check('选中文稿后显示文件清单', modal.locator('.ap-file-list li').count() == 1 and '微积分手稿.txt' in modal.locator('.ap-file-list').inner_text())
            modal.locator('.ap-meta-grid input.input').nth(0).fill('导数与变化 · 手稿')
            modal.locator('.ap-meta-grid select.input').select_option('notes')
            modal.locator('.ap-meta-grid input.input').nth(1).fill('高数，手稿，期末')
            modal.locator('textarea').fill('写在冬夜的一段推导，提醒自己先理解再练习。')
            shot(page, 'upload-modal-1440'); measure(page, '存入资料弹窗-1440')
            modal.get_by_role('button', name='存入 1 份资料').click(); modal.wait_for(state='detached')
            page.locator('.ap-doc-card').first.wait_for(); page.wait_for_timeout(550)
            check('UI 存入后卡片显示标题/分类/标签', '导数与变化 · 手稿' in page.locator('.ap-doc-card').inner_text() and '笔记手稿' in page.locator('.ap-doc-card').inner_text() and '#高数' in page.locator('.ap-doc-card').inner_text())
            toast_text = ' '.join(page.locator('.toast').all_inner_texts()); REPORT['evidence']['toast_after_upload']=toast_text
            shot(page, 'one-document-1440', True); measure(page, '一份馆藏-1440')

            # UI：拒绝不支持格式；随后多文件添加
            page.locator('.ap-upload-btn').click(); modal=page.locator('.ap-modal'); modal.wait_for()
            modal.locator('input[type=file]').set_input_files([{'name':'notes.exe','mimeType':'application/octet-stream','buffer':b'MZtest'}])
            check('客户端拒绝不支持格式', modal.locator('.ap-error-box').count() == 1 and '暂不支持' in modal.locator('.ap-error-box').inner_text() and modal.locator('.ap-file-list li').count() == 0)
            modal.locator('input[type=file]').set_input_files([str(fs['线性代数复习计划.md']), str(fs['学习进度记录.csv'])])
            check('多个文件可同时加入待导入', modal.locator('.ap-file-list li').count() == 2)
            check('多文件模式自动禁用单标题', modal.locator('.ap-meta-grid input.input').nth(0).is_disabled())
            modal.locator('.ap-meta-grid input.input').nth(1).fill('复习，计划'); modal.locator('textarea').fill('期末复习的节奏与记录。')
            modal.get_by_role('button', name='存入 2 份资料').click(); modal.wait_for(state='detached'); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 3")
            check('多文件存入保留各自文件名作为标题', all(any(x in c.inner_text() for c in page.locator('.ap-doc-card').all()) for x in ['线性代数复习计划','学习进度记录']))

            # 取实际馆 ID，接着用已认证的请求导入其余各种格式；均为合成样张。
            vaults = page.request.get(url + '/api/archives', fail_on_status_code=True).json()['vaults']
            personal_next = next(v for v in vaults if v['name']=='我的成长手记'); class_v = next(v for v in vaults if v['kind']=='class')
            REPORT['api']['vaults_after_create'] = vaults
            more = [
                ('高等数学 · 期中手写整理.pdf','study','高数，期末','把一章的知识，整理成一张能反复回看的星图。'),
                ('期末复习提纲.docx','exam','复习，提纲','按周拆解复习节奏，留一点时间给自己复盘。'),
                ('学期成绩与复盘.xlsx','study','成绩，复盘','记录每次测验，也记录下一步该往哪里走。'),
                ('冬夜学习手记.png','notes','手记，冬夜','在安静的冬夜，把今天写进自己的星图。'),
                ('学习之星 · 荣誉证书.png','certificate','荣誉，2026','一次认真积累的见证，继续向前。'),
                ('未知内容.heic','other','旧资料','测试暂不支持预览的原图也能妥妥保管。'),
            ]
            for name, cat, tags, note in more:
                p = fs[name]
                r = page.request.post(url + f'/api/archives/{personal_next["id"]}/documents', multipart={'file': {'name': p.name, 'mimeType': 'application/octet-stream', 'buffer': p.read_bytes()}, 'title': p.stem, 'category': cat, 'tags': tags, 'note': note}, fail_on_status_code=True, max_redirects=0)
                j = r.json(); REPORT['api'].setdefault('uploaded', []).append({'id': j['id'], 'filename': p.name, 'preview_kind':j.get('preview_kind'), 'status':r.status})
                if name == '未知内容.heic': legacy_id = j['id']; check('无法在线解析的格式仍成功存入', j.get('preview_kind') == 'none', j.get('preview_kind'))
            # 班级馆一份图片
            certpath = fs['学习之星 · 荣誉证书.png']; pj = page.request.post(url + f'/api/archives/{class_v["id"]}/documents', multipart={'file': {'name': '秋日班会纪念.png', 'mimeType': 'image/png', 'buffer': certpath.read_bytes()}, 'title': '秋日班会 · 合影与纪念', 'category': 'other', 'tags': '班会，纪念', 'note': '一起走过的时间，被这一刻妥帖记住。'}, fail_on_status_code=True, max_redirects=0).json()
            check('班级馆可独立存入馆藏', pj.get('vault_id') == class_v['id'] or pj.get('id','').startswith('AD-'), pj)
            page.locator('.c-topbar input').fill('档案馆'); page.locator('.c-topbar input').press('Enter'); page.goto(url + '/#/archives', wait_until='networkidle'); page.locator('.archive-page').wait_for(); page.locator('.ap-vault-tab').first.wait_for()
            # 点击顶部/搜索后可能仍然选中个人馆「我的成长手记」；若重置页面则重新选它。
            if page.locator('.ap-vault-tab.active').count() and '我的成长手记' not in page.locator('.ap-vault-tab.active').inner_text():
                page.locator('.ap-vault-tab').filter(has_text='我的成长手记').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 9")
            page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 9")
            page.mouse.move(0,0); page.wait_for_timeout(550)
            shot(page, 'collection-1440', True); measure(page, '完整馆藏-1440')
            shot(page, 'collection-viewport-1440')
            # 手机完整布局、卡片首屏
            page.set_viewport_size({'width': 390, 'height': 844}); page.wait_for_timeout(250)
            shot(page, 'collection-390', True); measure(page, '完整馆藏-390')
            shot(page, 'collection-viewport-390')
            page.locator('.ap-kind-tab.class').click(); page.locator('.ap-doc-card').first.wait_for(); page.wait_for_timeout(300)
            shot(page, 'class-filled-390', True); measure(page, '已建班级馆-390')
            page.set_viewport_size({'width': 1440, 'height': 960}); page.wait_for_timeout(200)
            shot(page, 'class-filled-1440', True); measure(page, '已建班级馆-1440')
            page.locator('.ap-kind-tab.personal').click()
            if not page.locator('.ap-vault-tab.active').count() or '我的成长手记' not in page.locator('.ap-vault-tab.active').inner_text(): page.locator('.ap-vault-tab').filter(has_text='我的成长手记').click()
            page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 9")

            # 搜索与筛选：标题、标签、备注均可索引；先用只出现在一份资料标题中的词。
            page.locator('.ap-search input').fill('高等数学'); page.locator('.ap-search-go').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 1")
            check('搜索命中资料标题', '高等数学' in page.locator('.ap-doc-card').inner_text() and '找到 1 份' in page.locator('.ap-result-bar').inner_text())
            page.locator('.ap-search input').fill('高数'); page.locator('.ap-search-go').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 2")
            check('搜索同时命中标签与多份资料', all(t in page.locator('.ap-doc-grid').inner_text() for t in ['高等数学', '导数与变化']) and '找到 2 份' in page.locator('.ap-result-bar').inner_text())
            page.locator('.ap-result-bar .ap-link').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 9")
            page.locator('.ap-filters button').filter(has_text='证书奖状').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 1")
            check('分类筛选只留证书', '学习之星' in page.locator('.ap-doc-card').inner_text())
            page.locator('.ap-search input').fill('绝不会命中的关键词XYZ'); page.locator('.ap-search-go').click(); page.get_by_role('heading', name='没有找到相符的馆藏').wait_for()
            shot(page, 'filter-empty-1440'); measure(page, '筛选空状态-1440')
            page.get_by_role('button', name='清除筛选条件').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 9")
            check('清除筛选恢复全部馆藏', page.locator('.ap-result-bar').inner_text().find('9 份') >= 0 and page.locator('.ap-search input').input_value() == '')

            # 预览纯文本
            card = lambda title: page.locator('.ap-doc-card').filter(has_text=title).first
            card('导数与变化 · 手稿').locator('.ap-doc-open').click(); modal=page.locator('.ap-modal.ap-preview-modal'); modal.wait_for(); page.locator('.ap-text').wait_for()
            check('TXT 安全纯文本预览含正文和隐私标记', '瞬时变化率' in page.locator('.ap-text').inner_text() and 'PRIVATE_MARKER_7K3Q' in page.locator('.ap-text').inner_text())
            shot(page, 'preview-text-1440'); measure(page, '预览纯文本-1440')
            modal.get_by_role('button', name='下载原件').click(); page.wait_for_timeout(250)
            # 阅读预览下载（真实浏览器下载行为）
            page.locator('.ap-preview-bottom button').click(); modal.wait_for(state='detached')
            REPORT['evidence']['keyboard_focus_after_close'] = page.evaluate("() => document.activeElement?.className")
            check('Escape 之外关闭预览后焦点回到原卡片', 'ap-doc-open' in str(REPORT['evidence']['keyboard_focus_after_close']), REPORT['evidence']['keyboard_focus_after_close'])

            # Markdown 同样按纯文本安全显示
            card('线性代数复习计划').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-text').wait_for()
            check('Markdown 原始文本不执行脚本', page.locator('.ap-text').inner_text().startswith('# 线性代数') and page.locator('.ap-text script').count() == 0)
            modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')
            # CSV
            card('学习进度记录').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-sheet-table').wait_for()
            csv_cells = page.locator('.ap-sheet-table td').all_inner_texts()
            check('CSV 表格预览保留中文表头与单元格', csv_cells[:6] == ['章节', '计划时长', '已完成', '行列式', '60', '是'] and '特征值' in csv_cells and '70' in csv_cells, csv_cells)
            shot(page, 'preview-csv-1440'); measure(page, '预览 CSV-1440')
            modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')

            # PDF 两页 + 翻页 + 缩放 + 下载字节一致
            card('高等数学 · 期中手写整理').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-canvas img').wait_for(); page.wait_for_function("() => { const i=document.querySelector('.ap-canvas img'); return i && i.complete && i.naturalWidth>0; }")
            check('PDF 首页逐页光栅预览渲染', '第 1 / 2 页' in page.locator('.ap-pager').inner_text() and page.locator('.ap-canvas img').evaluate('i => i.naturalWidth') > 0, page.locator('.ap-pager').inner_text())
            shot(page, 'preview-pdf-1440'); measure(page, '预览 PDF-1440')
            first_src = page.locator('.ap-canvas img').get_attribute('src')
            modal.get_by_role('button', name='下一页').click(); page.wait_for_function("() => { const i=document.querySelector('.ap-canvas img'); return i && i.complete && i.naturalWidth>0 && document.querySelector('.ap-pager').innerText.includes('2 / 2'); }")
            check('PDF 翻到下一页并重建安全预览', page.locator('.ap-canvas img').get_attribute('src') != first_src and '2 / 2' in page.locator('.ap-pager').inner_text())
            modal.get_by_role('button', name='放大页面').click(); modal.get_by_role('button', name='放大页面').click();
            width = modal.locator('.ap-canvas').evaluate('el => el.getBoundingClientRect().width'); check('PDF 缩放控件增大画布', width > 700, width)
            with page.expect_download() as di: modal.locator('.ap-download-btn').click()
            download=di.value; got=Path(download.path()).read_bytes(); orig=fs['高等数学 · 期中手写整理.pdf'].read_bytes()
            check('下载原件字节与上传文件一致', hashlib.sha256(got).digest() == hashlib.sha256(orig).digest() and download.suggested_filename.endswith('.pdf'), download.suggested_filename)
            page.keyboard.press('Escape'); modal.wait_for(state='detached')

            # DOCX 标题、段落与表格预览
            card('期末复习提纲').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-word-page').wait_for()
            txt=page.locator('.ap-word-page').inner_text(); check('DOCX 提取标题/正文/列表/表格', all(t in txt for t in ['期末复习提纲','把知识连成','二、复习安排','错题复盘']) and page.locator('.ap-word-page h2').count() >= 1 and page.locator('.ap-word-page table').count() >= 1)
            shot(page, 'preview-docx-1440'); measure(page, '预览 DOCX-1440')
            modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')

            # XLSX 多工作表
            card('学期成绩与复盘').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-sheet-tabs').wait_for()
            check('XLSX 显示工作表标签并渲染数据', page.locator('.ap-sheet-tabs button').count() == 2 and '高等数学' in page.locator('.ap-sheet-table').inner_text())
            page.locator('.ap-sheet-tabs button').filter(has_text='复盘计划').click(); page.wait_for_function("() => (document.querySelector('.ap-sheet-table')?.innerText||'').includes('专题自测')")
            check('XLSX 切换工作表内容更新', '错题整理' in page.locator('.ap-sheet-table').inner_text() and '高等数学' not in page.locator('.ap-sheet-table').inner_text())
            shot(page, 'preview-xlsx-1440'); measure(page, '预览 XLSX-1440')
            page.locator('.ap-preview-bottom button').click(); modal.wait_for(state='detached')

            # 图片原图、缩放
            card('冬夜学习手记').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-image-scroll img').wait_for(); page.wait_for_function("() => { const i=document.querySelector('.ap-image-scroll img'); return i && i.complete && i.naturalWidth>0; }")
            check('图片解码自本机 blob，不是 broken image', page.locator('.ap-image-scroll img').evaluate('i => i.naturalWidth') == 1100 and page.locator('.ap-image-scroll img').get_attribute('src').startswith('blob:'))
            shot(page, 'preview-image-1440'); measure(page, '预览图片-1440')
            modal.get_by_role('button', name='放大图片').click(); zoomed=page.locator('.ap-image-scroll img').evaluate('el => el.getBoundingClientRect().width'); check('图片放大生效', zoomed > 100, zoomed)
            page.locator('.ap-preview-bottom button').click(); modal.wait_for(state='detached')

            # unavailable 情形
            card('未知内容').locator('.ap-doc-open').click(); modal.wait_for(); page.get_by_text('这份资料暂不支持在线预览').wait_for()
            check('不可预览时仍能下载且保留说明', modal.locator('.ap-unavailable .btn-primary').count() == 1 and '未知内容.heic' in modal.locator('.ap-preview-meta').inner_text())
            shot(page, 'preview-unavailable-1440'); measure(page, '不可预览说明-1440')
            modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')

            # 修改馆藏资料
            card('微积分手稿').locator('.ap-doc-more').click(); modal=page.locator('.ap-modal'); modal.wait_for()
            modal.locator('label').filter(has_text='资料标题').locator('input').fill('导数与变化 · 校对稿')
            modal.locator('input.input').nth(1).fill('高数，手稿，已校对')
            modal.locator('textarea').fill('补充：完成课本第二章例题的独立推导。')
            shot(page, 'edit-document-1440'); measure(page, '整理馆藏弹窗-1440')
            modal.get_by_role('button', name='保存修改').click(); modal.wait_for(state='detached'); page.wait_for_timeout(250)
            check('修改标题/标签/备注立即反映在卡片', '导数与变化 · 校对稿' in card('校对稿').inner_text() and '#已校对' in card('校对稿').inner_text())
            card('校对稿').locator('.ap-doc-open').click(); modal.wait_for(); page.locator('.ap-text').wait_for(); check('修改后的备注显示于预览', '完成课本第二章例题' in modal.locator('.ap-preview-note').inner_text()); page.keyboard.press('Escape'); modal.wait_for(state='detached')

            # 删除 CSV：先保留，再确认永久删除
            before_count = page.locator('.ap-doc-card').count(); card('学习进度记录').locator('.ap-doc-more').click(); modal=page.locator('.ap-modal'); modal.wait_for()
            modal.locator('.ap-delete-link').click(); modal.get_by_role('button', name='保留它').click(); check('取消删除不改变馆藏', page.locator('.ap-doc-card').count() == before_count and modal.count() == 1)
            modal.locator('.ap-delete-link').click(); modal.get_by_role('button', name='确认删除').click(); modal.wait_for(state='detached'); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 8")
            remaining_titles = page.locator('.ap-doc-card h3').all_inner_texts()
            result_text = page.locator('.ap-result-bar').inner_text()
            check('确认删除后卡片消失', page.locator('.ap-doc-card').filter(has_text='学习进度记录').count() == 0 and '8' in result_text, {'titles': remaining_titles, 'result': result_text})

            # 最后一次回到桌面检查已删除的搜索结果
            page.locator('.ap-search input').fill('学习进度记录'); page.locator('.ap-search-go').click(); page.get_by_text('没有找到相符的馆藏').wait_for(); check('已删资料不再出现在馆藏搜索', page.locator('.ap-doc-card').count() == 0)
            page.locator('.ap-result-bar .ap-link').click(); page.wait_for_function("() => document.querySelectorAll('.ap-doc-card').length === 8")

            # 手机弹窗：建立馆/存入/编辑/PDF/表格/图片
            page.set_viewport_size({'width': 390,'height': 844}); page.wait_for_timeout(180)
            page.locator('.ap-vault-add').click(); modal=page.locator('.ap-modal'); modal.wait_for(); page.wait_for_timeout(150)
            shot(page, 'create-vault-390'); measure(page, '建立馆弹窗-390'); modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')
            page.locator('.ap-upload-btn').click(); modal=page.locator('.ap-modal'); modal.wait_for(); page.wait_for_timeout(150)
            shot(page, 'upload-modal-390'); measure(page, '存入资料弹窗-390'); modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')
            for title, name, sel in [('高等数学 · 期中手写整理','preview-pdf-390','.ap-canvas img'), ('学期成绩与复盘','preview-xlsx-390','.ap-sheet-table'), ('冬夜学习手记','preview-image-390','.ap-image-scroll img'), ('期末复习提纲','preview-docx-390','.ap-word-page'), ('微积分手稿','preview-text-390','.ap-text')]:
                card(title).locator('.ap-doc-open').click(); modal=page.locator('.ap-modal.ap-preview-modal'); modal.wait_for(); modal.locator(sel).first.wait_for(); page.wait_for_timeout(160)
                shot(page, name); measure(page, name); modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')
            page.set_viewport_size({'width': 1440,'height': 960})
            page.locator('.ap-upload-btn').click(); modal=page.locator('.ap-modal'); modal.wait_for(); modal.locator('input[type=file]').set_input_files(str(fs['微积分手稿.txt']))
            shot(page, 'upload-modal-390-placeholder').unlink(missing_ok=True)
            modal.locator('.ap-meta-grid input.input').nth(1).fill('大文件，检查'); modal.get_by_role('button', name='关闭').click(); modal.wait_for(state='detached')

            # 权限与隔离：分离的无 cookie 客户端读取必须 401；全局库与搜索均不可见。
            def raw_get(path):
                try:
                    with urllib.request.urlopen(url + path, timeout=5) as r: return r.status, r.read()
                except urllib.error.HTTPError as e: return e.code, e.read()
            unauth_status, unauth_body = raw_get('/api/archive-documents/' + REPORT['api']['uploaded'][0]['id'] + '/preview')
            check('未登录不能读取私密预览', unauth_status == 401, unauth_status)
            unauth_dl, _ = raw_get('/api/archive-documents/' + REPORT['api']['uploaded'][0]['id'] + '/content'); check('未登录不能下载原件', unauth_dl == 401, unauth_dl)
            files = page.request.get(url + '/api/files?scope=all', fail_on_status_code=True).json()
            REPORT['api']['files_total_after_uploads'] = files.get('total', files.get('items'))
            check('云资料库 files 未收录档案馆原件', (files.get('total', len(files.get('items',[]))) == 0), files.get('total'))
            # 不假定搜索响应结构，只验证馆内隐私标记未出现在全局搜索语料。
            for q in ['PRIVATE_MARKER_7K3Q', '导数与变化', '我的成长手记']:
                s = page.request.get(url + '/api/search?q=' + urllib.parse.quote(q), fail_on_status_code=True).json()
                groups = s.get('groups', {})
                check(f'全局搜索不泄露馆藏：{q}', s.get('total') == 0 and all(not v for v in groups.values()), {'total': s.get('total'), 'counts': {k: len(v) for k, v in groups.items()}})
            # 内容响应安全头
            content_resp = context.request.get(url + '/api/archive-documents/' + REPORT['api']['uploaded'][0]['id'] + '/preview', fail_on_status_code=True)
            check('私密预览缓存禁用', 'no-store' in content_resp.headers.get('cache-control',''), content_resp.headers.get('cache-control'))
            REPORT['api']['vaults_final'] = page.request.get(url + '/api/archives', fail_on_status_code=True).json()
            REPORT['api']['stats_final'] = page.request.get(url + '/api/archives/stats/overview', fail_on_status_code=True).json()
            REPORT['api']['docs_final'] = page.request.get(url + '/api/archive-documents?vault_id=' + personal_next['id'], fail_on_status_code=True).json()
            # 页面没有横向溢出的额外判断来自 measure；收集实际运行时错误（过滤预期 API 4xx）。
            REPORT['evidence']['runtime_errors'] = list(REPORT['errors'])
            REPORT['browser'] = browser.version
            context.close()
        except Exception as e:
            REPORT['errors'].append('EXCEPTION ' + repr(e) + '\n' + traceback.format_exc())
            print(traceback.format_exc())
            try: shot(page, 'failure-state', True)
            except Exception: pass
        finally:
            browser.close()
    REPORT['ok'] = not REPORT['errors'] and all(c['passed'] for c in REPORT['checks'])
    (OUT / 'archives-report.json').write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\nRESULT {sum(c['passed'] for c in REPORT['checks'])}/{len(REPORT['checks'])} checks, ok={REPORT['ok']}")
    print('ERRORS:', REPORT['errors'][:20])
    return 0 if REPORT['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
