"""Smooth a welded scalp transition while preserving lower facial geometry."""
import numpy as np

def smooth_scalp(points, faces, iterations=30):
    points=np.asarray(points,dtype=np.float64)
    groups={}; inverse=[]; unique=[]
    for p in points:
        key=tuple(p.round(6))
        if key not in groups:groups[key]=len(unique);unique.append(p)
        inverse.append(groups[key])
    inverse=np.array(inverse); unique=np.array(unique)
    edges=set()
    for face in faces:
        f=[int(inverse[i]) for i in face]
        edges.update(tuple(sorted((a,b))) for a,b in zip(f,f[1:]+f[:1]) if a!=b)
    if not edges:return np.zeros_like(points)
    edges=np.array(sorted(edges),np.int32);a,b=edges.T
    a,b=edges.T
    weight=1/np.maximum(np.linalg.norm(unique[a]-unique[b],axis=1),.0001)
    degree=np.zeros(len(unique))
    np.add.at(degree,a,weight);np.add.at(degree,b,weight)
    z=unique[:,2]
    def smooth(l,h,x):
        t=np.clip((x-l)/(h-l),0,1);return t*t*(3-2*t)
    gate=smooth(1.475,1.488,z)*(1-smooth(1.505,1.525,z))
    result=unique.copy()
    triangles=np.array([(int(inverse[f[0]]),int(inverse[f[i]]),int(inverse[f[i+1]]))
                        for f in faces for i in range(1,len(f)-1)],np.int32)
    a,b,c=unique[triangles].transpose(1,0,2)
    reference=np.cross(b-a,c-a)
    area2=np.sum(reference*reference,axis=1)
    for _ in range(iterations):
        summed=np.zeros_like(result)
        np.add.at(summed,edges[:,0],result[edges[:,1]]*weight[:,None])
        np.add.at(summed,edges[:,1],result[edges[:,0]]*weight[:,None])
        trial=result+.4*gate[:,None]*(summed/np.maximum(degree[:,None],1e-12)-result)
        delta=trial-unique
        length=np.linalg.norm(delta,axis=1)
        delta*=np.minimum(1.,.002/np.maximum(length,1e-15))[:,None]
        # Backtrack locally whenever a triangle approaches inversion.
        for _ in range(12):
            a,b,c=(unique+delta)[triangles].transpose(1,0,2)
            oriented=np.sum(np.cross(b-a,c-a)*reference,axis=1)
            bad=(area2>1e-20)&(oriented<.2*area2)
            if not bad.any():break
            delta[np.unique(triangles[bad])]*=.5
        result=unique+delta
    return delta[inverse]
