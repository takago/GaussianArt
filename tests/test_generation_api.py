import hashlib
import importlib.util
import json
from pathlib import Path
import uuid
import pytest
pytest.importorskip('fastapi')
pytest.importorskip('httpx')
pytest.importorskip('multipart')
from fastapi.testclient import TestClient
from gaussianart import LLMConfig, OpenAIPlanner, PlannerError
from gaussianart.cli import main
from gaussianart.service import create_app
from test_service import TOKEN, AUTH, fields, post, poll
from test_circle import THEME
from test_planner import mock, answer, ANIMATED


def circle(**overrides):
    return dict({'model':'gaussianart-circle-animated',
                 'text':'南無阿弥陀仏','quality':'standard'}, **overrides)


def test_offline_circle_contract_and_cli(tmp_path):
    with TestClient(create_app(token=TOKEN,settings={})) as c:
        info=c.get('/v1/info',headers=AUTH).json()
        assert info['api']=='gaussiansplat.generator.v1'
        assert {m['id'] for m in info['models']}==({'gaussianart-circle-animated','gaussianart-circle-static'} if importlib.util.find_spec('spz') else {'gaussianart-circle-animated'})
        assert c.get('/v1/models',headers=AUTH).json()['items']==info['models']
        params=next(m['parameters'] for m in info['models'] if m['format']=='glb')
        assert params['text']['required'] and len(params['style']['enum'])==6
        assert 'prompt' not in params and 'reasoning_effort' not in params
        assert post(c,fields()).status_code==422
        assert post(c,circle(prompt='gold')).status_code==422
        f=circle(center_text='蓮'); key=str(uuid.uuid4()); r=c.post('/v1/jobs',files={k:(None,v) for k,v in f.items()},headers={**AUTH,'Idempotency-Key':key})
        assert r.status_code==202,r.text; job_id=r.json()['id']
        s=poll(c,job_id); assert s['status']=='completed',s
        assert s['result']['gaussian_count']<=20000 and s['result']['format']=='glb'
        data=c.get('/v1/jobs/'+job_id+'/result',headers=AUTH).content
        assert data[:4]==b'glTF'
        assert s['result']['files']['content']=={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        assert post(c,{**f,'style':'lotus','seed':'42','prompt':''},key).json()==s
        for change in ({'style':'cyber'},{'text':'光'},{'center_text':'夢'},{'repeat':'5'},{'seed':'43'},{'quality':'high'}):
            assert post(c,{**f,**change},key).status_code==409
        output=tmp_path/'same.glb'
        assert main(['circle','--text',f['text'],'--center-text','蓮','--quality','standard','--output',str(output)])==0
        assert data==output.read_bytes()


@pytest.mark.parametrize('change',[{'style':'x'},{'text':''},{'text':' '},{'text':'a'*65},{'text':'a\nb'},
    {'center_text':'a'*65},{'repeat':'0'},{'repeat':'65'},{'repeat':'1.5'},
    {'reasoning_effort':'low'},{'reasoning_effort':'max'},{'prompt':' '},
    {'api_key':'do-not-echo'},{'llm_model':'do-not-echo'},{'base_url':'do-not-echo'},
    {'llm_profile':'do-not-echo'},{'model':'gaussianart-other'}])
def test_reject_circle_parameters(change):
    with TestClient(create_app(token=TOKEN,settings={})) as c:
        r=post(c,circle(**change)); assert r.status_code==422 and 'do-not-echo' not in r.text


@pytest.mark.parametrize("effort", ["auto", "low"])
def test_service_fixed_effort(effort):
    with mock([answer(ANIMATED),answer(THEME),answer(ANIMATED)]) as (url,requests):
        Path('.env').write_text(f'GS_ART_LLM_STREAM=0\nGS_ART_LLM_BASE_URL={url}\nGS_ART_LLM_MODEL=private-model\nGS_ART_LLM_API_KEY=private-key\nGS_ART_LLM_REASONING_EFFORT={effort}\n')
        with TestClient(create_app(token=TOKEN)) as c:
            info=c.get('/v1/info',headers=AUTH)
            assert 'private-model' not in info.text and 'private-key' not in info.text and url not in info.text
            params=next(m['parameters'] for m in info.json()['models'] if m['id']=='gaussianart-circle-animated')
            assert 'prompt' in params
            assert all('reasoning_effort' not in m['parameters'] for m in info.json()['models'])
            # A running service keeps the startup settings snapshot.
            Path('.env').write_text('GS_ART_LLM_REASONING_EFFORT=high\n')
            for f in (fields(),circle(prompt='gold'),fields()):
                key=str(uuid.uuid4()); r=post(c,f,key); assert r.status_code==202; job_id=r.json()['id']
                s=poll(c,job_id); assert s['status']=='completed',s
                assert 'private-model' not in json.dumps(s) and 'private-key' not in json.dumps(s)
                assert post(c,f,key).json()==s
            assert [r[2].get('reasoning_effort') for r in requests]==[None if effort=='auto' else effort]*3
            assert all(r[2]['model']=='private-model' and r[1]=='Bearer private-key' for r in requests)
            for request in (fields(), circle(prompt='gold'), circle()):
                assert post(c,{**request,'reasoning_effort':'low'}).status_code==422
            assert post(c,{**fields(),'style':'lotus'}).status_code==422
            assert post(c,{**fields(),'reasoning_effort':'max'}).status_code==422
            offline=circle(); r=post(c,offline); assert r.status_code==202; offline_id=r.json()['id']
            assert poll(c,offline_id)['status']=='completed' and len(requests)==3


def test_partial_config_fails():
    with pytest.raises(PlannerError): create_app(token=TOKEN,settings={'GS_ART_LLM_MODEL':'x'})


def test_cli_effort(tmp_path,monkeypatch):
    with mock([answer(ANIMATED),answer(THEME)]) as (url,requests):
        monkeypatch.setenv('GS_ART_LLM_REASONING_EFFORT','high')
        for cmd,args,effort in [('generate',['--prompt','blue'],'none'),('circle',['--text','光','--prompt','gold'],'auto')]:
            Path('.env').write_text(f'GS_ART_LLM_STREAM=0\nGS_ART_LLM_BASE_URL={url}\nGS_ART_LLM_MODEL=m\nGS_ART_LLM_REASONING_EFFORT={effort}\n')
            path=tmp_path/(cmd+'.glb')
            assert main([cmd,*args,'--output',str(path)])==0
            assert json.loads(Path(str(path)+'.report.json').read_text())['reasoning_effort']==effort
        assert requests[0][2]['reasoning_effort']=='none' and 'reasoning_effort' not in requests[1][2]
        for cmd,args in [('generate',['--prompt','blue']),('circle',['--text','光','--prompt','gold']),('revise',['--design','missing.json','--prompt','blue'])]:
            with pytest.raises(SystemExit) as err:
                main([cmd,*args,'--reasoning-effort','low','--output',str(tmp_path/'bad.glb')])
            assert err.value.code==2
        assert len(requests)==2


def test_circle_static_optional():
    with TestClient(create_app(token=TOKEN,settings={})) as c:
        f=circle(model='gaussianart-circle-static')
        r=post(c,f)
        if importlib.util.find_spec('spz') is None:
            assert r.status_code==422
        else:
            assert r.status_code==202; job_id=r.json()['id']
            s=poll(c,job_id); assert s['status']=='completed',s
            assert c.get('/v1/jobs/'+job_id+'/result',headers=AUTH).content[:8]==b'NGSP\x04\0\0\0'
