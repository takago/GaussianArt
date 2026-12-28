import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import numpy as np
import pytest
from gaussianart import compile_design, load_design, write_glb, write_spz, DesignError
from gaussianart.export import EXT, SH0
from gaussianart.core import flatten_static

ROOT=Path(__file__).resolve().parents[1]

def read_glb(path):
    b=path.read_bytes(); assert struct.unpack_from('<4sII',b)==(b'glTF',2,len(b))
    n,k=struct.unpack_from('<I4s',b,12); assert k==b'JSON' and n%4==0
    d=json.loads(b[20:20+n]); s,k=struct.unpack_from('<I4s',b,20+n); assert k==b'BIN\0' and s%4==0
    raw=b[28+n:]; assert len(raw)==s==d['buffers'][0]['byteLength']
    arrays=[]
    for a in d['accessors']:
        v=d['bufferViews'][a['bufferView']]; width={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]; off=v['byteOffset']
        assert a['componentType']==5126 and off%4==0 and off+v['byteLength']<=s and v['byteLength']==4*width*a['count']
        x=np.frombuffer(raw,dtype='<f4',count=width*a['count'],offset=off).reshape(-1,width); assert np.isfinite(x).all()
        if 'min' in a: np.testing.assert_array_equal(np.asarray(a['min'],dtype=np.float32),x.min(axis=0)); np.testing.assert_array_equal(np.asarray(a['max'],dtype=np.float32),x.max(axis=0))
        arrays.append(x)
    return d,arrays

@pytest.mark.parametrize('path',sorted((ROOT/'examples').glob('*.json')))
def test_glb_roundtrip(path,tmp_path):
    s=compile_design(load_design(path)); p=write_glb(s,tmp_path/'art.glb'); d,a=read_glb(p)
    assert d['extensionsUsed']==[EXT] and d['scene']==0 and d['scenes'][0]['nodes']==list(range(len(s.nodes)))
    for i,n in enumerate(s.nodes):
        prim=d['meshes'][i]['primitives'][0]; at=prim['attributes']; assert prim['mode']==0 and prim['extensions'][EXT]['colorSpace']=='lin_rec709_display'
        np.testing.assert_array_equal(a[at['POSITION']],n.batch.positions)
        np.testing.assert_array_equal(a[at[EXT+':ROTATION']],n.batch.rotations)
        np.testing.assert_array_equal(a[at[EXT+':SCALE']],n.batch.scales)
        np.testing.assert_array_equal(a[at[EXT+':OPACITY']][:,0],n.batch.opacities)
        np.testing.assert_allclose(a[at[EXT+':SH_DEGREE_0_COEF_0']]*SH0+.5,a[at['COLOR_0']][:,:3],atol=1e-6)
    count=0
    for anim in d.get('animations',[]):
        for ch in anim['channels']:
            n=s.nodes[ch['target']['node']]; t=next(t for t in n.tracks if t.path==ch['target']['path']); sa=anim['samplers'][ch['sampler']]; count+=1
            assert sa['interpolation']=='LINEAR'; np.testing.assert_array_equal(a[sa['input']][:,0],t.times); np.testing.assert_array_equal(a[sa['output']],t.values)
    assert count==sum(len(n.tracks) for n in s.nodes)

def test_cli(tmp_path):
    path=tmp_path/'test.glb'; args=[sys.executable,'-m','gaussianart','generate','--design',str(ROOT/'examples/prism-garden.json'),'--output',str(path)]
    # Import the checkout without using its cwd (which may contain a real .env).
    env={**os.environ, "PYTHONPATH":str(ROOT)}
    r=subprocess.run(args,capture_output=True,text=True,cwd=tmp_path,env=env); assert r.returncode==0,r.stderr
    original=path.read_bytes(); r=subprocess.run([*args,'--no-overwrite'],capture_output=True,text=True,cwd=tmp_path,env=env); assert r.returncode==2 and path.read_bytes()==original
    path.write_bytes(b'old'); r=subprocess.run(args,capture_output=True,text=True,cwd=tmp_path,env=env); assert r.returncode==0 and path.read_bytes()==original

def test_spz_roundtrip_optional(tmp_path):
    if importlib.util.find_spec('spz') is None: pytest.skip('official SPZ binding not installed')
    import spz
    s=compile_design(load_design(ROOT/'examples/prism-garden.json')); p=write_spz(s,tmp_path/'art.spz')
    assert p.read_bytes()[:8]==b'NGSP\x04\x00\x00\x00'
    opts=spz.UnpackOptions(); opts.to_coord=spz.CoordinateSystem.RDF
    c=spz.load_spz(str(p),opts); b=flatten_static(s)
    np.testing.assert_allclose(np.asarray(c.positions).reshape(-1,3),b.positions,atol=.005,rtol=0)
    np.testing.assert_allclose(np.asarray(c.scales).reshape(-1,3),np.log(b.scales),atol=.064,rtol=0)
    q=np.asarray(c.rotations).reshape(-1,4); assert np.min(np.abs(np.sum(q*b.rotations,axis=1)))>.995
    rgb=np.asarray(c.colors).reshape(-1,3)*SH0+.5; np.testing.assert_allclose(rgb,b.colors,atol=.012,rtol=0)
    alpha=1/(1+np.exp(-np.asarray(c.alphas).ravel())); np.testing.assert_allclose(alpha,b.opacities,atol=.009,rtol=0)

def test_animated_spz_rejection(tmp_path):
    s=compile_design(load_design(ROOT/'examples/celestial-helix.json'))
    with pytest.raises(DesignError,match='animation'): write_spz(s,tmp_path/'no.spz')
    assert not (tmp_path/'no.spz').exists()
