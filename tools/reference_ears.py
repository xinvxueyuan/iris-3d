"""Extract and fit embedded ear surfaces from the pinned CC0 reference."""
import hashlib
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from mathutils.geometry import barycentric_transform
from reference_face import REFERENCE_SHA256


def subdivide(vertices, faces):
    neighbors = [set() for _ in vertices]
    edges = {}
    for a,b,c in faces:
        for x,y,z in ((a,b,c),(b,c,a),(c,a,b)):
            neighbors[x].add(y)
            neighbors[y].add(x)
            edges.setdefault(tuple(sorted((x,y))),[]).append(z)
    boundary = [set() for _ in vertices]
    for (a,b), opposite in edges.items():
        if len(opposite)==1:
            boundary[a].add(b)
            boundary[b].add(a)
    out = []
    for i,p in enumerate(vertices):
        if len(boundary[i])==2:
            a,b = boundary[i]
            out.append(.75*p+.125*(vertices[a]+vertices[b]))
        elif neighbors[i]:
            n = len(neighbors[i])
            beta = 3/16 if n==3 else 3/(8*n)
            out.append((1-n*beta)*p+beta*vertices[list(neighbors[i])].sum(axis=0))
        else:
            out.append(p)
    edge_ids = {}
    for (a,b), opposite in edges.items():
        edge_ids[(a,b)] = len(out)
        if len(opposite)==2:
            out.append(.375*(vertices[a]+vertices[b])+.125*(vertices[opposite[0]]+vertices[opposite[1]]))
        else:
            out.append(.5*(vertices[a]+vertices[b]))
    result = []
    for a,b,c in faces:
        ab,bc,ca = (edge_ids[tuple(sorted(e))] for e in ((a,b),(b,c),(c,a)))
        result.extend(((a,ab,ca),(b,bc,ab),(c,ca,bc),(ab,bc,ca)))
    return np.array(out),np.array(result,np.int32)


def fit_ears(path, skin_co, skin_faces, skin_normals):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=REFERENCE_SHA256:
        raise ValueError('Unexpected ear reference')
    vertices, faces, group = [], [], ''
    for line in path.open(encoding='utf-8'):
        s = line.split()
        if not s:
            continue
        if s[0]=='v':
            vertices.append((float(s[1]),-float(s[3]),float(s[2])))
        elif s[0]=='g':
            group = ' '.join(s[1:])
        elif s[0]=='f' and group=='body':
            ids = [int(x.split('/')[0])-1 for x in s[1:]]
            faces.extend((ids[0],ids[j],ids[j+1]) for j in range(1,len(ids)-1))
    raw = np.array(vertices)
    faces = np.array(faces,np.int32)
    skin = BVHTree.FromPolygons(skin_co.tolist(),skin_faces,all_triangles=True)
    def smooth(lo,hi,x):
        t = np.clip((x-lo)/(hi-lo),0,1)
        return t*t*(3-2*t)
    body = raw[np.unique(faces)]
    bx,by,bz = body.T
    u,v = (by+.4)/.4,(bz-7.23)/.4
    design = np.column_stack((np.ones(len(u)),u,v,u*u,u*v,v*v))
    outside = ((abs(bx)>.45)&(abs(bx)<.84)&(by>-1.2)&(by<.35)&
               (bz>6.65)&(bz<7.85)&(u*u+v*v>1.05**2))
    d, values = design[outside],abs(bx[outside])
    weight = np.ones(len(values))
    for _ in range(4):
        root = np.sqrt(weight)
        baseline = np.linalg.lstsq(d*root[:,None],values*root,rcond=None)[0]
        weight = np.minimum(1.,.025/np.maximum(abs(d@baseline-values),1e-12))
    selected = ((abs(raw[:,0])>.64)&(raw[:,1]>-.90)&(raw[:,1]<.05)&
                (raw[:,2]>6.88)&(raw[:,2]<7.62))
    faces = faces[np.all(selected[faces],axis=1)]
    ids, inverse = np.unique(faces,return_inverse=True)
    faces = inverse.reshape(-1,3)
    raw = raw[ids]
    coords = np.zeros_like(raw)
    valid = np.ones(len(raw),bool)
    for i,(x,y,z) in enumerate(raw):
        side = 1 if x>0 else -1
        yy = (y+1.2454)*.14-.0828-.015
        zz = (z-7.2841)*.122+1.4499+.019
        hit,_,_,_ = skin.ray_cast((side*.4,yy,zz),(-side,0,0),.4)
        if hit is None:
            valid[i] = False
            continue
        gate = smooth(-.82,-.68,y)*(1-smooth(-.10,.03,y))
        gate *= smooth(6.88,6.98,z)*(1-smooth(7.53,7.62,z))
        gate *= smooth(.64,.73,abs(x))
        u,v = (y+.4)/.4,(z-7.23)/.4
        base = np.dot((1,u,v,u*u,u*v,v*v),baseline)
        protrusion = -.0025 + gate*np.clip(.075*(abs(x)-base),-.015,.018)
        coords[i] = (hit.x+side*protrusion, yy, zz)
    faces = faces[np.all(valid[faces],axis=1)]
    used, inverse = np.unique(faces,return_inverse=True)
    coords, faces = coords[used],inverse.reshape(-1,3)
    coords,faces = subdivide(coords,faces)
    q = coords[faces]
    cross = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    normals = np.zeros_like(coords)
    for j in range(3):
        np.add.at(normals,faces[:,j],cross)
    normals /= np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-15)
    for i,p in enumerate(coords):
        side = 1 if p[0]>0 else -1
        hit,_,face,_ = skin.ray_cast((side*.4,p[1],p[2]),(-side,0,0),.4)
        if hit is None:
            continue
        height = (p[0]-hit.x)*side
        ids = skin_faces[face]
        xyz = [Vector(skin_co[j]) for j in ids]
        ns = [Vector(skin_normals[j]) for j in ids]
        n = np.array(barycentric_transform(hit,*xyz,*ns).normalized())
        blend = smooth(.0002,.005,height)
        normals[i] = (1-blend)*n+blend*normals[i]
        normals[i] /= max(np.linalg.norm(normals[i]),1e-15)
    return coords.astype(np.float32),normals.astype(np.float32),faces
