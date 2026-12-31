"""Headless checks against a disposable local ASGI server and test database."""
import os, threading, time, socket, json, re
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
import audit as a

if os.name=='nt':
    os.environ.setdefault('HOMEDRIVE',Path.home().drive or 'C:')
    os.environ.setdefault('TEMP',str(a.DIR))

root=a.DIR/'browser'
ui={};out=a.OUT/'ui.json'
def record(name,**kw):
    ui[name]=kw;print(name,kw,flush=True);out.write_text(json.dumps(ui,ensure_ascii=False,indent=2),encoding='utf8')

def browser_check(page,url):
    p=page;p.set_default_timeout(3500);errors=[];dialogs=[]
    p.on('pageerror',lambda e:errors.append(str(e)[:80]))
    def cancel(d):dialogs.append(d.message);d.dismiss()
    p.on('dialog',cancel)
    def nav(route):
        p.goto(url+'/#/'+route);p.wait_for_timeout(360)
    def shot(name,full=True):p.screenshot(path=str(a.OUT/(name+'.png')),full_page=full,animations='disabled')
    def overflow():return p.evaluate('document.documentElement.scrollWidth-innerWidth')
    def btn(text):return p.get_by_role('button',name=text,exact=True)
    def meteor():return p.locator('.shoot').evaluate_all('nodes=>nodes.map(n=>[getComputedStyle(n).animationName,getComputedStyle(n).left,getComputedStyle(n).animationDelay])')
    def width(w):p.set_viewport_size({'width':w,'height':920 if w>400 else 800});p.wait_for_timeout(100)
    width(1440);nav('today');shot('empty');record('A01',empty=a.counts())
    a.seed_data();p.reload();p.wait_for_timeout(400);shot('today-1440');anim=meteor();p.emulate_media(reduced_motion='reduce');reduced=meteor();p.emulate_media(reduced_motion='no-preference');a.edit('/settings',reduce_motion=True);p.reload();p.wait_for_timeout(350);record('B06 motion',normal=anim,system=reduced,app=meteor())
    nav('grades');shot('grades');btn('删除').first.click();p.wait_for_timeout(120);record('A03 grade actions',arrange=p.get_by_role('link',name='安排复习').count(),upload=p.get_by_role('link',name='上传错题').count(),delete=dialogs[-1:] );p.keyboard.press('Escape')
    nav('calendar');shot('calendar-1440');new=p.get_by_role('button',name=re.compile('新建日程')).first;new.focus();p.keyboard.press('Enter');dialog=p.get_by_role('dialog');dialog.wait_for();focus=dialog.evaluate('(d)=>d.contains(document.activeElement)');pick='资料' in dialog.inner_text();p.keyboard.press('Escape');closed=dialog.count()==0
    dialog.wait_for(state='detached');returned=new.evaluate('n=>n===document.activeElement');assert focus and returned
    before=a.counts()['events'];p.keyboard.press('Enter');dialog.wait_for();dialog.locator('input[required]').first.focus();p.keyboard.type('Keyboard');dialog.get_by_role('button',name='保存').focus();p.keyboard.press('Enter');p.wait_for_timeout(240);record('B06 keyboard',focus_inside=focus,escape=closed,returned=returned,saved=a.counts()['events']-before,material_picker=pick)
    a.restore();p.reload();p.wait_for_timeout(450);btn('回到今天').click();btn('删除').first.click();p.wait_for_timeout(120);record('B05 calendar',prompt=dialogs[-1:]);p.keyboard.press('Escape')
    nav('people');btn('删除').first.click();record('A05 people',event_link=p.locator('main a[href*="E-0001"]').count(),prompt=dialogs[-1:]);p.keyboard.press('Escape')
    nav('search?q=函数');hit=p.get_by_text(re.compile('编号 E-0001')).first;tab=hit.evaluate('(n)=>!!n.closest("button,a,[tabindex]")');hit.click();p.wait_for_timeout(270);record('X search',exact=p.url.endswith('record?id=E-0001') and '函数联合复习' in p.locator('main').inner_text(),keyboard=tab)
    nav('files');btn('版本与关联').first.click();p.wait_for_timeout(180);snap=len(dialogs);n=len(a.cloud.calls);btn('删云端副本').first.click();p.wait_for_timeout(250);record('X remote delete',dialogs=len(dialogs)-snap,modal=dialog.count(),deleted=any(x[0]=='DELETE' for x in a.cloud.calls[n:]));p.keyboard.press('Escape')
    a.post('/ai/config',endpoint=a.primary,api_key=a.key)
    for rid in ['R-0001','R-0002']:
        nav('ai');p.locator('main select').first.select_option(rid);btn('生成逐字段预览').click();btn('确认发送这一份').click();p.wait_for_timeout(350);displayed='模拟建议' in p.locator('main').inner_text();nav('reviews');p.get_by_text(rid,exact=True).first.click();p.wait_for_timeout(270);text=p.locator('main').inner_text();record('C02 '+rid,ai_shown=displayed,review_shown='模拟建议' in text,actions=p.locator('main button').all_inner_texts(),source_links=p.locator('main a[href*="E-0001"]').count());shot('review-'+rid)
    a.post('/ai/clear-all');a.post('/sample/load');btn('虚构示例').click();p.wait_for_timeout(300);record('X sample review',real_review='R-0001' in p.locator('main').inner_text());btn('我的数据').click()
    a.api('DELETE','/cloud/config');a.post('/files',name='very-long-name-'+('abcdef'*23)+'.pdf',content_base64=a.encoded(a.raw))
    for i in range(32):a.post('/people',name=f'测试同学{i:02}',relation='同学')
    for w in (1440,360):
        width(w);stats={}
        for route in ['today','calendar','files','people','reviews','grades','mcp','ai','search?q=函数','settings']:
            nav(route);stats[route]=overflow()
            if route=='calendar':
                cells=p.locator('button.cal-cell');smallest=cells.evaluate_all('nodes=>Math.min(...nodes.map(n=>n.getBoundingClientRect().width))')
                grid=p.locator('.cal-grid').bounding_box();panel=p.locator('.day-panel').bounding_box()
                stacked=panel['y']>=grid['y']+grid['height']
                record('B06 calendar '+str(w),min_cell_width=smallest,stacked=stacked,selected=p.locator('.cal-cell.sel').get_attribute('aria-label'))
                assert smallest>=36 and stacked==(w==360)
            if route=='reviews':p.get_by_text('R-0001',exact=True).first.click();p.wait_for_timeout(150);stats['review_detail']=overflow()
            if route=='people':
                overlap=p.locator('main svg text').evaluate_all('a=>{const b=a.map(n=>n.getBoundingClientRect());return b.filter((n,i)=>b.slice(i+1).some(m=>n.left<m.right&&m.left<n.right&&n.top<m.bottom&&m.top<n.bottom)).length}')
                record('B06 graph '+str(w),labels=p.locator('main svg text').count(),overlap=overlap,list_items=p.locator('main .person-card').count());p.locator('main svg').first.evaluate("n=>n.scrollIntoView({block:'center'})");p.wait_for_timeout(180);shot(f'people-{w}',False)
            if (w==360 and route in ('today','calendar','reviews','files')) or (w==1440 and route=='files'):shot(f'{route}-{w}')
        record('B06 '+str(w),overflow=stats)
        assert not any(stats.values())
    record('errors',errors=errors)
    assert not errors

def launch(check):
    with a.client('browser'):
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(a.c.app,host='127.0.0.1',port=port,log_level='error'))
        t=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);t.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='chrome',headless=True);record('browser',version=browser.version)
                try:check(browser.new_page(),f'http://127.0.0.1:{port}')
                finally:browser.close()
        finally:server.should_exit=True;t.join(4)

if __name__=='__main__':launch(browser_check)
