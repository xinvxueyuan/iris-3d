"""Smooth a welded scalp transition while preserving lower facial geometry."""
from collections import defaultdict
import numpy as np

def smooth_scalp(points, faces, iterations=5):
    points=np.asarray(points,dtype=np.float64)
    groups={}; inverse=[]; unique=[]
    for p in points:
        key=tuple(p.round(7))
        if key not in groups:groups[key]=len(unique);unique.append(p)
        inverse.append(groups[key])
    inverse=np.array(inverse); unique=np.array(unique)
    edges=set()
    for face in faces:
        f=[int(inverse[i]) for i in face]
        edges.update(tuple(sorted((a,b))) for a,b in zip(f,f[1:]+f[:1]) if a!=b)
    if not edges:return np.zeros_like(points)
    edges=np.array(sorted(edges),np.int32);a,b=edges.T
    z=unique[:,2]
    def smooth(l,h,x):
        t=np.clip((x-l)/(h-l),0,1);return t*t*(3-2*t)
    gate=smooth(1.477,1.490,z)*(1-smooth(1.508,1.530,z))
    result=unique.copy()
    for _ in range(iterations):
        summed=np.zeros_like(result);degree=np.zeros(len(result))
        for x,y in ((a,b),(b,a)):
            np.add.at(summed,x,result[y]);np.add.at(degree,x,1)
        step=(summed/np.maximum(degree[:,None],1)-result)*(.35*gate[:,None])
        result+=step
    delta=result-unique
    length=np.linalg.norm(delta,axis=1)
    delta*=np.minimum(1.,.0015/np.maximum(length,1e-15))[:,None]
    triangles=np.array([(int(inverse[f[0]]),int(inverse[f[i]]),int(inverse[f[i+1]]))
                        for f in faces for i in range(1,len(f)-1)],np.int32)
    a,b,c=unique[triangles].transpose(1,0,2)
    reference=np.cross(b-a,c-a)
    area2=np.sum(reference*reference,axis=1)
    for _ in range(12):
        a,b,c=(unique+delta)[triangles].transpose(1,0,2)
        oriented=np.sum(np.cross(b-a,c-a)*reference,axis=1)
        bad=(area2>1e-20)&(oriented<.35*area2)
        if not bad.any():break
        delta[np.unique(triangles[bad])]*=.5
    return delta[inverse]
