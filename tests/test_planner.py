from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import pytest
from gaussianart import LLMConfig, OpenAIPlanner, PlannerError, plan_design, DesignError, load_design
from gaussianart.cli import main
from gaussianart.planner import MAX_RESPONSE

ROOT=Path(__file__).resolve().parents[1]
STATIC=load_design(ROOT/'examples/prism-garden.json')
ANIMATED=load_design(ROOT/'examples/celestial-helix.json')


def answer(design,finish='stop'):
    return {'choices':[{'finish_reason':finish,'message':{'content':json.dumps(design,ensure_ascii=False) if not isinstance(design,str) else design}}]}

@contextmanager
def mock(responses):
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            requests.append((self.path,self.headers.get('Authorization'),json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            obj=responses[min(len(requests)-1,len(responses)-1)]
            status,raw,extra=obj if isinstance(obj,tuple) else (200,json.dumps(obj).encode(),{})
            self.send_response(status)
            self.send_header('Content-Length',str(len(raw)))
            for k,v in extra.items(): self.send_header(k,v)
            self.end_headers(); self.wfile.write(raw)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    try: yield f'http://127.0.0.1:{server.server_port}/v1',requests
    finally: server.shutdown(); server.server_close(); thread.join()

@pytest.mark.parametrize('mode',['json_object','prompt','json_schema'])
def test_modes(mode):
    with mock([answer(ANIMATED)]) as (url,requests):
        config=LLMConfig(url,'test-model','secret',response_mode=mode,stream=False)
        result=plan_design('青い光',OpenAIPlanner(config),motion='animated')
        assert result.scene.animated and result.attempts==1
        path,key,body=requests[0]; assert path=='/v1/chat/completions' and key=='Bearer secret'
        assert body['model']=='test-model' and body['stream'] is False and 'reasoning_effort' not in body
        assert 'secret' not in repr(config)
        if mode=='prompt': assert 'response_format' not in body
        else: assert body['response_format']['type']==mode
        if mode=='json_schema': assert body['response_format']['json_schema']['strict'] is False
        assert '20000' in body['messages'][0]['content']


def test_repair_and_revision():
    invalid=deepcopy(STATIC); invalid['layers'][0]['style']['unknown']=True
    revised=deepcopy(STATIC); revised['title']='Revised'; revised['layers'][0]['style']['color']='#123456'
    with mock([answer(invalid),answer(revised)]) as (url,requests):
        r=plan_design('色を変えて',OpenAIPlanner(LLMConfig(url,'m',reasoning_effort='low',max_tokens=4096,token_field='max_completion_tokens',stream=False)),previous=STATIC,motion='static')
        assert r.attempts==2 and r.design==revised and STATIC['title']!='Revised'
        body=requests[1][2]; assert len(body['messages'])==3 and 'failed validation' in body['messages'][2]['content']
        assert json.loads(body['messages'][1]['content'])['previous_design']==STATIC
        assert body['reasoning_effort']=='low' and body['max_completion_tokens']==4096


def test_budget_and_motion_repair():
    big=deepcopy(STATIC); big['layers']=[{'id':'too_big','geometry':{'type':'sphere','radius':1,'count':50000},'style':{'color':'#ffffff'}}]
    with mock([answer(big),answer(ANIMATED),answer(STATIC)]) as (url,requests):
        r=plan_design('静止した作品',OpenAIPlanner(LLMConfig(url,'m',stream=False)),output_format='spz')
        assert r.attempts==3 and not r.scene.animated
        assert 'budget exceeded' in requests[1][2]['messages'][-1]['content']
        assert 'static output' in requests[2][2]['messages'][-1]['content']

@pytest.mark.parametrize('bad',['{"schema_version":1,"schema_version":1}', '```json\n{}\n```','{"bad": NaN}','{}','x'*262145])
def test_invalid_bounded(bad):
    with mock([answer(bad)]) as (url,requests):
        with pytest.raises(PlannerError,match='after 2 attempts'):
            plan_design('test',OpenAIPlanner(LLMConfig(url,'m',attempts=2,stream=False)))
        assert len(requests)==2

@pytest.mark.parametrize('response,match',[(answer(STATIC,'length'),'truncated'),({'choices':[]},'invalid OpenAI'),({'choices':[{'message':{'refusal':'no'}}]},'refused'),((401,b'super-secret',{}),'HTTP 401'),((200,b'x'*(MAX_RESPONSE+1),{}),'exceeds 1 MiB'),((302,b'',{'Location':'http://127.0.0.1:9/steal'}),'HTTP 302')])
def test_transport_errors(response,match):
    with mock([response]) as (url,requests):
        with pytest.raises(PlannerError,match=match) as e: plan_design('test',OpenAIPlanner(LLMConfig(url,'m','super-secret',stream=False)))
        assert len(requests)==1 and 'super-secret' not in str(e.value)

@pytest.mark.parametrize('url',['ftp://localhost/v1','http://example.com/v1','https://user:pass@localhost/v1','https://localhost/v1?key=x','https://localhost/v1#x','https://localhost:99999/v1'])
def test_bad_url(url):
    with pytest.raises(PlannerError): LLMConfig(url,'m',stream=False)


def test_config():
    c=LLMConfig.from_env({'GS_ART_LLM_BASE_URL':'http://192.0.2.1/v1','GS_ART_LLM_MODEL':'m','GS_ART_LLM_ALLOW_HTTP':'1'})
    assert c.allow_http and c.endpoint.endswith('/v1/chat/completions')
    with pytest.raises(PlannerError): LLMConfig.from_env({'GS_ART_LLM_ATTEMPTS':'999'})
    with pytest.raises(PlannerError): LLMConfig('https://localhost/v1','m',api_key='abc\nxyz',stream=False)


def test_cli_llm(tmp_path,monkeypatch,capsys):
    p=tmp_path/'art.glb'; next_p=tmp_path/'revised.glb'; prompt=tmp_path/'request.txt'; prompt.write_text('光の彫刻',encoding='utf-8')
    with mock([answer(STATIC),answer(ANIMATED)]) as (url,requests):
        monkeypatch.setenv('GS_ART_LLM_STREAM','0'); monkeypatch.setenv('GS_ART_LLM_BASE_URL',url); monkeypatch.setenv('GS_ART_LLM_MODEL','m'); monkeypatch.setenv('GS_ART_LLM_API_KEY','super-secret')
        args=['generate','--prompt-file',str(prompt),'--output',str(p)]
        assert main(args)==0
        design=Path(str(p)+'.design.json'); report=Path(str(p)+'.report.json')
        assert p.read_bytes()[:4]==b'glTF' and load_design(design)==STATIC
        meta=json.loads(report.read_text()); assert meta['prompt']=='光の彫刻' and meta['attempts']==1 and 'super-secret' not in report.read_text()
        assert main([*args,'--no-overwrite'])==2 and len(requests)==1
        assert main(['revise','--design',str(design),'--prompt','動かす','--motion','animated','--output',str(next_p)])==0
        assert load_design(Path(str(next_p)+'.design.json'))==ANIMATED and load_design(design)==STATIC
        assert len(requests)==2
        assert 'super-secret' not in capsys.readouterr().out


def test_cli_failure_no_art(tmp_path,monkeypatch):
    p=tmp_path/'fail.glb'
    with mock([answer('{}')]) as (url,requests):
        monkeypatch.setenv('GS_ART_LLM_STREAM','0'); monkeypatch.setenv('GS_ART_LLM_BASE_URL',url); monkeypatch.setenv('GS_ART_LLM_MODEL','m'); monkeypatch.setenv('GS_ART_LLM_ATTEMPTS','1')
        assert main(['generate','--prompt','test','--output',str(p)])==2
        assert not list(tmp_path.iterdir())


def test_no_network_on_bad_prompt():
    with mock([answer(STATIC)]) as (url,requests):
        planner=OpenAIPlanner(LLMConfig(url,'m',stream=False))
        for prompt in ('','x'*16385):
            with pytest.raises(DesignError): plan_design(prompt,planner)
        with pytest.raises(DesignError): plan_design('test',planner,output_format='spz',motion='animated')
        assert not requests


@pytest.mark.parametrize('legacy',['staged','auto'])
def test_legacy_modes_use_whole_design(legacy):
    with mock([answer(ANIMATED)]) as (url,requests):
        with pytest.warns(FutureWarning,match='using direct'):
            config=LLMConfig.from_env({'GS_ART_LLM_BASE_URL':url,'GS_ART_LLM_MODEL':'m',
                                       'GS_ART_LLM_STREAM':'0','GS_ART_LLM_PLANNING_MODE':legacy})
        assert config.planning_mode=='direct'
        result=plan_design('art',OpenAIPlanner(config),motion='animated')
        assert result.design==ANIMATED and result.planning_mode=='direct' and len(requests)==1
        assert result.diagnostics[0]['stage']=='direct'


@pytest.mark.parametrize('legacy',['staged','auto'])
def test_legacy_modes_no_fallback(legacy):
    with mock([answer('{}')]) as (url,requests):
        with pytest.warns(FutureWarning,match='using direct'):
            config=LLMConfig(url,'m',planning_mode=legacy,attempts=2,stream=False)
        with pytest.raises(PlannerError,match='after 2 attempts'):
            plan_design('art',OpenAIPlanner(config))
        assert len(requests)==2


def test_legacy_dotenv_and_cli(tmp_path,capsys):
    with mock([answer(ANIMATED)]) as (url,requests):
        (tmp_path/'.env').write_text(f'GS_ART_LLM_STREAM=0\nGS_ART_LLM_BASE_URL={url}\nGS_ART_LLM_MODEL=m\nGS_ART_LLM_PLANNING_MODE=staged\n')
        with pytest.warns(FutureWarning,match='using direct'):
            assert main(['generate','--prompt','art','--motion','animated','--output','art.glb'])==0
        report=json.loads((tmp_path/'art.glb.report.json').read_text())
        assert report['planning_mode']=='direct' and len(requests)==1
        assert report['diagnostics'][0]['stage']=='direct'


def test_direct_japanese_text_and_trace(capsys):
    from gaussianart.text import font_status
    if not font_status()['sans_jp']: pytest.skip('Noto Japanese font not installed')
    design=deepcopy(STATIC)
    design['layers']=[{'id':'letter','geometry':{'type':'text','text':'南無阿弥陀仏','size':.3,'count':1200},'style':{'color':'#ffcc33'}}]
    bad=deepcopy(design); del bad['layers'][0]['geometry']['type']
    with mock([answer(bad),answer(design)]) as (url,requests):
        result=plan_design('南無阿弥陀仏',OpenAIPlanner(LLMConfig(url,'m',trace=True,stream=False)))
        assert result.design==design and result.attempts==2
        assert result.scene.count==1200 and len(requests)==2
        out=capsys.readouterr().err
        assert 'direct attempt 1: request' in out and 'direct attempt 2: ok' in out and '南無阿弥陀仏' not in out


def test_invalid_legacy_mode():
    with pytest.raises(PlannerError,match='planning mode'):
        LLMConfig('http://localhost:1/v1','m',planning_mode='unknown',stream=False)


def test_legacy_service_whole_design():
    from fastapi.testclient import TestClient
    from gaussianart.service import create_app
    from test_service import TOKEN, AUTH, fields, post, poll
    with mock([answer(ANIMATED)]) as (url,requests):
        with pytest.warns(FutureWarning,match='using direct'):
            planner=OpenAIPlanner(LLMConfig(url,'m',planning_mode='auto',stream=False))
        with TestClient(create_app(token=TOKEN,planner=planner)) as c:
            f=fields(); r=post(c,f); assert r.status_code==202; job_id=r.json()['id']
            result=poll(c,job_id); assert result['status']=='completed',result
            assert c.get('/v1/jobs/'+job_id+'/result',headers=AUTH).content[:4]==b'glTF'
        assert len(requests)==1
