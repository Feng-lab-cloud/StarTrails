"""Regression cases for issues identified during the independent v0.3 audit."""
import base64
import secrets
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
from auth_client import ORIGIN, authenticated_client
from app import db, credentials
from app.main import create_app
from app.services import mcp,ai

TODAY='2026-09-30'


@pytest.fixture
def client(tmp_path):
    with authenticated_client(create_app(tmp_path/'fresh.db', tmp_path)) as c:
        yield c


def test_no_overwrite_on_ambiguous_restore(client):
    pack=client.get('/api/backup/export').json()
    assert client.post('/api/events',json=dict(title='keep',date=TODAY)).status_code==201
    for mode in ('merge','invalid'):
        assert client.post('/api/backup/restore',json=dict(payload=pack,mode=mode)).status_code==422
    for k in ['files','events']:
        broken=deepcopy(pack);del broken['tables'][k]
        assert client.post('/api/backup/restore',json=dict(payload=broken)).status_code==400
    assert client.get('/api/events/E-0001').json()['title']=='keep'


def test_restore_reused_version_number_keeps_both(client):
    def blob(b):return dict(name='text',content_base64=base64.b64encode(b).decode())
    client.post('/api/files',json=blob(b'one'))
    first=client.get('/api/backup/export').json()
    for content in (b'two',b'new-two'):
        assert client.post('/api/backup/restore',json=dict(payload=first)).is_success
        assert client.post('/api/files/F-0001/versions',json=blob(content)).is_success
        assert client.get('/api/files/F-0001/download').content==content
        if content==b'two':old=client.get('/api/backup/export').json()
    assert client.post('/api/backup/restore',json=dict(payload=old)).is_success
    assert client.get('/api/files/F-0001/download').content==b'two'


def test_cross_scope_failure_leaves_zero_objects(client,tmp_path):
    client.post('/api/sample/load')
    person=client.get('/api/people?scope=sample').json()['items'][0]['id']
    pack=client.get('/api/backup/export').json()['tables']
    assert client.post('/api/events',json=dict(title='mixed',date=TODAY,attendee_ids=[person])).status_code==400
    assert client.post('/api/files',json=dict(name='mixed',content_base64='eA==',person_ids=[person])).status_code==400
    assert client.get('/api/backup/export').json()['tables']==pack
    assert not list(tmp_path.rglob('*.bin'))


def test_local_origin_port_and_protocol(client):
    for origin in [ORIGIN.replace('8000','8001'),ORIGIN.replace('http:','https:')]:
        assert client.options('/api/settings',headers={'Origin':origin,'Access-Control-Request-Method':'PATCH'}).status_code==403
        assert client.patch('/api/settings',json={'reduce_motion':True},headers={'Origin':origin}).status_code==403
    assert client.patch('/api/settings',json={'reduce_motion':True},headers={'Origin':ORIGIN}).is_success


def test_vault_absent_fails_closed(client,monkeypatch):
    monkeypatch.setattr(credentials,'win32cred',None)
    value=secrets.token_hex(12)
    for path,values in [('ai',dict(endpoint=ORIGIN,api_key=value)),('cloud',dict(url=ORIGIN,password=value))]:
        r=client.post(f'/api/{path}/config',json=values)
        assert r.status_code==503 and value not in r.text
    assert not client.get('/api/ai/status').json()['key_set']
    assert not client.get('/api/cloud/config').json()['password_set']


def test_legacy_config_is_cleared_without_transmitting(client):
    conn=db.connect(client.app.state.db_path)
    try:
        conn.execute('INSERT OR REPLACE INTO integration_config(id,ai_key,vault_password,ai_confirmed_url,updated_at) VALUES (1,?,?,?,?)',
                     (secrets.token_hex(10),secrets.token_hex(10),ORIGIN,TODAY))
        conn.commit()
        db.init_db(conn)
        assert tuple(conn.execute('SELECT ai_key,vault_password,ai_confirmed_url FROM integration_config').fetchone())==('','','')
    finally:conn.close()


def test_old_review_cannot_change_current_body_or_schedule(client):
    client.post('/api/events',json=dict(title='example',date=TODAY))
    client.post('/api/events/E-0001/complete',json=dict(actual_minutes=40,note='第 3 题仍需重做'))
    report=client.post('/api/reviews/generate',json=dict(kind='daily',period=TODAY)).json()['review']
    suggest='/api/reviews/suggestions/'+report['suggestions'][0]['id']+'/confirm'
    review='/api/reviews/R-0001'
    assert client.patch(review,json=dict(content='edited',version=1)).is_success
    client.post('/api/events/E-0001/reschedule',json=dict(date='2026-10-01'))
    assert client.post(suggest).status_code==409
    assert client.post(review+'/regenerate').json()['changed']
    old=client.get(review+'?version=1').json()
    assert old['historical'] and old['content']=='edited' and old['suggestions']==[]
    assert client.patch(review,json=dict(content='edited',version=1)).status_code==409
    assert client.get(review).json()['content']!='edited'
    assert client.post(suggest).status_code==409


def test_failed_privacy_scan_stops_before_network(client,monkeypatch):
    client.post('/api/people',json=dict(name='stats'))
    client.post('/api/events',json=dict(title='example',date=TODAY,attendee_ids=['P-0001']))
    client.post('/api/reviews/generate',json=dict(kind='daily',period=TODAY))
    client.post('/api/ai/config',json=dict(endpoint=ORIGIN,api_key=secrets.token_hex(12)))
    preview=client.post('/api/ai/previews',json=dict(review_id='R-0001',fields=['stats'])).json()
    assert preview['privacy']['leak_scan']['status']=='failed'
    monkeypatch.setattr(ai,'_post_chat',lambda *a,**k:pytest.fail('unexpected network call'))
    assert client.post('/api/ai/previews/'+preview['id']+'/confirm').status_code==409


def test_ai_only_confirmed_fields_and_no_raw_strings(client,monkeypatch):
    marker='PRIVATE_TEST_01'
    client.post('/api/events',json=dict(title=marker,note=marker,date=TODAY))
    client.post('/api/reviews/generate',json=dict(kind='daily',period=TODAY))
    client.patch('/api/reviews/R-0001',json=dict(user_text=marker))
    client.post('/api/ai/config',json=dict(endpoint=ORIGIN,api_key=secrets.token_hex(12)))
    preview=client.post('/api/ai/previews',json=dict(review_id='R-0001',fields=['stats'])).json()
    assert preview['preview_fields']==['stats'] and marker not in str(preview['request_body'])
    sent=[]
    monkeypatch.setattr(ai,'_post_chat',lambda *a,**k:sent.append(a[2]) or '{"answer":"OK"}')
    path='/api/ai/previews/'+preview['id']+'/confirm'
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(r.is_success for r in pool.map(lambda i:client.post(path),range(4)))
    assert len(sent)==1 and marker not in sent[0]
    assert client.get('/api/reviews/R-0001').json()['user_text']==marker


def test_mcp_read_withdrawal_and_candidate_recheck(client):
    client.post('/api/people',json=dict(name='QA',private_note='hidden',contact='secret'))
    issued=client.post('/api/mcp/clients',json=dict(name='QA',scopes=['events','people','write'])).json()
    conn=db.connect(client.app.state.db_path)
    try:
        def call(name,**fields):return mcp.execute_tool(conn,issued['token'],name,fields)[0]
        assert call('search_records',query='hidden')['total']==0
        proposal=call('propose_event',title='QA',date=TODAY,attendee_ids=['P-0001'])
        client.patch('/api/mcp/clients/'+issued['id'],json=dict(scopes=['events','write']))
        assert not mcp.confirm_pending(conn,proposal['candidate_id'])['ok']
        assert conn.execute('SELECT COUNT(*) FROM events').fetchone()[0]==0
    finally:
        conn.close()
