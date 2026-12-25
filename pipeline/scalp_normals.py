"""Compute seam-consistent, angle-weighted normals for the complexion."""
import numpy as np

def complexion_normals(points, faces):
    points=np.asarray(points,dtype=np.float64)
    groups={};inverse=[];unique=[]
    for point in points:
        key=tuple(point.round(6))
        if key not in groups:groups[key]=len(unique);unique.append(point)
        inverse.append(groups[key])
    inverse=np.array(inverse);unique=np.array(unique)
    accum=np.zeros_like(unique)
    for face in faces:
        for j in range(1,len(face)-1):
            ids=inverse[[face[0],face[j],face[j+1]]]
            p=unique[ids]
            cross=np.cross(p[1]-p[0],p[2]-p[0]);length=np.linalg.norm(cross)
            if length<1e-12:continue
            normal=cross/length
            for k in range(3):
                a,b=p[(k+1)%3]-p[k],p[(k+2)%3]-p[k]
                angle=np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))
                accum[ids[k]]+=normal*angle
    length=np.linalg.norm(accum,axis=1)
    accum/=np.maximum(length[:,None],1e-15)
    return accum[inverse],length[inverse]>1e-12
