"""Improve local scalp triangulation without moving vertices or UV seams."""
from collections import defaultdict
import numpy as np

def improve_scalp(points, faces, uv, passes=8):
    points=np.asarray(points,dtype=np.float64)
    faces=np.array(faces,dtype=np.int32,copy=True)
    uv=np.array(uv,dtype=np.float64,copy=True)
    if faces.shape[1:]!=(3,) or uv.shape!=(len(faces),3,2):
        raise ValueError('Expected triangles and per-corner UVs')
    def normal(f):
        a,b,c=points[f]
        n=np.cross(b-a,c-a);length=np.linalg.norm(n)
        return n/max(length,1e-20)
    def uv_area(q):
        a,b=q[1:]-q[0]
        return a[0]*b[1]-a[1]*b[0]
    def edges(f):
        return [tuple(sorted((int(a),int(b)))) for a,b in zip(f,np.roll(f,-1))]
    adjacency=defaultdict(set)
    for i,f in enumerate(faces):
        for e in edges(f):adjacency[e].add(i)
    def angle(a,b):
        return float(np.arccos(np.clip(np.dot(a,b),-1,1)))
    def score(ids, replacement):
        normals={i:normal(replacement.get(i,faces[i])) for i in ids}
        pairs=set()
        for i in ids:
            f=replacement.get(i,faces[i])
            for e in edges(f):
                adjacent=(adjacency.get(e,set())-set(replacement))|{j for j,g in replacement.items() if e in edges(g)}
                if len(adjacent)==2:pairs.add(tuple(sorted(adjacent)))
        values=[]
        for i,j in pairs:
            ni=normals.get(i)
            if ni is None:ni=normal(replacement.get(i,faces[i]))
            nj=normals.get(j)
            if nj is None:nj=normal(replacement.get(j,faces[j]))
            values.append(angle(ni,nj))
        return max(values,default=0.),sum(v*v for v in values)
    changed=0
    for _ in range(passes):
        candidates=[]
        for e,ids in list(adjacency.items()):
            if len(ids)!=2:continue
            a,b=e
            if not 1.487<=float((points[a,2]+points[b,2])*.5)<=1.512:continue
            i,j=sorted(ids);value=angle(normal(faces[i]),normal(faces[j]))
            if value>np.deg2rad(25):candidates.append((value,e))
        progress=0
        for _,e in sorted(candidates,reverse=True):
            ids=adjacency.get(e,set())
            if len(ids)!=2:continue
            i,j=sorted(ids);f,g=faces[i].tolist(),faces[j].tolist()
            a,b=e
            if not any(f[k]==a and f[(k+1)%3]==b for k in range(3)):a,b=b,a
            if not any(g[k]==b and g[(k+1)%3]==a for k in range(3)):continue
            c=next(x for x in f if x not in e);d=next(x for x in g if x not in e)
            if c==d or adjacency.get(tuple(sorted((c,d)))):continue
            uq={v:q for v,q in zip(f,uv[i])}
            if any(v in uq and np.linalg.norm(uq[v]-q)>1e-6 for v,q in zip(g,uv[j])):continue
            uq.update({v:q for v,q in zip(g,uv[j]) if v not in uq})
            nf=np.array([c,d,b]);ng=np.array([d,c,a])
            qu=np.array([uq[v] for v in nf]);qv=np.array([uq[v] for v in ng])
            old_areas=[uv_area(uv[i]),uv_area(uv[j])]
            if min(abs(x) for x in old_areas)<1e-12 or old_areas[0]*old_areas[1]<=0:continue
            if uv_area(qu)*old_areas[0]<=1e-18 or uv_area(qv)*old_areas[0]<=1e-18:continue
            ref=normal(faces[i])+normal(faces[j])
            if np.dot(normal(nf),ref)<.5 or np.dot(normal(ng),ref)<.5:continue
            neighborhood={i,j}
            for k in (i,j):
                for edge in edges(faces[k]):neighborhood.update(adjacency[edge])
            replacement={i:nf,j:ng}
            before=score(neighborhood,{})
            after=score(neighborhood,replacement)
            if after[0]>before[0]+1e-8 or after[1]+1e-6>=before[1]:continue
            for k in (i,j):
                for edge in edges(faces[k]):adjacency[edge].discard(k)
            faces[i],faces[j]=nf,ng;uv[i],uv[j]=qu,qv
            for k in (i,j):
                for edge in edges(faces[k]):adjacency[edge].add(k)
            changed+=1;progress+=1
        if not progress:break
    return faces,uv,changed
