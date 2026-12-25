"""Round the upper vault and reduce its height while preserving facial landmarks."""
import numpy as np


def compact_vault(points, normals):
    p = np.asarray(points,np.float64)
    n = np.asarray(normals,np.float64)
    t = np.clip((p[:,2]-1.49)/(1.597-1.49),0,1)
    s = t*t*(3-2*t)
    ds = 6*t*(1-t)/(1.597-1.49)
    out = p.copy()
    out[:,0] = p[:,0]*(1-.045*s)
    out[:,1] = -.01+(p[:,1]+.01)*(1-.045*s)
    out[:,2] = p[:,2]-.022*s
    j = np.zeros((len(p),3,3))
    j[:,0,0] = 1-.045*s
    j[:,1,1] = 1-.045*s
    j[:,0,2] = -.045*p[:,0]*ds
    j[:,1,2] = -.045*(p[:,1]+.01)*ds
    j[:,2,2] = 1-.022*ds
    transformed = np.linalg.solve(j.transpose(0,2,1),n[...,None])[...,0]
    transformed /= np.maximum(np.linalg.norm(transformed,axis=1)[:,None],1e-15)
    # Project the upper vault towards a continuous ellipsoid.
    center = np.array((0.,-.01,1.505))
    radius = np.array((.105,.103,.070))
    radial = (out-center)/radius
    length = np.maximum(np.linalg.norm(radial,axis=1),1e-12)
    projected = center + (out-center)/length[:,None]
    def smooth(lo,hi,x):
        t = np.clip((x-lo)/(hi-lo),0,1)
        return t*t*(3-2*t)
    blend = smooth(1.475,1.525,p[:,2])
    blend *= np.maximum(smooth(-.080,-.045,p[:,1]),smooth(1.500,1.530,p[:,2]))
    out += blend[:,None]*(projected-out)
    ell_normal = (projected-center)/(radius*radius)
    ell_normal /= np.maximum(np.linalg.norm(ell_normal,axis=1)[:,None],1e-15)
    transformed = (1-blend[:,None])*transformed+blend[:,None]*ell_normal
    transformed /= np.maximum(np.linalg.norm(transformed,axis=1)[:,None],1e-15)
    # The source side scalp contains high-frequency shading bands. Blend
    # toward the cranial surface normal away from the facial features.
    side = smooth(1.425,1.455,p[:,2])*(1-smooth(1.505,1.535,p[:,2]))
    side *= smooth(-.080,-.045,p[:,1])
    side_normal = (out-np.array((0.,-.01,1.49)))/np.array((.105,.108,.105))**2
    side_normal /= np.maximum(np.linalg.norm(side_normal,axis=1)[:,None],1e-15)
    transformed = (1-side[:,None])*transformed+side[:,None]*side_normal
    transformed /= np.maximum(np.linalg.norm(transformed,axis=1)[:,None],1e-15)
    return (out-p).astype(np.float32), transformed.astype(np.float32)


def guard_surface(points, faces, shift, normal_delta):
    """Backtrack local displacements on welded vertices near inverted faces."""
    points = np.asarray(points,np.float64)
    faces = np.asarray(faces,np.int32)
    _, inverse = np.unique(points.round(6),axis=0,return_inverse=True)
    inverse = inverse.reshape(-1)
    scale = np.ones(inverse.max()+1)
    q = points[faces]
    ref = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    area = np.sum(ref*ref,axis=1)
    for _ in range(24):
        q = (points+shift*scale[inverse,None])[faces]
        cross = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
        bad = (area>1e-20)&(np.sum(cross*ref,axis=1)<.2*area)
        if not bad.any():
            return (shift*scale[inverse,None]).astype(np.float32), (normal_delta*scale[inverse,None]).astype(np.float32)
        scale[np.unique(inverse[faces[bad]])] *= .5
    raise RuntimeError('Surface guard could not resolve inverted triangles')


def extend_lower_face(points, normals):
    """Lengthen the lower face and shorten the exposed neck at the chin."""
    p = np.asarray(points,np.float64)
    n = np.asarray(normals,np.float64).copy()
    def ramp(lo,hi,x):
        t = np.clip((x-lo)/(hi-lo),0,1)
        return t*t*(3-2*t),6*t*(1-t)/(hi-lo)
    lower,dl = ramp(1.34,1.369,p[:,2])
    upper,du = ramp(1.400,1.440,p[:,2])
    weight = lower*(1-upper)
    derivative = dl*(1-upper)-lower*du
    delta = np.zeros_like(p)
    delta[:,2] = -.015*weight
    n[:,2] /= 1-.015*derivative
    n /= np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-15)
    return delta.astype(np.float32),n.astype(np.float32)


def shape_lips(points, normals):
    """Add a restrained upper and lower lip volume around the source mouth."""
    p = np.asarray(points,np.float64)
    def field(q):
        x,y,z = q.T
        u = (x+.008)/.012
        cupid = .0007*np.exp(-(u/.22)**2)
        upper = .0020*np.exp(-u**4-((z-1.4034+cupid)/.0027)**2)
        lower = .0024*np.exp(-u**4-((z-1.3965)/.0032)**2)
        t = np.clip((y+.085)/.025,0,1)
        return -(upper+lower)*(1-t*t*(3-2*t))
    dy = field(p)
    delta = np.zeros_like(p)
    delta[:,1] = dy
    eps = 1e-6
    grad = np.empty_like(p)
    for axis in range(3):
        d = np.zeros_like(p)
        d[:,axis] = eps
        grad[:,axis] = (field(p+d)-field(p-d))/(2*eps)
    jac = np.tile(np.eye(3),(len(p),1,1))
    jac[:,1,:] += grad
    n = np.linalg.solve(jac.transpose(0,2,1),np.asarray(normals)[...,None])[...,0]
    n /= np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-15)
    return delta.astype(np.float32),n.astype(np.float32)
