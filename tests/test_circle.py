import json
import math
from pathlib import Path
import numpy as np
import pytest
from gaussianart import compile_design, DesignError, QUALITY
from gaussianart.circle import STYLES, circle_design, plan_theme, validate_theme, THEME_SCHEMA, _metrics
from gaussianart.cli import main
from gaussianart.planner import LLMConfig, OpenAIPlanner
from test_planner import mock, answer

THEME=dict(primary='#ffee99',secondary='#44ccff',accent='#ffffff',glow=.55,duration=20,direction=-1,pulse=.08)

@pytest.mark.parametrize('style',STYLES)
@pytest.mark.parametrize('quality',QUALITY)
def test_styles(style,quality):
    d=circle_design(style,'南無阿弥陀仏',quality=quality)
    scene=compile_design(d,quality)
    assert scene.animated and 0<scene.count<=QUALITY[quality]
    l=next(l for l in d['layers'] if l['id']=='inscription'); g=l['geometry']
    assert g['text']=='南無阿弥陀仏' and g['layout']=='circular'
    copies=l.get('repeat',{}).get('count',1)
    width,_=_metrics(g['text'],g['font'])
    assert .90 < width*g['size']*copies/(2*math.pi*g['radius']) < 1
    b=next(n.batch for n in scene.nodes if n.name=='inscription')
    a=np.mod(np.arctan2(b.positions[:,0],-b.positions[:,2]),2*math.pi)
    assert np.unique(np.floor(a*24/(2*math.pi))).size==24

@pytest.mark.parametrize('text',['光','I','TAKAGO LABORATORY','星光月影・天地創造','A'*64])
def test_fit(text):
    d=circle_design('lotus',text,center_text='蓮',motion='static',seed=123)
    assert not compile_design(d,'high').animated
    assert next(l for l in d['layers'] if l['id']=='center_text')['geometry']['text']=='蓮'
    assert d==circle_design('lotus',text,center_text='蓮',motion='static',seed=123)

@pytest.mark.parametrize('kwargs',[{'text':' '},{'text':'a\nb'},{'text':'x'*65},{'text':'光','repeat':1},{'text':'光','repeat':65},{'text':'光','seed':-1},{'text':'光','center_text':'x'*64}])
def test_bad_input(kwargs):
    with pytest.raises(DesignError): circle_design('lotus',**kwargs)

@pytest.mark.parametrize('bad',[dict(THEME,glow=2),dict(THEME,direction=0),dict(THEME,duration=float('nan')),dict(THEME,text='different'),dict(THEME,pulse=True)])
def test_theme_bounds(bad):
    with pytest.raises(DesignError): validate_theme(bad)


def test_theme_mock():
    with mock([answer(dict(THEME,text='bad')),answer(THEME)]) as (url,requests):
        theme,attempts=plan_theme('gold',OpenAIPlanner(LLMConfig(url,'test',response_mode='json_schema',stream=False)),'lotus')
        assert attempts==2 and theme==THEME
        assert requests[0][2]['response_format']['json_schema']['schema']==THEME_SCHEMA
        d=circle_design('lotus','南無阿弥陀仏',theme=theme)
        l=next(l for l in d['layers'] if l['id']=='inscription')
        assert l['geometry']['text']=='南無阿弥陀仏' and l['style']['color']==THEME['primary']
        assert d['duration']==20 and l['animation'][0]['turns']==-1


def test_cli_offline(tmp_path):
    p=tmp_path/'seal.glb'; args=['circle','--text','南無阿弥陀仏','--output',str(p),'--quality','standard']
    Path('.env').write_text('GS_ART_LLM_BASE_URL=invalid\nGS_ART_OVERWRITE=1\n')
    assert main(args)==0 and p.read_bytes()[:4]==b'glTF'
    before=p.read_bytes()
    assert main(args)==0 and p.read_bytes()==before
    assert main(args+['--no-overwrite'])==2
    r=json.loads(Path(str(p)+'.report.json').read_text())
    assert r['model'] is None and r['operation']=='circle' and r['text']=='南無阿弥陀仏'


def test_cli_theme_failure_preserves_output(tmp_path,monkeypatch):
    p=tmp_path/'seal.glb'; args=['circle','--text','南無阿弥陀仏','--output',str(p),'--quality','standard']
    assert main(args)==0
    before={f:f.read_bytes() for f in tmp_path.iterdir()}
    with mock([answer({})]) as (url,requests):
        monkeypatch.setenv('GS_ART_LLM_STREAM','0'); monkeypatch.setenv('GS_ART_LLM_BASE_URL',url); monkeypatch.setenv('GS_ART_LLM_MODEL','m'); monkeypatch.setenv('GS_ART_LLM_ATTEMPTS','1')
        assert main(args+['--force','--prompt','gold'])==2
        assert len(requests)==1
    assert before=={f:f.read_bytes() for f in tmp_path.iterdir()}


def test_cli_theme_success(tmp_path,monkeypatch):
    p=tmp_path/'seal.glb'
    with mock([answer(THEME)]) as (url,requests):
        monkeypatch.setenv('GS_ART_LLM_STREAM','0'); monkeypatch.setenv('GS_ART_LLM_BASE_URL',url); monkeypatch.setenv('GS_ART_LLM_MODEL','m'); monkeypatch.setenv('GS_ART_LLM_API_KEY','secret')
        assert main(['circle','--text','南無阿弥陀仏','--prompt','gold','--output',str(p),'--quality','standard'])==0
    r=json.loads(Path(str(p)+'.report.json').read_text()); assert r['theme']==THEME and r['model']=='m' and r['attempts']==1
    assert 'secret' not in Path(str(p)+'.report.json').read_text()


def test_cli_spz_motion_rejected(tmp_path):
    assert main(['circle','--text','光','--output',str(tmp_path/'seal.spz')])==2
    assert not list(tmp_path.iterdir())
