"""Quaternion convention xyzw; active rotations of column vectors."""
import numpy as np
from .schema import DesignError

Y = (0, 1, 0)
IDENTITY = np.array([0., 0., 0., 1.])

def unit(axis):
    a=np.asarray(axis,dtype=np.float64)
    n=np.linalg.norm(a)
    if n < 1e-9: raise DesignError('zero rotation/motion axis')
    return a/n

def axis_angle(axis, radians):
    a=unit(axis); half=np.asarray(radians,dtype=np.float64)/2
    return np.concatenate((np.sin(half)[...,None]*a,np.cos(half)[...,None]),axis=-1)

def multiply(a,b):
    a,b=np.asarray(a),np.asarray(b)
    av,aw=a[...,:3],a[...,3:]; bv,bw=b[...,:3],b[...,3:]
    return np.concatenate((aw*bv+bw*av+np.cross(av,bv),aw*bw-np.sum(av*bv,axis=-1,keepdims=True)),axis=-1)

def rotate(q,v):
    q,v=np.asarray(q),np.asarray(v)
    t=2*np.cross(q[...,:3],v)
    return v+q[...,3:]*t+np.cross(q[...,:3],t)

def from_x(t):
    """Shortest rotation taking +X to unit tangent; transverse sigmas are equal."""
    t=np.asarray(t,dtype=np.float64)
    # atan2 form stays stable for almost antiparallel tangents.
    cross=np.cross([1.,0.,0.],t); n=np.linalg.norm(cross,axis=1)
    axis=np.zeros_like(t); axis[:,1]=1
    good=n>1e-14; axis[good]=cross[good]/n[good,None]
    h=np.arctan2(n,t[:,0])/2
    return np.column_stack((axis*np.sin(h)[:,None],np.cos(h)))

def continuous(q):
    q=np.array(q,dtype=np.float64,copy=True)
    for i in range(1,len(q)):
        if np.dot(q[i-1],q[i])<0: q[i]*=-1
    return q
