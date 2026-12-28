import hashlib
import importlib.util
import json
import threading
import time
import uuid
from pathlib import Path
import pytest
pytest.importorskip('fastapi')
pytest.importorskip('httpx')
pytest.importorskip('multipart')
from fastapi.testclient import TestClient
from gaussianart import load_design, LLMConfig, OpenAIPlanner
from gaussianart.service import create_app, MAX_PROMPT, MAX_BODY
from test_planner import mock, answer, ANIMATED, STATIC

TOKEN='service-key-'+'x'*32
AUTH={'Authorization':'Bearer '+TOKEN}

class Planner:
    config=LLMConfig('http://localhost:1/v1','fake',attempts=1,stream=False)
    def __init__(self,design=ANIMATED,block=None): self.design=design; self.block=block; self.called=threading.Event(); self.count=0
    def complete(self,messages):
        self.count+=1; self.called.set()
        if self.block is not None: self.block.wait(5)
        return json.dumps(self.design)

def fields(**kw): return dict(model='gaussianart-animated',prompt='青い光',**kw)
def post(c,f,key=None): return c.post('/v1/jobs',data=f,headers={**AUTH,**({'Idempotency-Key':key} if key is not None else {})})
def poll(c,id):
    for _ in range(300):
        r=c.get('/v1/jobs/'+id,headers=AUTH); assert r.status_code==200
        s=r.json()
        if s['status'] in ('completed','failed','cancelled'): return s
        time.sleep(.01)
    pytest.fail('job did not finish')

def test_contract_and_real_mock_http():
    with mock([answer(ANIMATED)]) as (url,requests):
        with TestClient(create_app(token=TOKEN,planner=OpenAIPlanner(LLMConfig(url,'m',stream=False)))) as c:
            assert c.get('/health').json()=={'status':'ok'}
            assert c.get('/v1/info').status_code==401
            info=c.get('/v1/info',headers=AUTH).json(); assert info['api']=='gaussiansplat.generator.v1' and info['job_id_policy']=='server'
            legacy=next(m for m in info['models'] if m['id']=='gaussianart-animated')
            assert {k:v for k,v in legacy.items() if k!='parameters'}=={'id':'gaussianart-animated','kind':'object','input':'text','format':'glb','mock':False,'noncommercial':False}
            assert legacy['parameters']['prompt']['required'] is True
            assert c.get('/v1/models',headers=AUTH).json()['items']==info['models']
            f=fields(seed='7'); key=str(uuid.uuid4()); r=c.post('/v1/jobs',files={k:(None,v) for k,v in f.items()},headers={**AUTH,'Idempotency-Key':key}); assert r.status_code==202,r.text; job_id=r.json()['id']
            assert uuid.UUID(job_id).version==4 and job_id!=key
            s=poll(c,job_id); assert s['status']=='completed',s
            assert s['result']['kind']=='object' and s['result']['format']=='glb'
            a=c.get('/v1/jobs/'+job_id+'/result',headers=AUTH); assert a.status_code==200
            assert a.content[:4]==b'glTF' and int(a.headers['content-length'])==len(a.content)
            assert s['result']['files']['content']=={'bytes':len(a.content),'sha256':hashlib.sha256(a.content).hexdigest()}
            assert post(c,f,key).json()==s and len(requests)==1
            assert post(c,{**f,'prompt':'different'},key).status_code==409
            for role in ('thumbnail','camera'): assert c.get('/v1/jobs/'+job_id+'/'+role,headers=AUTH).status_code==404
            assert c.delete('/v1/jobs/'+job_id,headers=AUTH).json()=={'deleted':job_id}
            assert c.get('/v1/jobs/'+job_id,headers=AUTH).status_code==404

@pytest.mark.parametrize('change',[{'prompt':''},{'prompt':'a'*(MAX_PROMPT+1)},{'quality':'bad'},{'seed':'-1'},{'seed':'9223372036854775808'},{'model':'idol'},{'job_id':'invalid'},{'url':'https://example.com'},{'api_key':'do-not-echo'}])
def test_invalid(change):
    with TestClient(create_app(token=TOKEN,planner=Planner())) as c:
        r=post(c,{**fields(),**change}); assert r.status_code==422 and 'do-not-echo' not in r.text

def test_body_duplicate_and_auth():
    with TestClient(create_app(token=TOKEN,planner=Planner())) as c:
        assert c.post('/v1/jobs',content=b'x'*(MAX_BODY+1),headers=AUTH).status_code==413
        assert c.post('/v1/jobs',data=fields(),headers={'Authorization':'Bearer wrong'}).status_code==401
        assert c.post('/v1/jobs',content=b'prompt=a&prompt=b',headers={**AUTH,'Content-Type':'application/x-www-form-urlencoded'}).status_code==422
        assert c.post('/v1/jobs',files={'image':('file','data')},headers=AUTH).status_code==422
        assert c.post('/v1/jobs',json=fields(),headers=AUTH).status_code==422

def test_cancel_running_and_queued():
    gate=threading.Event(); p=Planner(block=gate)
    with TestClient(create_app(token=TOKEN,planner=p)) as c:
        f,g=fields(),fields(); r=post(c,f); assert r.status_code==202; job_id=r.json()['id']; assert p.called.wait(2)
        r=post(c,g); assert r.status_code==202; second_id=r.json()['id']; assert second_id!=job_id
        try:
            for id in (job_id,second_id):
                path='/v1/jobs/'+id
                assert c.get(path+'/result',headers=AUTH).status_code==409
                assert c.post(path+'/cancel',json={},headers=AUTH).json()['status']=='cancelled'
            assert c.delete('/v1/jobs/'+job_id,headers=AUTH).status_code==409
        finally: gate.set()
        for _ in range(100):
            r=c.delete('/v1/jobs/'+job_id,headers=AUTH)
            if r.status_code==200: break
            time.sleep(.01)
        assert r.status_code==200 and p.count==1
        assert c.get('/v1/jobs/'+second_id+'/result',headers=AUTH).status_code==409

def test_failed_expiry():
    with TestClient(create_app(token=TOKEN,planner=Planner(design=STATIC),ttl=1)) as c:
        f=fields(); key=str(uuid.uuid4()); r=post(c,f,key); assert r.status_code==202; job_id=r.json()['id']
        s=poll(c,job_id); assert s['status']=='failed' and s['error']=='llm_failed' and s['result'] is None
        time.sleep(1.1)
        assert c.get('/v1/jobs/'+job_id,headers=AUTH).status_code==404
        r=post(c,f,key); assert r.status_code==202 and r.json()['id']!=job_id

def test_queue_limit():
    gate=threading.Event(); p=Planner(block=gate)
    with TestClient(create_app(token=TOKEN,planner=p)) as c:
        try:
            for _ in range(16): assert post(c,fields()).status_code==202
            assert post(c,fields()).status_code==429
        finally: gate.set()

def test_static_optional():
    with TestClient(create_app(token=TOKEN,planner=Planner(design=STATIC))) as c:
        f=fields(); f['model']='gaussianart-static'
        if importlib.util.find_spec('spz') is None:
            assert f['model'] not in [m['id'] for m in c.get('/v1/info',headers=AUTH).json()['models']]
            assert post(c,f).status_code==422
        else:
            r=post(c,f); assert r.status_code==202; job_id=r.json()['id']
            s=poll(c,job_id); assert s['status']=='completed',s
            a=c.get('/v1/jobs/'+job_id+'/result',headers=AUTH)
            assert a.content[:8]==b'NGSP\x04\0\0\0' and s['result']['format']=='spz'


def test_real_loopback_service():
    import socket
    import httpx
    import uvicorn
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    sock.bind(('127.0.0.1',0)); sock.listen(32)
    url=f'http://127.0.0.1:{sock.getsockname()[1]}'
    with mock([answer(ANIMATED)]) as (llm,requests):
        server=uvicorn.Server(uvicorn.Config(create_app(token=TOKEN,planner=OpenAIPlanner(LLMConfig(llm,'m',stream=False))),log_level='error',access_log=False,ws='none'))
        thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True); thread.start()
        try:
            for _ in range(200):
                if server.started: break
                time.sleep(.01)
            assert server.started
            with httpx.Client(base_url=url,headers=AUTH,timeout=5,trust_env=False) as c:
                assert c.get('/health').status_code==200
                f=fields(); r=post(c,f); assert r.status_code==202,r.text; job_id=r.json()['id']
                s=poll(c,job_id); assert s['status']=='completed',s
                r=c.get('/v1/jobs/'+job_id+'/result')
                assert r.content[:4]==b'glTF' and hashlib.sha256(r.content).hexdigest()==s['result']['files']['content']['sha256']
                assert len(requests)==1
        finally:
            server.should_exit=True; thread.join(5); sock.close()
        assert not thread.is_alive()


def test_seed_override():
    from gaussianart import plan_design
    r=plan_design('青い光',Planner(),motion='animated',seed=999)
    assert r.design['seed']==999
    assert ANIMATED.get('seed')!=999

@pytest.mark.parametrize('key', ['', 'x'*129, 'has space', 'a,b'])
def test_bad_idempotency_key(key):
    with TestClient(create_app(token=TOKEN,planner=Planner())) as c:
        assert post(c,fields(),key).status_code==422
        assert c.post('/v1/jobs',data=fields(),headers=[*AUTH.items(),('Idempotency-Key','a'),('Idempotency-Key','b')]).status_code==422


def test_server_id_and_concurrent_retry():
    from concurrent.futures import ThreadPoolExecutor
    gate=threading.Event(); p=Planner(block=gate)
    with TestClient(create_app(token=TOKEN,planner=p)) as c:
        try:
            f=fields(); key=str(uuid.uuid4())
            assert post(c,{**f,'job_id':key}).status_code==422
            assert c.get('/v2/info',headers=AUTH).status_code==404
            with ThreadPoolExecutor(max_workers=6) as pool:
                results=list(pool.map(lambda _:post(c,f,key),range(6)))
            assert all(r.status_code==202 for r in results)
            ids={r.json()['id'] for r in results}; assert len(ids)==1
            job_id=ids.pop(); assert uuid.UUID(job_id).version==4 and job_id!=key
            assert all(key not in r.text for r in results)
            assert p.called.wait(2)
            # A retry is accepted even when capacity is full.
            for _ in range(15): assert post(c,f).status_code==202
            assert post(c,f).status_code==429
            assert post(c,f,key).json()['id']==job_id
            assert post(c,{**f,'prompt':'different'},key).status_code==409
        finally: gate.set()


def test_idempotency_key_deleted_with_job():
    with TestClient(create_app(token=TOKEN,planner=Planner())) as c:
        key='retry-1'; f=fields(); r=post(c,f,key); assert r.status_code==202
        job_id=r.json()['id']; assert poll(c,job_id)['status']=='completed'
        for _ in range(100):
            r=c.delete('/v1/jobs/'+job_id,headers=AUTH)
            if r.status_code==200: break
            time.sleep(.01)
        assert r.status_code==200
        r=post(c,f,key); assert r.status_code==202 and r.json()['id']!=job_id
