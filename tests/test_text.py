import json
import struct
from copy import deepcopy
from pathlib import Path
import numpy as np
import pytest
from gaussianart import compile_design, DesignError, load_design
from gaussianart.export import glb_bytes, spz_attributes
from gaussianart.text import font_status, _glyph, _font, _placed, EM
from gaussianart.cli import main

ROOT=Path(__file__).resolve().parents[1]

def design(text='ART', **fields):
    return {'schema_version':1,'title':'Text test','layers':[{'id':'letters','geometry':{'type':'text','text':text,'font':'sans','size':1.,'count':1500,**fields},'style':{'color':'#ffffff'}}]}

requires_font=pytest.mark.skipif(not font_status()['sans'],reason='install fonts-dejavu-core')
requires_jp=pytest.mark.skipif(not font_status()['sans_jp'],reason='install fonts-noto-cjk')

@requires_font
def test_fill_outline_raster_and_hole():
    f,c=_font('sans'); _,fill=_glyph(f,c,'O',False); _,edge=_glyph(f,c,'O',True)
    assert 10 < len(edge) < len(fill)
    assert set(map(tuple,edge)) <= set(map(tuple,fill))
    center=(fill.max(0)+fill.min(0))/2
    assert np.min(np.linalg.norm(fill-center,axis=1))>.1
    for sampling in ('fill','outline'):
        b=compile_design(design('O',sampling=sampling)).nodes[0].batch
        assert b.count==1500 and np.all(b.positions[:,2]==0)
        assert np.min(np.linalg.norm(b.positions[:,:2],axis=1))>.1
        assert np.all(b.scales>0)

@requires_jp
def test_japanese_deterministic_depth_and_spz_arrays():
    d=design('鷹合研究室',font='sans_jp',depth=.12,count=4000)
    a=compile_design(d); b=a.nodes[0].batch
    assert b.count==4000 and np.ptp(b.positions[:,2])>.119
    assert np.max(np.abs(b.positions[:,2]))<=.06
    assert glb_bytes(a)==glb_bytes(compile_design(d))
    assert len(spz_attributes(a)['positions'])==12000

@requires_font
@pytest.mark.parametrize('layout',['line','vertical','circular'])
def test_layout_plane(layout):
    kw={'layout':layout,**({'radius':2.} if layout=='circular' else {})}
    a=compile_design(design('ABC',**kw)).nodes[0].batch
    b=compile_design(design('ABC',plane='xz',**kw)).nodes[0].batch
    np.testing.assert_array_equal(b.positions,a.positions[:,[0,2,1]]*[1,1,-1])
    np.testing.assert_array_equal(b.scales,a.scales[:,[0,2,1]])
    if layout=='vertical': assert np.ptp(a.positions[:,1])>2*np.ptp(a.positions[:,0])
    elif layout=='line': assert np.ptp(a.positions[:,0])>2*np.ptp(a.positions[:,1])

@requires_font
def test_circular_non_mirrored():
    # Reversing the reading direction must rotate the glyph, not reflect it.
    g=design('F',layout='circular',radius=3.)['layers'][0]['geometry']
    a=compile_design(design('F',layout='circular',radius=3.)).nodes[0].batch.positions
    b=compile_design(design('F',layout='circular',radius=3.,clockwise=False)).nodes[0].batch.positions
    angle=np.arctan2(a[:,0],a[:,1]); r=np.linalg.norm(a[:,:2],axis=1)
    angle2=np.arctan2(b[:,0],b[:,1]); r2=np.linalg.norm(b[:,:2],axis=1)
    np.testing.assert_allclose(angle,-angle2,atol=1e-6)
    np.testing.assert_allclose(r+r2,6.,atol=1e-6)

@requires_font
def test_multiline_alignment():
    base=design('AB\nC')['layers'][0]['geometry']
    for align,sign in [('left',1),('right',-1)]:
        p=_placed({**base,'align':align})
        assert sign*np.mean(np.concatenate(p)[:,0])>0
    p=_placed(base); assert np.mean(p[2][:,1])<np.mean(p[0][:,1])

@pytest.mark.parametrize('text,fields',[('   ',{}),('A\tB',{}),('A\u0301',{}),('A\nB',{'layout':'vertical'}),('A',{'font':'/tmp/x.ttf'}),('A',{'layout':'circular'}),('A',{'radius':1}),('A',{'layout':'vertical','align':'left'}),('A'*65,{})])
def test_invalid_text(text,fields):
    with pytest.raises(DesignError): compile_design(design(text,**fields))

@requires_font
@pytest.mark.parametrize('text,fields,match',[('鷹',{},'missing glyph'),('ABCDE',{'layout':'circular','radius':.05},'circumference'),('ABC',{'count':2},'visible glyphs'),('ABC',{'count':5001},'budget')])
def test_compile_rejection(text,fields,match):
    with pytest.raises(DesignError,match=match): compile_design(design(text,**fields),'draft')

@requires_font
def test_glow_repeat_and_animation():
    d=design(count=400); d['duration']=4; layer=d['layers'][0]
    layer.update(repeat={'type':'radial','count':3},animation=[{'type':'spin','axis':[0,0,1],'turns':1}]); layer['style']['glow']=.5
    s=compile_design(d); assert s.count==2400 and s.animated
    raw=glb_bytes(s); j=json.loads(raw[20:20+struct.unpack_from('<I',raw,12)[0]])
    assert len(j['nodes'])==1 and j['animations'][0]['channels'][0]['target']['path']=='rotation'
    assert j['accessors'][j['meshes'][0]['primitives'][0]['attributes']['POSITION']]['count']==2400

@requires_font
def test_cli_font_and_generation(capsys,tmp_path):
    assert main(['fonts'])==0; assert json.loads(capsys.readouterr().out)['sans']
    p=tmp_path/'text.json'; p.write_text(json.dumps(design())); o=tmp_path/'text.glb'
    assert main(['generate','--design',str(p),'--output',str(o)])==0
    assert o.read_bytes()[:4]==b'glTF'

@requires_jp
@pytest.mark.parametrize('name',['luminous-kanji','circular-script','lab-logo'])
def test_new_examples(name):
    scene=compile_design(load_design(ROOT/'examples'/f'{name}.json'))
    assert scene.count<=20000 and scene.animated

@requires_jp
def test_planner_http_text():
    from gaussianart import LLMConfig, OpenAIPlanner, plan_design
    from test_planner import mock, answer
    d=design('光',font='sans_jp',count=2000)
    with mock([answer(d)]) as (url,requests):
        r=plan_design('光の文字',OpenAIPlanner(LLMConfig(url,'mock',response_mode='prompt',stream=False)))
        assert r.scene.count==2000 and r.design['layers'][0]['geometry']['text']=='光'
        system=requests[0][2]['messages'][0]['content']; assert 'available_fonts' in system and 'literal lettering' in system

@requires_jp
def test_service_text():
    pytest.importorskip('fastapi'); pytest.importorskip('httpx'); pytest.importorskip('multipart')
    from fastapi.testclient import TestClient
    from gaussianart.service import create_app
    from test_service import Planner,TOKEN,AUTH,fields,post,poll
    d=design('光',font='sans_jp',count=1200); d['duration']=4; d['layers'][0]['animation']=[{'type':'spin','turns':1}]
    with TestClient(create_app(token=TOKEN,planner=Planner(d))) as c:
        f=fields(); r=post(c,f); assert r.status_code==202; job_id=r.json()['id']
        s=poll(c,job_id); assert s['status']=='completed',s
        raw=c.get('/v1/jobs/'+job_id+'/result',headers=AUTH).content
        assert raw[:4]==b'glTF'
