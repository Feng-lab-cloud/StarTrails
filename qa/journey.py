"""Browser exercises use the product UI for all business writes. Fixtures configure loopback services only."""
from browser_audit import a,launch,record
import json, re

def check(p,url):
    a.edit('/settings',timezone='Asia/Shanghai',test_clock=a.day+'T20:00:00+08:00')
    a.configure();a.post('/ai/config',endpoint=a.primary,api_key=a.key)
    p.set_default_timeout(4000);errors=[];dialogs=[]
    p.on('pageerror',lambda e:errors.append(str(e)[:90]))
    def confirm(d):
        dialogs.append(d.message)
        if d.message.startswith('解除与'):d.accept()
        else:d.dismiss()
    p.on('dialog',confirm)
    main=p.locator('.atlas-panel main.atlas-content')
    dialog=p.get_by_role('dialog');inp=dialog.locator('input')
    def btn(s):return main.get_by_role('button',name=s,exact=True)
    def link(s):return main.get_by_role('link',name=s,exact=True)
    def shot(s):
        main.evaluate('el=>el.scrollTop=0');p.locator('.toast').first.wait_for(state='detached',timeout=5200);p.wait_for_timeout(200)
        p.screenshot(path=str(a.OUT/(s+'.png')),full_page=True,animations='disabled')
    def width(w):p.set_viewport_size({'width':w,'height':920 if w==1440 else 800})
    def save():
        dialog.get_by_role('button',name='保存',exact=True).click();dialog.wait_for(state='hidden')
    def nav(route):
        if main.count():
            p.locator('.atlas-panel button[data-home]').click()
            p.locator('.atlas-panel').wait_for(state='detached')
        p.locator(f'.atlas-map a[data-star="{route}"]').click()
        p.locator(f'.atlas[data-page="{route}"] main.atlas-content').wait_for()
    def follow(rid):
        main.locator(f'a[href="#/record?id={rid}"]').click()
        main.get_by_text('编号 '+rid,exact=True).wait_for()
    width(1440);p.goto(url);nav('today');btn('＋ 记成绩').wait_for();shot('first-run')
    btn('＋ 联系人').click();inp.nth(0).fill('小林');inp.nth(1).fill('同学');save();nav('today')
    for i,(name,day,score,full) in enumerate([('函数周测','2026-09-23','75','100'),('函数月考',a.day,'96','120')]):
        btn('＋ 记成绩' if not i else '＋ 录入成绩').click()
        for j,v in enumerate([a.subject,name,day,score,full,'函数']):inp.nth(j).fill(v)
        save();p.get_by_role('row').filter(has_text=name).wait_for()
    shot('grades');row=p.get_by_role('row').filter(has_text='函数月考');row.get_by_text('上传错题').click();p.locator('main select option:checked').filter(has_text='函数月考').wait_for(state='attached')
    assert p.get_by_placeholder('数学',exact=True).input_value()==a.subject
    assert p.get_by_placeholder('函数, 笔记').input_value()=='函数'
    p.get_by_role('checkbox',name='小林').check();p.locator('input[type=file]').first.set_input_files({'name':'函数错题.pdf','mimeType':'application/pdf','buffer':a.raw})
    a.cloud.mode='drop';btn('登记资料').click();btn('重试上传').wait_for();assert a.get(a.file)['state']=='failed'
    a.cloud.mode='ok';btn('重试上传').click();btn('删云端副本').wait_for();btn('删云端副本').click();assert 'v1' in dialogs[-1] and not any(x[0]=='DELETE' for x in a.cloud.calls)
    assert a.get(a.file)['state']=='synced';record('A03',failed_retry='synced',dismissed_delete=True,links=a.rel(a.get(a.file)))
    link('安排复习').click();dialog.wait_for();assert dialog.get_by_role('checkbox',name='函数错题.pdf').is_checked()
    inp.nth(0).fill('函数联合复习');inp.nth(2).fill('19:00');inp.nth(3).fill('19:45');dialog.get_by_role('checkbox',name=re.compile('小林')).check();save();btn('完成并记时长').click();inp.first.fill('40');dialog.locator('textarea').fill('第 3 题仍需重做');dialog.get_by_role('button',name='完成并记录',exact=True).click();dialog.wait_for(state='hidden');shot('calendar')
    ev=a.get(a.event);assert a.rel(ev)==['F-0001','G-0002','P-0001'] and ev['actual_minutes']==40 and ev['planned_minutes']==45
    link('日程详情').click();main.get_by_text('编号 E-0001',exact=True).wait_for()
    for rid in ('F-0001','E-0001','G-0002','E-0001','P-0001'):follow(rid)
    main.locator('a[href="#/record?id=E-0001"]').wait_for();record('A04-05',links=a.rel(ev),actual=ev['actual_minutes'],planned=ev['planned_minutes'],bidirectional=True)
    nav('people');follow('E-0001');link('编辑这条日程').click();dialog.locator('textarea').fill('第 3 题仍需重做，检查定义域');save();main.get_by_text('第 3 题仍需重做，检查定义域',exact=False).first.wait_for()
    assert a.rel(a.get(a.event))==['F-0001','G-0002','P-0001']
    record('B05',edited_from_person=True,note_updated=a.get(a.event)['note'].endswith('检查定义域'))
    nav('today');link('写今日复盘').wait_for();shot('today-1440');width(360);shot('today-360');link('写今日复盘').click()
    for rid,kind in [('R-0001','daily'),('R-0002','monthly')]:
        if kind=='monthly':width(1440);p.get_by_label('复盘类型').select_option('monthly')
        btn('生成复盘').click();main.get_by_text(rid,exact=True).first.wait_for()
        p.get_by_placeholder('今天最想记住的是什么？').fill(a.hand);btn('保存手写复盘').click();p.wait_for_timeout(250)
        before=len(a.cloud.calls);btn('预览 AI 请求').click();btn('取消').click();btn('预览 AI 请求').wait_for();assert len(a.cloud.calls)==before
        p.get_by_role('checkbox',name='得分率变化').uncheck();btn('预览 AI 请求').click();btn('确认发送这一份').click();p.get_by_text('模拟建议',exact=False).first.wait_for();assert len(a.cloud.calls)==before+1
        payload=json.loads(json.loads(a.cloud.calls[-1][2])['messages'][1]['content']);assert list(payload)==['stats']
        r=a.get('/reviews/'+rid);assert a.period(r)==[1,40,45] and r['user_text']==a.hand;shot(kind)
        record(rid,source=link('来源 E-0001').count(),stats=a.period(r),hand=True,cancel_requests=0,confirmed_requests=1,fields=list(payload),answer_visible=True)
    btn('确认转日程').click();assert a.tomorrow in dialogs[-1] and a.counts()['events']==1
    record('B03',previewed_date=a.tomorrow,cancelled=True)
    link('来源 E-0001').click();p.locator('main a[href*="F-0001"]').locator('..').get_by_text('解除关联').click();p.locator('main a[href*="F-0001"]').wait_for(state='detached');assert a.rel(a.get(a.file))==['G-0002','P-0001'];record('unlink',retained=a.rel(a.get(a.file)),errors=errors);assert not errors
    from app import db
    from app.services import mcp
    issued=a.post('/mcp/clients',name='回归客户端',scopes=['events','write'])
    conn=db.connect(a.db_path)
    try:
        def call(name,**fields):return mcp.execute_tool(conn,issued['token'],name,fields)[0]
        candidate=call('propose_event',title='核对计划',date=a.tomorrow)['candidate_id']
        nav('mcp');btn('确认写入').click();btn('确认写入').wait_for(state='detached')
        assert call('get_record',id='E-0002')['title']=='核对计划'
        a.post('/mcp/pending/'+candidate+'/confirm');assert a.counts()['events']==2
        record('M04',candidate=candidate,added=1,confirmed_in_browser=True,repeat_added=0,read_back=True,errors=errors);assert not errors
    finally:conn.close()
    nav('reviews');main.get_by_text('R-0001',exact=True).first.click();btn('重新生成（保留旧版）').click();btn('v1').click();btn('返回当前版本').wait_for()
    assert not btn('保存手写复盘').count() and not btn('确认转日程').count()
    btn('返回当前版本').click();btn('保存手写复盘').wait_for();assert p.get_by_placeholder('今天最想记住的是什么？').input_value()==a.hand
    record('B02 history',readonly=True,returned=True,hand=True,errors=errors);assert not errors

if __name__=='__main__':launch(check)
