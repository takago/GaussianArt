from copy import deepcopy
import math
from pathlib import Path
import numpy as np
import pytest
from gaussianart import compile_design, load_design, validate_design, DesignError
from gaussianart.schema import parse_design
from gaussianart.core import flatten_static
from gaussianart.math3d import from_x, rotate, axis_angle, multiply
from gaussianart.geometry import plan
from gaussianart.export import glb_bytes, spz_attributes

EXAMPLES=Path(__file__).resolve().parents[1]/'examples'

def design(g=None,**kw):
    return {'schema_version':1,'title':'test','layers':[{'id':'shape','geometry':g or {'type':'polyline','points':[[0,0,0],[1,0,0]]},'style':{'color':'#80FFFF'},**kw}]}

def test_examples():
    for p in EXAMPLES.glob('*.json'):
        d=load_design(p); s=compile_design(d)
        assert 0<s.count<=20000 and glb_bytes(s)==glb_bytes(compile_design(d))
        for n in s.nodes:
            b=n.batch
            assert np.allclose(np.linalg.norm(b.rotations,axis=1),1,atol=1e-6)
            assert (b.scales>0).all() and ((b.colors>=0)&(b.colors<=1)).all()
            for t in n.tracks:
                assert t.times[0]==0 and t.times[-1]==s.duration and np.all(np.diff(t.times)>0)
                if t.path=='rotation':
                    assert abs(np.dot(t.values[0],t.values[-1]))>1-1e-6
                    assert np.min(np.sum(t.values[:-1]*t.values[1:],axis=1))>=-1e-6
                else: np.testing.assert_allclose(t.values[0],t.values[-1],atol=1e-6)

def test_tangents_random():
    r=np.random.default_rng(12); t=r.normal(size=(5000,3)); t/=np.linalg.norm(t,axis=1)[:,None]
    t=np.vstack((t,[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[-1,1e-12,0]))
    np.testing.assert_allclose(rotate(from_x(t),[1,0,0]),t,atol=2e-12)

def test_arc_length_and_degenerate():
    d=design({'type':'polyline','points':[[0,0,0],[0,0,0],[0,1,0],[0,1,2]]}); b=compile_design(d).nodes[0].batch
    np.testing.assert_allclose(b.positions[[0,-1]],[[0,0,0],[0,1,2]],atol=1e-6)
    step=3/(b.count-1); distance=np.linalg.norm(np.diff(b.positions,axis=0),axis=1)
    assert np.max(distance)<=step+1e-6 and np.min(distance)>=step/2
    with pytest.raises(DesignError): compile_design(design({'type':'polyline','points':[[0,0,0],[0,0,0]]}))

def test_closed_seam_and_repeat():
    d=design({'type':'ellipse','radius':1}); b=compile_design(d).nodes[0].batch
    assert np.linalg.norm(b.positions[0]-b.positions[-1])>.005
    d['layers'][0]['repeat']={'type':'radial','count':4}; c=compile_design(d).nodes[0].batch
    assert c.count==4*b.count
    np.testing.assert_allclose(c.positions[b.count:2*b.count],rotate(axis_angle([0,1,0],math.pi/2),b.positions),atol=1e-6)
    np.testing.assert_allclose(rotate(c.rotations[b.count:2*b.count],[1,0,0]),rotate(axis_angle([0,1,0],math.pi/2),rotate(b.rotations,[1,0,0])),atol=1e-6)

def test_bezier_and_particles():
    d=design({'type':'bezier','points':[[0,0,0],[0,1,0],[1,1,0],[1,0,0]]}); b=compile_design(d).nodes[0].batch
    np.testing.assert_allclose(b.positions[[0,-1]],[[0,0,0],[1,0,0]],atol=1e-6)
    assert .73<np.max(b.positions[:,1])<=.75
    for shape in [{'type':'sphere','radius':2,'count':1000},{'type':'torus','radius':1,'tube_radius':.25,'count':1000},{'type':'disk','radius':1,'inner_radius':.5,'count':1000}]:
        b=compile_design(design(shape)).nodes[0].batch; p=b.positions
        if shape['type']=='sphere': np.testing.assert_allclose(np.linalg.norm(p,axis=1),2,atol=1e-6)
        elif shape['type']=='torus': np.testing.assert_allclose((np.linalg.norm(p[:,[0,2]],axis=1)-1)**2+p[:,1]**2,.25**2,atol=1e-6)
        else: assert np.all(p[:,1]==0) and np.min(np.linalg.norm(p,axis=1))>=.5

def test_budget_preflight(monkeypatch):
    import gaussianart.core as c
    d=design({'type':'sphere','radius':1,'count':100000},repeat={'type':'radial','count':64})
    monkeypatch.setattr(c,'build',lambda *a:pytest.fail('allocated before budget check'))
    with pytest.raises(DesignError,match='budget'): compile_design(d,'ultra')

def test_transforms_and_spz_attributes():
    d=design(transform={'translation':[2,3,4],'rotation':{'axis':[0,0,1],'degrees':90},'scale':2})
    s=compile_design(d); b=flatten_static(s); a=spz_attributes(s)
    np.testing.assert_allclose(b.positions[[0,-1]],[[2,3,4],[2,5,4]],atol=1e-6)
    np.testing.assert_allclose(a['positions'].reshape(-1,3),b.positions)
    np.testing.assert_allclose(np.exp(a['scales']).reshape(-1,3),b.scales,atol=1e-6)
    np.testing.assert_allclose(a['colors'].reshape(-1,3)*.2820947917738781+.5,b.colors,atol=1e-6)
    np.testing.assert_allclose(1/(1+np.exp(-a['alphas'])),b.opacities,atol=1e-6)
    np.testing.assert_allclose(rotate(b.rotations,[1,0,0]),np.tile([0,1,0],(b.count,1)),atol=1e-6)

def test_motion_composition():
    d=design(transform={'translation':[1,0,0]},animation=[{'type':'orbit','turns':1},{'type':'spin','turns':-2},{'type':'bob','amplitude':.5,'cycles':1},{'type':'pulse','amplitude':.2,'cycles':1}]); d['duration']=8
    n=compile_design(d).nodes[0]; tracks={t.path:t for t in n.tracks}
    i=len(tracks['translation'].times)//4
    np.testing.assert_allclose(tracks['translation'].values[i],[0,.5,-1],atol=1e-6)
    np.testing.assert_allclose(tracks['scale'].values[i],[1.2]*3,atol=1e-6)
    np.testing.assert_allclose(rotate(tracks['rotation'].values[i],[1,0,0]),[-1,0,0],atol=1e-6)
    with pytest.raises(DesignError): spz_attributes(compile_design(d))

@pytest.mark.parametrize('raw',[b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e999}',b'['*300+b']'*300,b' '*262145,b'{"x":"\\ud800"}'])
def test_bad_json(raw):
    with pytest.raises(DesignError): parse_design(raw)

@pytest.mark.parametrize('mutate',[
 lambda d:d.update(schema_version=True),lambda d:d.update(seed=2.0),lambda d:d.update(duration=float('nan')),
 lambda d:d['layers'][0].update(command='rm'),lambda d:d['layers'][0].update(repeat={'type':'radial','count':2.0}),
 lambda d:d['layers'][0].update(transform={'rotation':{'axis':[0,0,0],'degrees':2}}),
 lambda d:d['layers'][0].update(animation=[{'type':'spin','turns':1}]),lambda d:d['layers'][0]['style'].update(color='#ffffff\n'),
 lambda d:d['layers'][0].update(id='a\n'),lambda d:d['layers'].append(deepcopy(d['layers'][0])),
 lambda d:d['layers'][0]['geometry'].update(points=[[0,0,0],[0,0,0]]),
])
def test_invalid_designs(mutate):
    d=design(); mutate(d)
    with pytest.raises(DesignError): compile_design(d)
