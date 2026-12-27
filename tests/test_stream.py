import io
import json
import threading
import time
from contextlib import contextmanager
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from copy import deepcopy
from time import perf_counter
import pytest
from gaussianart import LLMConfig, OpenAIPlanner, PlannerError, plan_design
from gaussianart.planner import TruncatedResponse
from gaussianart.sse import read_completion
from gaussianart.cli import main
from test_planner import mock, ANIMATED
from test_staged import OUTLINE, RING, STAR


def event(obj):
    return b'data: '+json.dumps(obj,ensure_ascii=False).encode('utf-8')+b'\n\n'


def chunk(delta=None,finish=None):
    return event({'choices':[{'index':0,'delta':delta or {},'finish_reason':finish}]})

DONE=b'data: [DONE]\n\n'
STOP=chunk(finish='stop')
USAGE=event({'choices':[],'usage':{'prompt_tokens':100,'completion_tokens':40,'total_tokens':140}})


def stream(design, *, usage=True):
    text=json.dumps(design,ensure_ascii=False)
    return chunk({'role':'assistant'})+chunk({'reasoning_content':'PRIVATE_REASONING'})+b''.join(chunk({'content':text[i:i+17]}) for i in range(0,len(text),17))+STOP+(USAGE if usage else b'')+DONE


def reply(data, mime='text/event-stream'):
    return (200,data,{'Content-Type':mime})


@pytest.mark.parametrize('mode',['prompt','json_object','json_schema'])
def test_stream_direct(mode,capsys):
    design=deepcopy(ANIMATED); design['title']='青い光の彫刻'
    with mock([reply(stream(design))]) as (url,req):
        p=OpenAIPlanner(LLMConfig(url,'m',api_key='secret',response_mode=mode,stream=True,stream_usage=True,trace=True))
        r=plan_design('art',p,motion='animated')
        assert r.design==design and r.scene.animated
        body=req[0][2]; assert body['stream'] is True and body['stream_options']=={'include_usage':True}
        assert req[0][1]=='Bearer secret'
        if mode=='prompt': assert 'response_format' not in body
        else: assert body['response_format']['type']==mode
        d=r.diagnostics[0]
        assert d['stream'] and 0<=d['first_delta_seconds']<=d['ttft_seconds']<=d['llm_seconds']
        assert d['completion_tokens']==40 and d['total_tokens']==140
        assert d['content_bytes']==len(json.dumps(design,ensure_ascii=False).encode())
        output=capsys.readouterr().err
        assert 'GaussianArt stream:' in output and 'PRIVATE_REASONING' not in output and 'secret' not in output
        assert 'PRIVATE_REASONING' not in str(r.diagnostics)


def test_staged_stream_retries_only_layer():
    bad=deepcopy(STAR); bad['geometry']['count']=4000
    with mock([reply(stream(x)) for x in (OUTLINE,RING,bad,STAR)]) as (url,req):
        r=plan_design('art',OpenAIPlanner(LLMConfig(url,'m',planning_mode='staged',stream=True)),motion='animated',quality='draft')
        assert r.scene.count==2400 and len(req)==4
        assert [x['stage'] for x in r.diagnostics]==['outline','layer_01','layer_02','layer_02']
        assert [x['status'] for x in r.diagnostics]==['ok','ok','budget','ok']
        assert all(x['stream'] and x['completion_tokens']==40 for x in r.diagnostics)
        assert all('stream_options' not in x[2] for x in req)


def test_stream_staged_truncation():
    with mock([reply(stream(OUTLINE)),reply(chunk({'content':'{'},'length')),reply(stream(RING)),reply(stream(STAR))]) as (url,req):
        r=plan_design('art',OpenAIPlanner(LLMConfig(url,'m',planning_mode='staged',stream=True)),motion='animated')
        assert [x['status'] for x in r.diagnostics]==['ok','truncated','ok','ok']
        assert r.scene.count==2400


@pytest.mark.parametrize('data,match',[
    (chunk({'content':'{}'})+STOP,'before \\[DONE\\]'),
    (chunk({'content':'{}'})+DONE,'without a complete'),
    (chunk({'reasoning_content':'secret'})+STOP+DONE,'without a complete'),
    (chunk({'content':'{'},'length')+DONE,'truncated'),
    (chunk({'refusal':'secret'})+DONE,'refused'),
    (chunk({'tool_calls':[{}]})+DONE,'normal design'),
    (event({'error':{'message':'secret'}}),'streaming error'),
    (b'data: malformed\n\n','invalid OpenAI'),
    (chunk({'content':'{}'})+STOP+chunk({'content':'bad'})+DONE,'invalid OpenAI'),
    (b'data: '+b'x'*(1024*1024)+b'\n\n','limit'),
])
def test_stream_errors(data,match):
    with mock([reply(data)]) as (url,req):
        with pytest.raises(PlannerError,match=match) as ex:
            plan_design('art',OpenAIPlanner(LLMConfig(url,'m',planning_mode='auto',stream=True))) if 'truncated' not in match else OpenAIPlanner(LLMConfig(url,'m',stream=True)).complete([])
        assert 'secret' not in str(ex.value) and len(req)==1


def test_non_sse_rejected():
    with mock([reply(b'{}','application/json')]) as (url,req):
        with pytest.raises(PlannerError,match='text/event-stream'):
            OpenAIPlanner(LLMConfig(url,'m',stream=True)).complete([])
        assert len(req)==1


def test_multiline_crlf_and_comments():
    raw=b': keepalive\r\nevent: message\r\ndata: {"choices": [\r\ndata: {"delta":{"content":"{}"},"finish_reason":"stop"}]}\r\n\r\n'+DONE
    with mock([reply(raw)]) as (url,req):
        p=OpenAIPlanner(LLMConfig(url,'m',stream=True))
        assert p.complete([])=='{}' and 'completion_tokens' not in p.last_metrics


def test_stream_env_and_cli(tmp_path,monkeypatch):
    path=tmp_path/'art.glb'
    with mock([reply(stream(ANIMATED,usage=False))]) as (url,req):
        for k,v in {'GS_ART_LLM_BASE_URL':url,'GS_ART_LLM_MODEL':'m','GS_ART_LLM_STREAM':'true'}.items(): monkeypatch.setenv(k,v)
        assert main(['generate','--prompt','art','--motion','animated','--output',str(path)])==0
        meta=json.loads((tmp_path/'art.glb.report.json').read_text())
        assert meta['stream'] and meta['diagnostics'][0]['ttft_seconds'] is not None
        assert 'completion_tokens' not in meta['diagnostics'][0]
        monkeypatch.setenv('GS_ART_LLM_STREAM','maybe')
        with pytest.raises(PlannerError): LLMConfig.from_env()


def test_cancel_callback_during_receive():
    class Cancel(Exception): pass
    with mock([reply(stream(ANIMATED))]) as (url,req):
        calls=0
        def check():
            nonlocal calls
            calls+=1
            if calls==8: raise Cancel()
        p=OpenAIPlanner(LLMConfig(url,'m',stream=True))
        with pytest.raises(Cancel): p.complete([],check=check)
        assert calls==8 and len(req)==1


@contextmanager
def gated_http():
    """Send an event incrementally, pause, then allow another event without [DONE]."""
    first=threading.Event(); gate=threading.Event(); release=threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
            try:
                # Split within the UTF-8 sequence across writes.
                raw=chunk({'content':'青'})
                i=raw.index('青'.encode())+1
                self.wfile.write(raw[:i]); self.wfile.flush()
                self.wfile.write(raw[i:]); self.wfile.flush(); first.set()
                gate.wait(5)
                self.wfile.write(b': continue\n\n'); self.wfile.flush()
                release.wait(5)
            except OSError: pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    try: yield f'http://127.0.0.1:{server.server_port}/v1',first,gate
    finally: release.set(); gate.set(); server.shutdown(); server.server_close(); thread.join()


def test_service_cancel_while_stream_open():
    from fastapi.testclient import TestClient
    from gaussianart.service import create_app
    from test_service import TOKEN, AUTH, fields, post
    with gated_http() as (url,first,gate):
        p=OpenAIPlanner(LLMConfig(url,'m',stream=True))
        with TestClient(create_app(token=TOKEN,planner=p)) as c:
            f=fields(); assert post(c,f).status_code==202 and first.wait(2)
            path='/v1/jobs/'+f['job_id']
            assert c.post(path+'/cancel',json={},headers=AUTH).json()['status']=='cancelled'
            gate.set()
            # The server is still holding the stream open; worker can exit after next line.
            for _ in range(150):
                r=c.delete(path,headers=AUTH)
                if r.status_code==200: break
                time.sleep(.01)
            assert r.status_code==200


def test_stream_wire_limit(monkeypatch):
    import gaussianart.sse as sse
    monkeypatch.setattr(sse,'MAX_WIRE',50)
    class Response(io.BytesIO):
        headers=Message()
    Response.headers['Content-Type']='text/event-stream'
    with pytest.raises(PlannerError,match='limit'):
        read_completion(Response(b':'+b'x'*80+b'\n'),start=perf_counter(),metrics={})
