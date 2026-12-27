"""Restricted self-contained GLB and official SPZ v4 export. No custom formats."""
import json
import os
import struct
import tempfile
from pathlib import Path
import numpy as np
from .core import flatten_static
from ._version import __version__
from .schema import DesignError

EXT='KHR_gaussian_splatting'
SH0=.2820947917738781
SPZ_REV='467602e5fb483717f1b83a7cc3b63a11d1f1b6ab'

def _atomic(path,suffix,fn):
    path=Path(path)
    if path.suffix.lower()!=suffix: raise DesignError(f'output must end in {suffix}')
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.gaussianart-',suffix=suffix,dir=path.parent); os.close(fd)
    try:
        fn(Path(temp)); os.replace(temp,path)
    finally:
        Path(temp).unlink(missing_ok=True)
    return path

def glb_bytes(scene):
    raw=bytearray(); views=[]; accessors=[]; meshes=[]; nodes=[]; samplers=[]; channels=[]
    def accessor(data,*,target=None,bounds=False):
        a=np.asarray(data,dtype='<f4'); a=a.reshape(len(a),-1)
        if not len(a) or a.shape[1] not in (1,3,4) or not np.isfinite(a).all(): raise DesignError('invalid accessor')
        offset=len(raw); raw.extend(a.tobytes()); view={'buffer':0,'byteOffset':offset,'byteLength':a.nbytes}
        if target: view['target']=target
        vi=len(views); views.append(view)
        item={'bufferView':vi,'componentType':5126,'count':len(a),'type':{1:'SCALAR',3:'VEC3',4:'VEC4'}[a.shape[1]]}
        if bounds: item.update(min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist())
        i=len(accessors); accessors.append(item); return i
    for i,n in enumerate(scene.nodes):
        b=n.batch; attrs={'POSITION':accessor(b.positions,target=34962,bounds=True),
            EXT+':ROTATION':accessor(b.rotations,target=34962),EXT+':SCALE':accessor(b.scales,target=34962),
            EXT+':OPACITY':accessor(b.opacities,target=34962),EXT+':SH_DEGREE_0_COEF_0':accessor((b.colors-.5)/SH0,target=34962),
            'COLOR_0':accessor(np.column_stack((b.colors,b.opacities)),target=34962)}
        meshes.append({'name':n.name,'primitives':[{'attributes':attrs,'mode':0,'extensions':{EXT:{'kernel':'ellipse','colorSpace':'lin_rec709_display','projection':'perspective','sortingMethod':'cameraDistance'}}}]})
        nodes.append({'name':n.name,'mesh':i,'translation':n.translation.tolist(),'rotation':n.rotation.tolist(),'scale':[n.scale]*3})
        for track in n.tracks:
            channels.append({'sampler':len(samplers),'target':{'node':i,'path':track.path}})
            samplers.append({'input':accessor(track.times,bounds=True),'output':accessor(track.values),'interpolation':'LINEAR'})
    root={'asset':{'version':'2.0','generator':f'GaussianArt {__version__}'},'extensionsUsed':[EXT], 'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':meshes,'accessors':accessors,'bufferViews':views,'buffers':[{'byteLength':len(raw)}]}
    if channels: root['animations']=[{'name':scene.title,'samplers':samplers,'channels':channels}]
    j=json.dumps(root,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8'); j+=b' '*(-len(j)%4)
    return struct.pack('<4sII',b'glTF',2,28+len(j)+len(raw))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(raw),b'BIN\0')+raw

def write_glb(scene,path):
    return _atomic(path,'.glb',lambda p:p.write_bytes(glb_bytes(scene)))

def spz_attributes(scene):
    """Activated -> official SPZ cloud attributes, numeric world matching Viewer RDF decode."""
    b=flatten_static(scene)
    # Avoid a zero byte opacity (the existing Viewer drops these points).
    if np.any(b.opacities<1/255): raise DesignError('opacity too small for SPZ; raise opacity/glow or disable glow')
    # SPZ scale bytes cover exp(-10) through exp(255/16-10).
    if np.any(b.scales<np.exp(-10)) or np.any(b.scales>np.exp(255/16-10)): raise DesignError('scale outside SPZ v4 quantization range')
    a=np.clip(b.opacities,1e-6,1-1e-6)
    return {k:np.ascontiguousarray(v,dtype=np.float32).ravel() for k,v in {
        'positions':b.positions,'colors':(b.colors-.5)/SH0,'scales':np.log(b.scales),
        'alphas':np.log(a/(1-a)),'rotations':b.rotations,'sh':np.empty(0,dtype=np.float32)}.items()}

def write_spz(scene,path):
    attrs=spz_attributes(scene)
    try: import spz
    except ImportError: raise DesignError('SPZ encoder unavailable; install requirements-spz.txt (official pinned source)') from None
    def write(p):
        cloud=spz.GaussianCloud(); cloud.sh_degree=0; cloud.antialiased=False
        for k,v in attrs.items(): setattr(cloud,k,v)
        opts=spz.PackOptions(); opts.from_coord=spz.CoordinateSystem.RDF; opts.version=4
        if not spz.save_spz(cloud,opts,str(p)): raise DesignError('official SPZ encoder failed')
        with p.open('rb') as f:
            header=f.read(32)
        if len(header)!=32: raise DesignError('SPZ header truncated')
        magic,version,count,degree,frac,flags,streams,toc,res=struct.unpack('<4sIIBBBBI12s',header)
        if (magic,version,count,degree,flags,streams,toc,res)!=(b'NGSP',4,scene.count,0,0,5,32,bytes(12)) or frac>30:
            raise DesignError('SPZ v4 extension-free header mismatch')
        # Decode with the same binding before publication; an independent server/Viewer check remains necessary.
        unpack=spz.UnpackOptions(); unpack.to_coord=spz.CoordinateSystem.RDF
        result=spz.load_spz(str(p),unpack)
        xyz=np.asarray(result.positions).reshape(-1,3)
        if result.sh_degree!=0 or xyz.size!=attrs['positions'].size or not np.isfinite(xyz).all() or not np.allclose(xyz.ravel(),attrs['positions'],rtol=0,atol=.005):
            raise DesignError('SPZ encoder round-trip position/count mismatch')
    return _atomic(path,'.spz',write)
