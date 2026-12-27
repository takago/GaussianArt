"""Compile validated declarative designs to independent node-local batches."""
from dataclasses import dataclass
import math
import numpy as np
from .schema import DesignError, validate_design
from .geometry import Batch, plan, build
from .math3d import axis_angle, multiply, rotate, continuous, unit, IDENTITY, Y

QUALITY={'draft':5000,'standard':20000,'high':50000,'ultra':100000}
MAX_TRACK_KEYS=32768

@dataclass(frozen=True)
class Track:
    path: str
    times: np.ndarray
    values: np.ndarray

@dataclass(frozen=True)
class Node:
    name: str
    batch: Batch
    translation: np.ndarray
    rotation: np.ndarray
    scale: float
    tracks: tuple[Track,...]

@dataclass(frozen=True)
class Scene:
    title: str
    duration: float
    nodes: tuple[Node,...]
    @property
    def count(self): return sum(n.batch.count for n in self.nodes)
    @property
    def animated(self): return any(n.tracks for n in self.nodes)

def _rotation(spec):
    return axis_angle(spec['axis'],math.radians(spec['degrees'])) if spec else IDENTITY.copy()

def _motion(layer,duration):
    tr=layer.get('transform',{}); t0=np.asarray(tr.get('translation',[0,0,0]),dtype=float); q0=_rotation(tr.get('rotation')); s0=float(tr.get('scale',1))
    k=layer.get('keyframes'); motions=layer.get('animation',[])
    if not k and not motions: return t0,q0,s0,()
    if k:
        ts=np.array([v['time'] for v in k],dtype=np.float32); t=np.array([v['translation'] for v in k]); q=continuous([_rotation(v['rotation']) for v in k]); s=np.array([v['scale'] for v in k])
        if not (np.allclose(t[0],t[-1],atol=1e-6,rtol=0) and abs(np.dot(q[0],q[-1]))>1-1e-8 and abs(s[0]-s[-1])<1e-6):
            raise DesignError('explicit keyframes must form a continuous loop')
    else:
        segments=max([8]+[max(8*abs(m.get('turns',0)),24*m.get('cycles',0)) for m in motions]); ts=np.linspace(0,duration,segments+1,dtype=np.float32)
        f=np.linspace(0,1,segments+1); t=np.tile(t0,(len(f),1)); q=np.tile(q0,(len(f),1)); s=np.full(len(f),s0)
        by={m['type']:m for m in motions}
        if 'orbit' in by:
            m=by['orbit']; pivot=np.asarray(m.get('pivot',[0,0,0])); t=pivot+rotate(axis_angle(m.get('axis',Y),2*math.pi*m['turns']*f),t-pivot)
        if 'bob' in by:
            m=by['bob']; t+=m['amplitude']*np.sin(2*math.pi*m['cycles']*f+math.radians(m.get('phase_degrees',0)))[:,None]*unit(m.get('axis',Y))
        if 'spin' in by:
            m=by['spin']; q=multiply(q,axis_angle(m.get('axis',Y),2*math.pi*m['turns']*f))
        if 'pulse' in by:
            m=by['pulse']; s*=1+m['amplitude']*np.sin(2*math.pi*m['cycles']*f+math.radians(m.get('phase_degrees',0)))
        q=continuous(q)
        t[-1]=t[0]; s[-1]=s[0]; q[-1]=q[0] if np.dot(q[-2],q[0])>=0 else -q[0]
    if np.any(np.diff(ts)<=0): raise DesignError('keyframe times collapse in float32')
    if np.max(np.abs(t))>40 or np.min(s)<.005 or np.max(s)>8: raise DesignError('animated transform exceeds limits')
    tracks=[]
    for path,a in [('translation',t),('rotation',q),('scale',np.repeat(s[:,None],3,axis=1))]:
        # Constant channels are unnecessary, except one duration carrier for a deliberate static clip.
        if path=='rotation': changed=np.any(np.abs(q@q[0])<1-1e-10)
        else: changed=np.max(np.abs(a-a[0]))>1e-9
        if changed: tracks.append(Track(path,ts,np.asarray(a,dtype=np.float32)))
    if not tracks: raise DesignError('motion produces no visible transform change')
    return t[0],q[0],float(s[0]),tuple(tracks)

def compile_design(design,quality='standard'):
    validate_design(design)
    if quality not in QUALITY: raise DesignError('unknown quality')
    duration=float(design.get('duration',0)); total=keys=0; plans=[]
    # Preflight entire design before expanding particle arrays or repeated geometry.
    for layer in design['layers']:
        p=plan(layer); total+=p.total_count
        if total>QUALITY[quality]: raise DesignError(f'Gaussian budget exceeded: {total} > {QUALITY[quality]} ({quality}); increase spacing or reduce count/repeat/glow')
        motion=_motion(layer,duration); keys+=sum(len(t.times) for t in motion[-1])
        if keys>MAX_TRACK_KEYS: raise DesignError('animation key budget exceeded')
        plans.append((p,motion))
    children=np.random.SeedSequence(int(design.get('seed',42))).spawn(len(plans))
    nodes=[]
    for layer,(p,m),seed in zip(design['layers'],plans,children):
        batch=build(layer,p,np.random.default_rng(seed)); t,q,s,tracks=m
        bound=float(np.max(np.linalg.norm(batch.positions,axis=1)+3*np.max(batch.scales,axis=1)))
        mt=max([float(np.linalg.norm(t))]+[float(np.max(np.linalg.norm(tr.values,axis=1))) for tr in tracks if tr.path=='translation'])
        ms=max([s]+[float(np.max(tr.values)) for tr in tracks if tr.path=='scale'])
        if bound*ms+mt>100: raise DesignError('world extent exceeds 100 units')
        nodes.append(Node(layer['id'],batch,t,q,s,tracks))
    return Scene(design['title'],duration,tuple(nodes))

def flatten_static(scene):
    if scene.animated: raise DesignError('SPZ cannot store animation; choose GLB')
    groups=[]
    for n in scene.nodes:
        b=n.batch
        groups.append(Batch(rotate(n.rotation,b.positions*n.scale)+n.translation,b.scales*n.scale,multiply(n.rotation,b.rotations),b.colors,b.opacities))
    return Batch(*(np.asarray(np.concatenate([getattr(b,k) for b in groups]),dtype=np.float32) for k in Batch.__dataclass_fields__))
