"""Align the frontal Iris surface to the pinned CC0 MakeHuman reference."""
import hashlib

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

REFERENCE_SHA256 = '8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c'


def reference_fit(path, co, skin_faces, attachment_ids, source_normals):
    if hashlib.sha256(path.read_bytes()).hexdigest() != REFERENCE_SHA256:
        raise ValueError('Unexpected MakeHuman reference')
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
    vertices = np.array(vertices)
    vertices[:,0] = vertices[:,0]*.152-.0045
    vertices[:,1] = (vertices[:,1]+1.2454)*.14-.0828
    vertices[:,2] = (vertices[:,2]-7.2841)*.122+1.4499
    faces = np.array(faces,np.int32)
    q = vertices[faces]
    cross = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    normals = np.zeros_like(vertices)
    for j in range(3):
        np.add.at(normals,faces[:,j],cross)
    normals /= np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-15)
    ref = BVHTree.FromPolygons(vertices.tolist(),faces.tolist(),all_triangles=True)
    skin = BVHTree.FromPolygons(co.tolist(),skin_faces,all_triangles=True)
    def smooth(lo,hi,x):
        t = np.clip((x-lo)/(hi-lo),0,1)
        return t*t*(3-2*t)
    shift = np.zeros_like(co,dtype=np.float32)
    normal_delta = np.zeros_like(co,dtype=np.float32)
    cache = {}
    for i in attachment_ids:
        x,y,z = co[i]
        if not (1.375<z<1.545 and abs(x)<.115 and y<-.025):
            continue
        key = (round(float(x),6),round(float(z),6))
        if key not in cache:
            s,_,_,_ = skin.ray_cast((x,-.4,z),(0,1,0),.6)
            r,_,face,_ = ref.ray_cast((x,-.4,z),(0,1,0),.6)
            if s is None or r is None or s.y>-.04 or r.y>-.04:
                cache[key] = None
            else:
                ids = faces[face]
                xyz = [Vector(vertices[j]) for j in ids]
                ns = [Vector(normals[j]) for j in ids]
                n = np.array(barycentric_transform(r,*xyz,*ns).normalized())
                cache[key] = (s.y,r.y,n)
        sample = cache[key]
        if sample is None:
            continue
        sy,ry,rn = sample
        if abs(y-sy)>.040:
            continue
        cx = .0423 if x>0 else -.0513
        eye_r = np.sqrt(((x-cx)/.0265)**2+((z-1.4501)/.017)**2)
        # Transfer the orbital and temporal contour, preserving the Iris nose,
        # lips, jaw and neck landmarks.
        gate = smooth(1.453,1.474,z)*(1-smooth(1.490,1.520,z))
        gate *= smooth(.020,.055,abs(x+.0045))*(1-smooth(.090,.115,abs(x)))
        gate *= 1-smooth(-.045,-.025,sy)
        gate *= smooth(1.05,1.45,eye_r)
        shift[i,1] = gate*np.clip(ry-sy,-.025,.025)
        normal_delta[i] = gate*(rn-source_normals[i])
    return shift, normal_delta
