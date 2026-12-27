import json
from copy import deepcopy
import pytest
from gaussianart import LLMConfig, OpenAIPlanner, plan_design, PlannerError
from gaussianart.cli import main
from test_planner import mock, answer, STATIC

OUTLINE={'title':'Staged orbit','duration':4,'layers':[
    {'kind':'torus','brief':'Blue primary ring','moving':True,'weight':2},
    {'kind':'sphere','brief':'Small golden point at centre','moving':False,'weight':1}]}
RING={'geometry':{'type':'torus','radius':1,'tube_radius':.05,'count':1000},'style':{'color':'#22ccff','glow':.5},'animation':[{'type':'spin','turns':1}]}
STAR={'geometry':{'type':'sphere','radius':.15,'count':400},'style':{'color':'#ffcc33'}}

def config(url,mode='staged',**kw):
    return LLMConfig(url,'m',planning_mode=mode,**kw)

@pytest.mark.parametrize('response_mode',['prompt','json_object','json_schema'])
def test_staged_repairs_only_bad_layer(response_mode):
    invalid=deepcopy(STAR); invalid['geometry']['count']=4000
    with mock([answer(OUTLINE),answer(RING),answer(invalid),answer(STAR)]) as (url,req):
        r=plan_design('blue and gold',OpenAIPlanner(config(url,response_mode=response_mode)),quality='draft',motion='animated',seed=9)
        assert r.design['seed']==9 and r.scene.count==2400 and r.scene.animated
        assert r.attempts==4 and r.planning_mode=='staged'
        assert [x['stage'] for x in r.diagnostics]==['outline','layer_01','layer_02','layer_02']
        assert [x['status'] for x in r.diagnostics]==['ok','ok','budget','ok']
        assert r.design['layers'][0]=={'id':'layer_01',**RING}
        user=[json.loads(x[2]['messages'][1]['content']) for x in req]
        assert user[1]['max_gaussians_for_this_layer']==3333
        assert user[2]['max_gaussians_for_this_layer']==3000 # unused budget rolls forward
        assert user[2]==user[3] and 'failed validation' in req[3][2]['messages'][-1]['content']
        assert 'layer_01' not in req[2][2]['messages'][1]['content']
        if response_mode=='json_schema':
            schemas=[x[2]['response_format']['json_schema']['schema'] for x in req]
            assert schemas[0]['properties']['layers']['maxItems']==8
            assert schemas[1]['properties']['geometry']['properties']['type']['const']=='torus'
            assert 'animation' not in schemas[2]['properties'] and 'id' not in schemas[2]['properties']

@pytest.mark.parametrize('first',[answer('{}'),answer(STATIC,'length')])
def test_auto_fallback(first):
    with mock([first,answer(OUTLINE),answer(RING),answer(STAR)]) as (url,req):
        r=plan_design('art',OpenAIPlanner(config(url,'auto',attempts=1)),motion='animated')
        assert r.attempts==4 and r.planning_mode=='staged' and r.diagnostics[0]['stage']=='direct'
        assert r.diagnostics[0]['status']!='ok' and len(req)==4

def test_auto_no_fallback_on_http_error():
    with mock([(502,b'secret',{})]) as (url,req):
        with pytest.raises(PlannerError,match='HTTP 502'):
            plan_design('art',OpenAIPlanner(config(url,'auto')))
        assert len(req)==1

def test_outline_and_fragment_retry():
    invalid=deepcopy(OUTLINE); invalid['duration']=0
    missing=deepcopy(RING); del missing['geometry']['type']
    with mock([answer(invalid),answer(OUTLINE),answer(missing),answer(RING),answer(STAR,'length'),answer(STAR)]) as (url,req):
        r=plan_design('art',OpenAIPlanner(config(url)),motion='animated')
        assert r.attempts==6 and r.scene.count==2400
        assert [x['status'] for x in r.diagnostics]==['motion','ok','schema_or_geometry','ok','truncated','ok']

def test_static_and_revision():
    outline={'title':'still','duration':0,'layers':[{'kind':'sphere','brief':'star','moving':False}]}
    with mock([answer(outline),answer(STAR),answer(STATIC)]) as (url,req):
        p=OpenAIPlanner(config(url))
        r=plan_design('still',p,output_format='spz')
        assert not r.scene.animated and r.scene.count==400
        r=plan_design('revise',p,previous=r.design)
        assert r.planning_mode=='direct' and r.design==STATIC

def test_cli_no_partial_files_on_layer_failure(tmp_path,monkeypatch,capsys):
    with mock([answer(OUTLINE),answer(RING),answer('{}')]) as (url,req):
        for k,v in {'GS_ART_LLM_BASE_URL':url,'GS_ART_LLM_MODEL':'m','GS_ART_LLM_PLANNING_MODE':'staged','GS_ART_LLM_ATTEMPTS':'2'}.items(): monkeypatch.setenv(k,v)
        assert main(['generate','--prompt','art','--output',str(tmp_path/'a.glb')])==2
        assert len(req)==4 and not list(tmp_path.iterdir())
        assert 'layer_02 failed after 2 attempts' in capsys.readouterr().err

def test_staged_service():
    pytest.importorskip('fastapi'); pytest.importorskip('multipart'); pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    from gaussianart.service import create_app
    from test_service import TOKEN,AUTH,fields,post,poll
    with mock([answer(OUTLINE),answer(RING),answer(STAR)]) as (url,req):
        with TestClient(create_app(token=TOKEN,planner=OpenAIPlanner(config(url)))) as c:
            f=fields(); assert post(c,f).status_code==202
            s=poll(c,f['job_id']); assert s['status']=='completed',s
            assert s['result']['gaussian_count']==2400
            assert c.get('/v1/jobs/'+f['job_id']+'/result',headers=AUTH).content[:4]==b'glTF'
        assert len(req)==3

def test_config_env():
    c=LLMConfig.from_env({'GS_ART_LLM_BASE_URL':'http://localhost:1/v1','GS_ART_LLM_MODEL':'m','GS_ART_LLM_PLANNING_MODE':'staged'})
    assert c.planning_mode=='staged'
    with pytest.raises(PlannerError,match='planning mode'): config('http://localhost:1/v1','bad')

def test_missing_type_in_direct_repaired():
    bad=deepcopy(STATIC); del bad['layers'][0]['geometry']['type']
    with mock([answer(bad),answer(STATIC)]) as (url,req):
        r=plan_design('art',OpenAIPlanner(config(url,'direct')))
        assert r.attempts==2

def test_japanese_text_stage_and_trace(capsys):
    from gaussianart.text import font_status
    if not font_status()['sans_jp']: pytest.skip('Noto Japanese font not installed')
    outline={'title':'文字','duration':4,'layers':[{'kind':'text','brief':'夢 in gold','moving':False}, {'kind':'torus','brief':'blue ring','moving':True}]}
    lettering={'geometry':{'type':'text','text':'夢','size':.5,'count':600},'style':{'color':'#ffcc33'}}
    with mock([answer(outline),answer(lettering),answer(RING)]) as (url,req):
        r=plan_design('夢',OpenAIPlanner(config(url,trace=True)),motion='animated')
        assert r.scene.count==2600 and r.scene.animated and r.design['layers'][0]['geometry']['text']=='夢'
        out=capsys.readouterr().err
        assert 'outline attempt 1: request' in out and 'layer_02 attempt 1: ok' in out and '夢' not in out
