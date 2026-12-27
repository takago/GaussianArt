"""Bounded shape sampling and vectorized Gaussian construction."""
from dataclasses import dataclass
import math
import numpy as np
from .schema import DesignError
from .math3d import axis_angle, from_x, multiply, rotate, Y

TAU=2*math.pi
CURVES={'polyline','bezier','ellipse','helix'}
MAX_CURVE_POINTS=32768

@dataclass(frozen=True)
class Batch:
    positions: np.ndarray
    scales: np.ndarray
    rotations: np.ndarray
    colors: np.ndarray
    opacities: np.ndarray
    @property
    def count(self): return len(self.positions)

@dataclass(frozen=True)
class Plan:
    points: np.ndarray | None
    cumulative: np.ndarray | None
    segments: int
    closed: bool
    base_count: int
    total_count: int

def _bezier(points,tolerance):
    # Adaptive de Casteljau, using control polygon excess AND chord deviation.
    out=[points[0]]
    for i in range(0,len(points)-1,3):
        stack=[(points[i:i+4],0)]
        while stack:
            p,depth=stack.pop(); chord=p[3]-p[0]; length=np.linalg.norm(chord)
            polygon=np.linalg.norm(np.diff(p,axis=0),axis=1).sum()
            deviation=(np.linalg.norm(np.cross(p[1:3]-p[0],chord),axis=1).max()/length if length>1e-12 else polygon)
            if max(polygon-length,deviation)<=tolerance:
                out.append(p[3])
                if len(out)>MAX_CURVE_POINTS: raise DesignError('Bezier subdivision limit')
                continue
            if depth>=12: raise DesignError('Bezier subdivision depth limit')
            a=(p[:-1]+p[1:])/2; b=(a[:-1]+a[1:])/2; c=(b[0]+b[1])/2
            stack.extend([(np.array([c,b[1],a[2],p[3]]),depth+1),(np.array([p[0],a[0],b[0],c]),depth+1)])
    return np.asarray(out)

def curve_points(g,step):
    kind=g['type']; closed=g.get('closed',False)
    if kind=='polyline': p=np.array(g['points'],dtype=np.float64)
    elif kind=='bezier': p=_bezier(np.array(g['points'],dtype=np.float64),step/8)
    elif kind=='ellipse':
        r=g['radius']; rz=g.get('radius_z',r); sweep=math.radians(g.get('sweep_degrees',360)); closed=abs(abs(sweep)-TAU)<1e-9
        # Bound chord error, not sample count, then resample by arc length.
        n=max(8,math.ceil(abs(sweep)*max(8,math.sqrt(max(r,rz)/step)*2)))
        t=np.linspace(math.radians(g.get('start_degrees',0)),math.radians(g.get('start_degrees',0))+sweep,n+1)
        p=np.column_stack((r*np.cos(t),np.zeros_like(t),rz*np.sin(t)))
    else:
        turns=g['turns']; n=max(16,math.ceil(abs(turns)*max(32,TAU*math.sqrt(g['radius']/step)*2)))
        t=np.linspace(0,1,n+1); a=TAU*turns*t
        p=np.column_stack((g['radius']*np.cos(a),g['height']*(t-.5),g['radius']*np.sin(a)))
    if len(p)>MAX_CURVE_POINTS: raise DesignError('curve discretization limit')
    # Remove near-duplicate consecutive vertices relative to last kept vertex.
    keep=[0]
    for i in range(1,len(p)):
        if np.linalg.norm(p[i]-p[keep[-1]])>1e-9: keep.append(i)
    p=p[keep]
    if closed and len(p)>1 and np.linalg.norm(p[-1]-p[0])<=1e-9: p=p[:-1]
    if len(p)<(3 if closed else 2): raise DesignError('degenerate curve')
    if closed: p=np.vstack((p,p[0]))
    return p,closed

def plan(layer):
    g,style=layer['geometry'],layer['style']; repeat=layer.get('repeat',{})
    count=repeat.get('count',1); halo=2 if style.get('glow',0)>0 else 1
    if g['type'] in CURVES:
        step=min(style.get('spacing',.012),style.get('width',.014)*1.15)
        points,closed=curve_points(g,step)
        cumulative=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
        segments=max(3 if closed else 1,math.ceil(cumulative[-1]/step)); base=segments+(not closed)
    else:
        points=cumulative=None; closed=False; segments=0; base=int(g['count'])
    if repeat.get('type')=='radial': axis_angle(repeat.get('axis',Y),0)
    if repeat.get('type')=='linear' and (count-1)*np.linalg.norm(repeat['step'])>50:
        raise DesignError('linear repetition extent exceeds 50')
    return Plan(points,cumulative,segments,closed,base,base*count*halo)

def _srgb(h):
    c=np.array([int(h[i:i+2],16)/255 for i in (1,3,5)])
    return np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)

def _particles(g,n,rng):
    # Seeded PCG64; sampling uniform in volume/area where specified.
    if g['type']=='sphere':
        z=1-2*(np.arange(n)+.5)/n; a=np.arange(n)*math.pi*(3-math.sqrt(5)); r=np.sqrt(1-z*z)
        p=np.column_stack((r*np.cos(a),z,r*np.sin(a)))
        radius=g['radius']*(rng.random(n)**(1/3) if g.get('distribution')=='volume' else np.ones(n))
        return p*radius[:,None]
    if g['type']=='torus':
        # Invert v+(tube/radius)*sin(v)=uniform angle by bounded bisection.
        u=rng.uniform(0,TAU,n); target=rng.uniform(0,TAU,n); lo=np.zeros(n); hi=np.full(n,TAU)
        ratio=g['tube_radius']/g['radius']
        for _ in range(32):
            mid=(lo+hi)/2; low=mid+ratio*np.sin(mid)<target; lo=np.where(low,mid,lo); hi=np.where(low,hi,mid)
        v=(lo+hi)/2; a=g['radius']+g['tube_radius']*np.cos(v)
        return np.column_stack((a*np.cos(u),g['tube_radius']*np.sin(v),a*np.sin(u)))
    if g['type']=='disk':
        r0=g.get('inner_radius',0); r=np.sqrt(r0*r0+(g['radius']**2-r0*r0)*(np.arange(n)+.5)/n)
        a=np.arange(n)*math.pi*(3-math.sqrt(5)); return np.column_stack((r*np.cos(a),np.zeros(n),r*np.sin(a)))
    extent=np.asarray(g['extent']); p=rng.uniform(-1,1,(n,3)) if g.get('distribution','uniform')=='uniform' else np.clip(rng.normal(0,1/3,(n,3)),-1,1)
    return p*extent

def build(layer,p,rng):
    g,style=layer['geometry'],layer['style']; n=p.base_count
    if p.points is not None:
        d=np.arange(n)*p.cumulative[-1]/p.segments
        i=np.clip(np.searchsorted(p.cumulative,d,side='right')-1,0,len(p.points)-2)
        delta=p.points[i+1]-p.points[i]; lengths=p.cumulative[i+1]-p.cumulative[i]
        t=delta/lengths[:,None]; xyz=p.points[i]+t*(d-p.cumulative[i])[:,None]
        q=from_x(t); cross=style.get('width',.014)/2.355
        s=np.tile([max(p.cumulative[-1]/p.segments*.70,cross*.8),cross,cross],(n,1))
    elif g['type']=='text':
        from .text import sample_text
        xyz,s=sample_text(g,style,n,rng); q=np.tile([0,0,0,1.],(n,1))
    else:
        xyz=_particles(g,n,rng); q=np.tile([0,0,0,1.],(n,1)); s=np.full((n,3),style.get('size',.012))
    c0=_srgb(style['color']); c1=_srgb(style.get('color_end',style['color']))
    u=np.linspace(0,1,n,endpoint=not p.closed)[:,None]; rgb=c0+(c1-c0)*u; alpha=np.full(n,style.get('opacity',.85))
    glow=style.get('glow',0)
    if glow>0:
        xyz=np.concatenate((xyz,xyz)); q=np.concatenate((q,q)); s=np.concatenate((s,s*(1+2*glow)))
        rgb=np.concatenate((rgb,rgb)); alpha=np.concatenate((alpha,alpha*(.18*glow)))
    repeat=layer.get('repeat',{}); copies=repeat.get('count',1)
    if copies>1:
        ps=[]; qs=[]
        for i in range(copies):
            if repeat['type']=='radial':
                r=axis_angle(repeat.get('axis',Y),math.radians(repeat.get('sweep_degrees',360))*i/copies)
                ps.append(rotate(r,xyz)); qs.append(multiply(r,q))
            else:
                ps.append(xyz+i*np.asarray(repeat['step'])); qs.append(q)
        xyz=np.concatenate(ps); q=np.concatenate(qs); s=np.tile(s,(copies,1)); rgb=np.tile(rgb,(copies,1)); alpha=np.tile(alpha,copies)
    out=Batch(*(np.asarray(a,dtype=np.float32) for a in (xyz,s,q,rgb,alpha)))
    if out.count!=p.total_count or not all(np.isfinite(a).all() for a in vars(out).values()): raise DesignError('invalid generated Gaussian batch')
    return out
