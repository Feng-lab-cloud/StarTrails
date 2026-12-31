"""Offline audit of Startrail. All endpoints and data stores are temporary loopback fixtures."""
from pathlib import Path
from contextlib import contextmanager
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from concurrent.futures import ThreadPoolExecutor
from reportlab.pdfgen.canvas import Canvas
import base64, io, json, os, secrets, sqlite3, subprocess, sys, tempfile, threading, time, socket
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'qa' / ('results-' + (sys.argv[1] if len(sys.argv)>1 else 'rerun'))
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT/'backend'))
# Windows can keep a just-closed SQLite handle locked during interpreter exit;
# the disposable fixture must not turn a completed run into a shutdown traceback.
tmp = tempfile.TemporaryDirectory(prefix='startrail-check-', ignore_cleanup_errors=True)
DIR = Path(tmp.name)
os.environ.update(STARTRAIL_DATA_DIR=str(DIR), NO_PROXY='127.0.0.1,localhost', no_proxy='127.0.0.1,localhost')
from app.main import create_app
from app.services import ai
from app import credentials
sys.path.insert(0, str(ROOT/'backend'/'tests'))
from fake_vault import FakeVault
credentials.win32cred = FakeVault()

results = {}
def log(k, **kw):
    results[k] = kw
    (OUT/'observations.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print(k,kw,flush=True)

def dump(v): return json.dumps(v,ensure_ascii=False)
def encoded(v): return base64.b64encode(v).decode()
def pdf(n):
    b=io.BytesIO(); p=Canvas(b,pageCompression=0); p.drawString(50,700,f'FILE_PRIVATE_42 v{n}'); p.showPage(); p.save(); return b.getvalue()
raw=pdf(1); raw2=pdf(2)
key,seckey,password=[secrets.token_hex(18) for _ in range(3)]
markers=['小林','NOTE_PRIVATE_42','qa42@example.invalid','FILE_PRIVATE_42',encoded(raw)]
class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def serve(self):
        st=self.server
        body=self.rfile.read(int(self.headers.get('content-length',0)))
        auth=self.headers.get('Authorization','')
        st.calls.append((self.command,self.path,body,auth in ('Bearer '+key,'Basic '+encoded(('qa:'+password).encode()))))
        if st.mode=='drop': self.close_connection=True; return
        data=b''; status=200
        if st.mode=='redirect':
            self.send_response(302); self.send_header('Location',secondary+'/redirected'); self.end_headers(); return
        if self.command=='POST':
            if st.mode=='deny': status=401; data=self.headers.get('Authorization','').encode()
            elif st.mode=='bad': data=b'{}'
            else: data=dump({'choices':[{'message':{'content':'模拟建议：复习已持续 99 分钟'}}]}).encode()
        if self.command=='GET': data=st.store.get(self.path,b'')+(b'x' if st.mode=='bad' else b'')
        if self.command=='PUT': st.store[self.path]=body;status=201
        if self.command=='DELETE': st.store.pop(self.path,None);status=204
        self.send_response(status);self.send_header('Content-Length',str(len(data)));self.end_headers(); self.wfile.write(data)
    do_POST=do_MKCOL=do_GET=do_PUT=do_PROPFIND=do_DELETE=serve

def fixture():
    server=ThreadingHTTPServer(('127.0.0.1',0),Fixture);server.store={};server.mode='ok';server.calls=[]
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server, f'http://127.0.0.1:{server.server_port}'
cloud,primary=fixture(); peer,secondary=fixture()
day='2026-09-30';month='2026-09';tomorrow='2026-10-01';subject='数学';hand='保留我的思路'
real='/stats?scope=real';event='/events/E-0001';person='/people/P-0001';file='/files/F-0001';daily='/reviews/R-0001';monthly='/reviews/R-0002'

@contextmanager
def client(folder):
    global c,db_path
    path=DIR/folder;db_path=path/'startrail.db'
    with TestClient(create_app(db_path,path),base_url='http://127.0.0.1:8000',raise_server_exceptions=False) as c: yield

def req(method,path,**kw): return c.request(method,'/api'+path,**kw)
def api(method,path,**kwargs):
    r=req(method,path,**kwargs)
    if r.status_code>=400: raise RuntimeError((method,path,r.status_code, r.json().get('error',{}).get('code') if r.status_code!=500 else 'internal'))
    return r.json()
def get(path,**p): return api('GET',path,params=p) if p else api('GET',path)
def post(path,**p): return api('POST',path,json=p)
def edit(path,**p): return api('PATCH',path,json=p)
def gen(period): return post('/reviews/generate',kind='daily' if len(period)==10 else 'monthly',period=period)['review']
def counts():return get(real)['counts']
def period(r):return [r['snapshot'][k] for k in ('completed_count','actual_minutes','planned_minutes')]
def rel(rec):return sorted(l['other_id'] for l in rec['links'])
def configure():post('/cloud/config',url=primary+'/dav',username='qa',password=password)
def backup():return get('/backup/export')
def restore():post('/backup/restore',payload=seed,mode='replace')
def grades():return get('/grades/overview',subject=subject,term=term)
def base():
    global term,seed
    edit('/settings',timezone='Asia/Shanghai',test_clock=day+'T20:00:00+08:00')
    zero=counts();post('/sample/load');sample=get('/stats?scope=sample')['counts']
    log('A01',empty=zero,after_sample=counts(),sample=sample,search_real=get('/search',scope='real',q='数学')['total'],today=get('/today',scope='real')['summary'])
    post('/sample/clear')
    # Empty test library after checking sample state.

def seed_data():
    global term,seed
    edit('/settings',timezone='Asia/Shanghai',test_clock=day+'T20:00:00+08:00')
    for d,name,score,full in [('2026-09-23','函数周测',75,100),(day,'函数月考',96,120)]:
        g=post('/grades',subject=subject,exam_date=d,exam_name=name,score=score,full_score=full,tags=['函数'])
    term=g['term'];post('/grades/goals',subject=subject,term=term,target_rate=85)
    ov=grades();log('A02',points=[[p['id'],p['score_rate'],p['delta_pp']] for p in ov['points']],gap=ov['gap_to_goal_pp'])
    p=post('/people',name=markers[0],contact=markers[2],private_note=markers[1],relation='同学',next_follow_up=tomorrow)
    configure();f=post('/files',name='函数错题.pdf',mime='application/pdf',content_base64=encoded(raw),grade_id=g['id'],person_ids=[p['id']]);dl=req('GET',file+'/download')
    log('A03',id=f['id'],subject=f['subject'],tags=f['tags'],linked=rel(f),state=f['state'],verified=bool(f['versions'][0]['verified_at']),source=dl.headers.get('X-File-Source'),same=dl.content==raw)
    ev=post('/events',title='函数联合复习',date=day,start_time='19:00',end_time='19:45',grade_id=g['id'],attendee_ids=[p['id']],material_ids=[f['id']])
    log('A04',id=ev['id'],links=rel(ev),planned=ev['planned_minutes'],subject=ev['subject'],tags=ev['tags'],file_links=rel(get(file)),follow_up=get(person)['next_follow_up'],graph=len(get('/people/graph')['nodes']))
    ev=post(event+'/complete',actual_minutes=40,note='第 3 题仍需重做')
    def matches(sub):return [i['id'] for i in get('/search',scope='real',date=day,person=p['id'],tag='函数',subject=sub)['groups']['events']]
    log('A05',timeline=len(get(person)['timeline']),day=get('/today',scope='real')['summary'],month=[e['id'] for e in get('/calendar/month',year=2026,month=9)['events']],matches=matches(subject),negative=matches('语文'),actual=grades()['actual_minutes'])
    for d in (day,month):
        r=gen(d);path='/reviews/'+r['id'];edit(path,user_text=hand);r=get(path)
        log('A06 '+d,id=r['id'],stats=period(r),source={i['key']:i['record_ids'] for i in r['snapshot']['metrics']},handwriting=r['user_text']==hand,export=hand in req('GET',path+'/export').text,parallel='不推断因果' in r['content'])
    seed=backup()

def boundaries():
    pre=counts();csv='日期,科目,测验名称,得分,满分,状态\n'+'\n'.join(day+',数学,'+s for s in ['函数月考,96,120,','加练,80,100,','加练,80,100,','选测,,100,缺考','负数,-1,100,','超分,121,120,','零,0,0,'])
    preview=post('/grades/import/preview',csv=csv);cancel=counts()==pre
    pv=post('/grades/import/preview',csv=csv);post('/grades/import/commit',batch_id=pv['batch_id'],lines=[r['line'] for r in pv['rows'] if r['selected_by_default']]);log('B01',summary=pv['summary'],cancel=cancel,stats=grades()['stats'],trend_points=len(grades()['points']))
    restore();moved=post(event+'/reschedule',date=tomorrow)['event']
    flags=[get(x)['stale'] for x in (daily,monthly)]
    old=[post(x+'/regenerate')['review'] for x in (daily,monthly)]
    log('B02',moved=moved['id'],links=rel(moved),stale=flags,old=[period(r) for r in old],new=[period(gen(d)) for d in (tomorrow,'2026-10')],old_versions=[period(get(x+'/versions/1')) for x in (daily,monthly)],handwriting=all(r['user_text']==hand for r in old),grade=get('/grades/G-0002')['exam_date'])
    restore();sug='/reviews/suggestions/'+str(get(daily)['suggestions'][0]['id']);post(sug+'/dismiss');after=counts()['events'];restore();acc=post(sug+'/confirm');post(sug+'/confirm');n=counts()['events']
    post('/events',title='漏做',kind='task',date=day);rr=post(daily+'/regenerate')['review']['snapshot']
    log('B03',dismiss_events=after,after_confirm_twice=n,task=acc['event']['date'],missing=len(rr['missing']),tomorrow=len(rr['tomorrow_plan']),minutes=rr['actual_minutes'])
    restore();cloud.mode='drop';v2=post(file+'/versions',content_base64=encoded(raw2))['versions'][-1];attempts=[v2['state']]
    for mode in ('bad','ok'):
        cloud.mode=mode;res=post(file+'/versions/'+str(v2['id'])+'/retry');attempts.append(res['versions'][-1]['state'])
    edit(event,material_ids=[])
    log('B04',states=attempts,versions=res['version_count'],v1=req('GET',file+'/download?version_id=1').content==raw,v2=req('GET',file+'/download').content==raw2,unlinked=rel(get(file)))
    restore();edit(event,note='更改备注');log('B05 edit',readback=get(event)['note']=='更改备注',timeline_has_note='更改备注' in dump(get(person)['timeline']),today_has_note='更改备注' in dump(get('/today')['timeline']))
    restore()

def backup_checks():
    restart=get(event);pack=backup();log('B05 restart',links=rel(restart),records=counts(),get_file=req('GET','/backup/file').status_code,post_file=req('POST','/backup/file').status_code)
    with client('copy'):
        post('/backup/restore',payload=pack,mode='replace');offline=req('GET',file+'/download').status_code;configure()
        log('B05 restore',same_tables=backup()['tables']==pack['tables'],links=rel(get(event)),restored=counts(),hand=get(daily)['user_text']==hand,offline=offline,cloud=req('GET',file+'/download').content==raw)
        sent=len(cloud.calls);blocked=req('DELETE',file+'/versions/1/remote');assert blocked.status_code==409 and len(cloud.calls)==sent
        log('B05 last copy',status=blocked.status_code,cloud_requests=len(cloud.calls)-sent,retained=raw in cloud.store.values())
        post('/events',title='合并后须保留',date=day);before=counts()['events'];resp=req('POST','/backup/restore',json={'mode':'merge','payload':pack});log('X merge',status=resp.status_code,before=before,after=counts()['events'],mode=resp.json().get('mode'))

def integrity():
    post('/sample/load');sg=get('/grades',scope='sample')['items'][0]['id'];sp=get('/people',scope='sample')['items'][0]['id']
    log('X scope',sample_search=get('/search',scope='sample',q='保留我的思路')['total'],sample_reviews=len(get('/reviews',scope='sample')['items']),sample_person=sp)
    prior=counts()
    a=req('POST','/events',json={'title':'混合日程','date':day,'attendee_ids':['P-0001',sp]})
    b=req('POST','/files',json={'name':'混合.pdf','content_base64':encoded(raw),'grade_id':sg})
    d=req('PATCH',event,json={'title':'改动标题','attendee_ids':[],'grade_id':sg})
    invalid=req('POST','/events',json={'title':'无效资料','date':day,'material_ids':['F-9999']})
    log('X atomic',before=prior,event=a.status_code,file=b.status_code,patch=d.status_code,missing_material=invalid.status_code,after=counts(),title_retained=get(event)['title']=='函数联合复习',original_links=rel(get(event)))
    restore()
    codes={}
    for head,v in [('Origin','https://example.invalid'),('Origin','http://127.0.0.1:8000'),('Origin','http://127.0.0.1:8001'),('Origin','https://127.0.0.1:8000'),('Referer','http://localhost:8001/'),('Host','example.invalid'),('Sec-Fetch-Site','cross-site')]:
        codes[head+' '+v]=req('PATCH','/settings',json={'reduce_motion':False},headers={head:v}).status_code
    log('X origin',statuses=codes)
    bad=req('POST','/grades',json={'score':key});log('X 422',status=bad.status_code,reflected=key in bad.text)
    api('DELETE','/cloud/config');r=req('DELETE',file+'/versions/1/remote');log('X disconnected-delete',status=r.status_code,state=get(file)['state'],remote_still_present=raw in cloud.store.values());configure();restore()

def external():
    def preview(rid='R-0001'):return post('/ai/previews',review_id=rid)
    def send(p,cmd='confirm'):return post('/ai/previews/'+p['id']+'/'+cmd)
    def has_secret(obj):return any(s in dump(obj) for s in (key,seckey,password))
    no_key=post('/ai/test')['ok'];post('/ai/config',endpoint=primary,api_key=key)
    failures={}
    for mode in ('drop','deny','bad'):
        cloud.mode=mode;out=send(preview());failures[mode]=[out['status'],has_secret(out)]
    cloud.mode='ok'
    with patch.object(ai,'_post_chat',side_effect=ai.AiCallError('超时')): failures['timeout_stub']=send(preview())['status']
    edit(daily,user_text=hand+'!');log('C01',no_key=no_key,failures=failures,stats=period(get(daily)),editable=get(daily)['user_text']==hand+'!')
    restore()
    n=len(cloud.calls);v=preview();send(v,'cancel');send(v);cancel=len(cloud.calls)-n
    for rid in ('R-0001','R-0002'):
        n=len(cloud.calls);v=preview(rid);out=send(v);send(v);sent=json.loads(cloud.calls[-1][2]);log('C02 '+rid,cancel=cancel,calls=len(cloud.calls)-n,matches=sent==v['request_body'],marker_hits=sum(x in dump(sent) for x in markers),response=out['status'],local=period(get('/reviews/'+rid)),adopted='99 分钟' in dump(get('/reviews/'+rid)))
    edit(daily,user_text='与'+markers[0]+'复习 '+markers[2]+' '+markers[1]);v=preview();n=len(cloud.calls);resp=req('POST','/ai/previews/'+v['id']+'/confirm');log('C02 free text',scanner=v['privacy']['leak_scan'],status=resp.status_code,calls=len(cloud.calls)-n,marker_hits=sum(m in cloud.calls[-1][2].decode() for m in markers) if len(cloud.calls)>n else 0)
    restore();post('/ai/config',api_key=seckey);ok=post('/ai/test')['ok'];public=[get('/ai/status'),get('/cloud/config')]
    with sqlite3.connect(db_path) as db:
        cols=db.execute('select * from integration_config').fetchall()
        plain=[x in str(cols) for x in (seckey,password)]
    log('C03',test_ok=ok,ai_webdav_plain=plain,public_leak=has_secret(public),backup_leak=has_secret(backup()))
    cfg=post('/ai/config',endpoint=secondary);test=post('/ai/test');log('C03 switch',needs_confirmation=cfg['needs_confirmation'],test=test['ok'],sent=len(peer.calls))
    post('/ai/clear');log('C03 cleared',test=post('/ai/test')['ok'])
    post('/ai/config',endpoint=primary,api_key=key);cloud.mode='redirect';peer.calls.clear();post('/ai/test');redirect_count=sum(i[-1] for i in peer.calls);cloud.mode='ok';peer.calls.clear()
    cloud.mode='redirect';req('GET',file+'/download');dav_redirect=sum(i[-1] for i in peer.calls);cloud.mode='ok';peer.calls.clear()
    post('/cloud/config',url=secondary);post('/cloud/probe');log('X credentials',ai_redirect_auth=redirect_count,webdav_redirect_auth=dav_redirect,webdav_on_change_auth=sum(i[-1] for i in peer.calls),http_ai_save=req('POST','/ai/config',json={'endpoint':'http://example.invalid'}).status_code,http_cloud_save=req('POST','/cloud/config',json={'url':'http://example.invalid'}).status_code)
    configure();post('/ai/config',endpoint=primary,api_key=key)
    who=post('/mcp/clients',name='restore',scopes=['grades']);pack=backup();post('/mcp/clients/'+who['id']+'/revoke');post('/ai/config',endpoint=secondary,api_key=seckey);post('/cloud/config',url=secondary,password=password)
    post('/backup/restore',payload=pack);log('X restore safe',ai_unchanged=get('/ai/status')['endpoint']==secondary,dav_unchanged=get('/cloud/config')['url']==secondary,still_revoked=get('/mcp/clients')['items'][0]['revoked'],excluded=pack['excluded_tables'],refused={k:req('POST','/backup/restore',json={'payload':{**pack,'tables':{**pack['tables'],k:[]}}}).status_code for k in ['mcp_clients','integration_config','ai_previews','mcp_pending']})
    post('/ai/clear-all');configure()

def mcp_test():
    read=['grades','events','people','reviews','files'];all_sc=read+['write']
    cl=post('/mcp/clients',name='QA stdio',scopes=read);cid='/mcp/clients/'+cl['id']
    with subprocess.Popen([sys.executable,str(ROOT/'backend/mcp_server.py'),'--db',str(db_path)],env={**os.environ,'STARTRAIL_MCP_TOKEN':cl['token']},text=True,encoding='utf-8',stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        seq=0
        def rpc(method,**params):
            nonlocal seq
            seq+=1; msg={'jsonrpc':'2.0','method':method,'params':params};nt=method.startswith('notifications/')
            if not nt: msg['id']=seq
            proc.stdin.write(dump(msg)+'\n');proc.stdin.flush()
            if nt:return
            response=json.loads(proc.stdout.readline());assert response['id']==seq and response['jsonrpc']=='2.0'
            return response['result']
        def call(name,**args):return json.loads(rpc('tools/call',name=name,arguments=args)['content'][0]['text'])
        def record(rid):return call('get_record',id=rid)
        def scope(values):edit(cid,scopes=values)
        def proposal(tool='propose_event',**kwargs):
            values={'title':'独立提议','date':tomorrow} if tool=='propose_event' else {'a_id':'G-0001','b_id':'P-0001','kind':'related'}
            x=call(tool,**{**values,**kwargs});return x.get('error') or ('/mcp/pending/'+x['candidate_id'])
        def decide(p,action='confirm'):
            r=req('POST',p+'/'+action);return r.json().get('status',r.status_code) if r.status_code<500 else r.status_code
        def totals():return [counts()['events'],len(backup()['tables']['links'])]
        hello=rpc('initialize',protocolVersion='2024-11-05',capabilities={},clientInfo={'name':'independent-qa','version':'1.0'})
        rpc('notifications/initialized');tools=[x['name'] for x in rpc('tools/list')['tools']]
        res=call('search_records',query='函数');ev=record('E-0001');trend=call('grade_trends',subject=subject);sm=call('get_summary',date=day,month=month)
        log('M01',server=hello['serverInfo'],protocol=hello['protocolVersion'],tools=tools,ids=[i['id'] for i in res['results']],event=ev['id'],rate=trend['latest']['score_rate'],daily=sm['daily'],monthly=sm['monthly'],summary_has_source='E-0001' in dump(sm),private_leak=any(x in dump(record('P-0001')) for x in markers[1:3]))
        scope(['events','reviews','grades','files']);r=record('P-0001');reader=[record('E-0001'),record('R-0001'),call('get_summary',date=day),call('search_records',query='函数')];log('M02 name',matches=[i['id'] for i in call('search_records',query='小林')['results']]);scope(['events','reviews']);no_grade=call('grade_trends',subject=subject)
        scope(['grades','reviews','people']);reduced=record('R-0001');log('M02',person=r.get('error'),event=reader[0].get('id'),name_hit=markers[0] in dump(reader),grade=no_grade.get('error'),restricted_files_hit='函数错题.pdf' in dump(reduced),restricted_events_hit='函数联合复习' in dump(reduced))
        scope(read);log('M03 default',event=proposal(),link=proposal('propose_link'))
        scope(all_sc)
        for tool in ('propose_event','propose_link'):
            a=[totals()];p=proposal(tool);a.append(totals());reject=decide(p,'reject');a.append(totals());expire=decide(proposal(tool,ttl_seconds=0));a.append(totals());p=proposal(tool);accept=decide(p);a.append(totals());repeat=decide(p);a.append(totals());log('M03 '+tool,status=[reject,expire,accept,repeat],event_link_counts=a)
        p=proposal();scope(read);before=totals();status=decide(p);log('M04',result=status,unchanged=totals()==before)
        scope(all_sc);p=proposal();edit(cid,expires_at='2021-01-01T00:00:00Z');before=totals();status=decide(p);log('X client expired',result=status,unchanged=totals()==before);edit(cid,expires_at='')
        p=proposal(attendee_ids=['P-0001']);scope([x for x in all_sc if x!='people']);before=totals();status=decide(p);log('X revoke people',result=status,unchanged=totals()==before)
        scope(all_sc);p=proposal();scope([x for x in all_sc if x!='events']);before=totals();status=decide(p);log('X revoke events',result=status,unchanged=totals()==before)
        scope(all_sc);p=proposal();before=totals();bar=threading.Barrier(8)
        def racing(_):bar.wait(timeout=5);return decide(p)
        with ThreadPoolExecutor(max_workers=8) as pool:responses=list(pool.map(racing,range(8)))
        log('X concurrent',states=responses,added=totals()[0]-before[0])
        call('search_records',query=markers[1]);aud=get('/mcp/audit')['items'];log('M04 audit',rows=len(aud),required=all(x['at'] and x['tool'] and x['result'] for x in aud),token_leak=cl['token'] in dump(aud),private_note=markers[1] in dump(aud),key_leak=key in dump(aud),backup_token=cl['token'] in dump(backup()))
        proc.stdin.close();proc.wait(timeout=4);log('MCP stdio',exit=proc.returncode,token_logged=cl['token'] in proc.stderr.read())

if __name__=='__main__':
    print(sys.version)
    with client('empty'):base()
    with client('main'):
        seed_data();boundaries()
    with client('main'):backup_checks()
    with client('main'):
        integrity();external();mcp_test()
        restore();monthly_sugs=get(monthly)['suggestions'];sd='/reviews/suggestions/'+get(daily)['suggestions'][0]['id'];post(sd+'/dismiss');n=counts()['events'];r=req('POST',sd+'/confirm');log('B03 dismissed',status=r.status_code,added=counts()['events']-n)
        if monthly_sugs:
            r=req('POST','/reviews/suggestions/'+monthly_sugs[0]['id']+'/confirm');log('B03 monthly',status=r.status_code)
