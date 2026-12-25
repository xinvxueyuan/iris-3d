"""Build a compact, retargeted anatomical head candidate from the pinned CC0 mesh."""
import argparse
import hashlib
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parent))
from eye_patch_common import SourceLookup, load_patch
from face_texture import face_uv, make_face
from anatomical_lids import build_lids, regularize_morphs, unfold_orbits
from reference_face import REFERENCE_SHA256

p = argparse.ArgumentParser()
for n in ('source','reference','patch','output'):
    p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.is_file() for x in (a.source,a.reference,a.patch)) or a.output.exists():
    raise SystemExit('Invalid paths')
if hashlib.sha256(a.reference.read_bytes()).hexdigest()!=REFERENCE_SHA256:
    raise SystemExit('Reference checksum mismatch')
if not a.execute:
    raise SystemExit('Preview only')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
source = bpy.data.objects['Module_Face_Expressions'].data
source.calc_loop_triangles()
keys = source.shape_keys.key_blocks
original = np.array([np.array([v.co[:] for v in k.data]) for k in keys])
patch = load_patch(a.patch)
unique = {}
for i,(m,q) in enumerate(zip(patch['source_materials'],patch['source_positions'])):
    unique.setdefault((str(m),*q.round(6)),i)
keep = np.array(list(unique.values()))
patch['source_positions'] = patch['source_positions'][keep]
patch['source_materials'] = patch['source_materials'][keep]
patch['corrections'] = patch['corrections'][:,keep]
patch['normal_delta'] = patch['normal_delta'][keep]
lookup = SourceLookup(patch)
raw,polys,group = [],[],''
for line in a.reference.open(encoding='utf-8'):
    s = line.split()
    if not s:
        continue
    if s[0]=='v':
        raw.append((float(s[1]),-float(s[3]),float(s[2])))
    elif s[0]=='g':
        group = ' '.join(s[1:])
    elif s[0]=='f' and group=='body':
        polys.append([int(x.split('/')[0])-1 for x in s[1:]])
raw = np.array(raw)
polys = [f for f in polys if raw[f,2].min()>6.20]
ids = np.unique([i for f in polys for i in f])
remap = {old:i for i,old in enumerate(ids)}
points = raw[ids].copy()
def smooth(lo,hi,x):
    t = np.clip((x-lo)/(hi-lo),0,1)
    return t*t*(3-2*t)
x,y,z = points.T.copy()
ax = abs(x)
u = np.clip((ax-.45)/.20,0,1)
hinge = np.where(ax<.65,.10*u*u,np.maximum(0.,ax-.55))
points[:,0] = np.sign(x)*(.152*ax-.052*hinge)-.0045
points[:,1] = (y+1.2454)*.14-.0828
points[:,2] = ((z-7.2841)*.122+1.4499+.014*(1-smooth(6.95,7.2841,z))
               -.023*smooth(7.65,8.49,z))
# Retarget the posterior skull depth while keeping the facial landmarks fixed.
points[:,1] -= .060*smooth(-.065,.145,points[:,1])
points[:,1] += .042*(1-smooth(1.330,1.368,points[:,2]))*(1-smooth(-.075,-.045,points[:,1]))
cranial = smooth(1.475,1.535,points[:,2])
points[:,0] = -.0045+(points[:,0]+.0045)*(1-.08*cranial)
for cx in (.0423,-.0513):
    dx,dz = points[:,0]-cx,points[:,2]-1.4499
    r = np.sqrt((dx/.023)**2+(dz/.014)**2)
    gate = (1-smooth(.9,2.2,r))*(1-smooth(-.075,-.045,points[:,1]))
    points[:,2] += .45*dz*gate
# Slightly narrower jaw and mouth preserve the stylized proportions.
for axis in (0,):
    dx = points[:,axis]+.0045
    gate = (1-smooth(1.390,1.435,points[:,2]))*(1-smooth(-.075,-.045,points[:,1]))
    points[:,axis] = -.0045+dx*(1-.10*gate)
mouth_shape = (1-smooth(1.390,1.415,points[:,2]))*smooth(1.350,1.370,points[:,2])
mouth_shape *= 1-smooth(-.075,-.045,points[:,1])
mouth_shape *= 1-smooth(.040,.075,abs(points[:,0]+.0045))
points[:,0] = -.0045+(points[:,0]+.0045)*(1-.16*mouth_shape)
faces = [[remap[i] for i in f] for f in polys]
data = bpy.data.meshes.new('Reference head working surface')
data.from_pydata(points.tolist(),[],faces)
data.update()
for p0 in data.polygons:
    p0.use_smooth = True
obj = bpy.data.objects.new('Reference head working surface',data)
bpy.context.scene.collection.objects.link(obj)
sub = obj.modifiers.new('Reference refinement','SUBSURF')
sub.levels = 1
bpy.context.view_layer.update()
ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
ref = ev.data
ref.calc_loop_triangles()
head = np.array([v.co[:] for v in ref.vertices],np.float32)
head_n = np.array([v.normal[:] for v in ref.vertices],np.float32)
head_faces = np.array([t.vertices[:] for t in ref.loop_triangles],np.int32)
# Relax the lower orbital transition without changing the eyelid or nose landmarks.
edges = np.unique(np.sort(np.concatenate((head_faces[:,[0,1]],head_faces[:,[1,2]],
                                        head_faces[:,[2,0]])),axis=1),axis=0)
src = np.concatenate((edges[:,0],edges[:,1]))
dst = np.concatenate((edges[:,1],edges[:,0]))
degree = np.maximum(np.bincount(src,minlength=len(head)),1)
relax = np.zeros(len(head))
for cx in (.0423,-.0513):
    radius = ((head[:,0]-cx)/.030)**2+((head[:,2]-1.431)/.013)**2
    relax = np.maximum(relax,(1-smooth(.4,2.,radius))*(1-smooth(-.075,-.045,head[:,1])))
for _ in range(8):
    avg = np.zeros_like(head)
    np.add.at(avg,src,head[dst])
    head += .5*relax[:,None]*(avg/degree[:,None]-head)
# Fit only the neck to the existing body surface. Keep the jaw and face free.
body_trees = []
for name in ('Module_Body_Skin','Module_Body_Anatomy'):
    m = bpy.data.objects[name].data
    m.calc_loop_triangles()
    body_trees.append(BVHTree.FromPolygons([v.co[:] for v in m.vertices],
                      [t.vertices[:] for t in m.loop_triangles],all_triangles=True))
for i in np.flatnonzero(head[:,2]<1.410):
    p0 = head[i].copy()
    d = np.array((p0[0],p0[1]+.01,0.))
    length = np.linalg.norm(d)
    if length<1e-8:
        continue
    d /= length
    gate = (1-smooth(1.365,1.410,p0[2]))*smooth(-.085,-.055,p0[1])
    if gate<=0:
        continue
    origin = np.array((0.,-.01,p0[2]))+d*.18
    distances = []
    for b in body_trees:
        hit,_,_,_ = b.ray_cast(origin,-d,.18)
        if hit:
            distances.append(np.dot(np.array(hit)-np.array((0.,-.01,p0[2])),d))
    if distances:
        radius = max(distances)*(.96+.04*smooth(1.36,1.39,p0[2]))
        head[i] += d*(min(length,radius)-length)*gate
# Recompute smooth normals only in the fitted neck area.
q = head[head_faces]
cross = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
nn = np.zeros_like(head)
for j in range(3):
    np.add.at(nn,head_faces[:,j],cross)
nn /= np.maximum(np.linalg.norm(nn,axis=1)[:,None],1e-12)
blend = np.maximum(1-smooth(1.385,1.410,head[:,2]),np.minimum(1.,2*relax))
head_n = head_n*(1-blend[:,None])+nn*blend[:,None]
head_n /= np.maximum(np.linalg.norm(head_n,axis=1)[:,None],1e-12)
tree = BVHTree.FromPolygons(head.tolist(),head_faces.tolist(),all_triangles=True)
head_uv = face_uv(head)

# Transfer the original mouth and brow expression fields onto the new surface.
groups = {}
for t in source.loop_triangles:
    groups.setdefault(source.materials[t.material_index].name,[]).extend(t.vertices)
mouth_ids = np.unique(groups['Mouth_3'])
brow_ids = np.unique(groups['Face_3'])
brow_ids = brow_ids[original[0,brow_ids,2]>1.49]
def source_coords(material,indices):
    out = original[:,indices].copy()
    for jj,i in enumerate(indices):
        k = lookup.match(material,original[0,i])
        if k is not None:
            out[:,jj] += patch['corrections'][:,k]
    return out
mouth = source_coords('Mouth_3',mouth_ids)
brow = source_coords('Face_3',brow_ids)
head_morph = np.zeros((len(keys)-1,len(head),3),np.float32)
def transfer(source_keys,query,active,sigma,scale):
    ids = np.flatnonzero(active)
    if not len(ids):
        return
    delta = source_keys[1:]-source_keys[0]
    for begin in range(0,len(ids),256):
        ix = ids[begin:begin+256]
        d = (query[ix,None,:]-source_keys[0,None,:,[0,2]].transpose(1,2,0)) / sigma
        w = np.exp(-.5*np.sum(d*d,axis=2))
        w /= np.maximum(w.sum(axis=1,keepdims=True),1e-20)
        head_morph[:,ix] += np.einsum('ij,kjc->kic',w,delta)*scale

front = head[:,1]<-.065
mouth_query = np.column_stack((-.008+(head[:,0]+.0045)*.28,
                               1.385+(head[:,2]-1.382)*.5))
mouth_gate = (1-smooth(.035,.065,abs(head[:,0]+.0045)))*(1-smooth(.012,.027,abs(head[:,2]-1.382)))*front
before = head_morph.copy()
transfer(mouth,mouth_query,mouth_gate>0,(.0018,.0025),np.array((2.8,.7,1.8)))
head_morph = before+(head_morph-before)*mouth_gate[None,:,None]
brow_query = head[:,[0,2]].copy()
brow_query[:,1] += .022
brow_gate = (1-smooth(.012,.026,abs(head[:,2]-1.478)))*front
before = head_morph.copy()
transfer(brow,brow_query,brow_gate>0,(.009,.006),np.ones(3))
head_morph = before+(head_morph-before)*brow_gate[None,:,None]

rig = bpy.data.objects['Iris']
eyes = {s:np.array(rig.data.bones['Eye.'+label].head_local) for s,label in ((1,'L'),(-1,'R'))}
rx,ry,rz = .021,.0206,.0168
def eye_y(x,z,c):
    q = 1-((x-c[0])/rx)**2-((z-c[2])/rz)**2
    return c[1]-ry*np.sqrt(max(q,1e-6))
head,head_faces,head_n,head_uv,head_morph,rim_paths = build_lids(
    head,head_faces,head_n,head_uv,head_morph,eyes,patch['key_names'],smooth)
head,head_n = unfold_orbits(head,head_faces,head_n)
head_uv = face_uv(head)
head_morph = regularize_morphs(head,head_faces,head_morph)

# Reproject the source brows and iris, and retire the old mouth.
source_n = np.array([v.normal[:] for v in source.vertices])
positions = list(patch['source_positions'])
materials = list(patch['source_materials'])
corrections = [patch['corrections'][:,j].copy() for j in range(len(positions))]
normal_deltas = list(patch['normal_delta'])
entries = {(str(m),*q.round(6)):i for i,(m,q) in enumerate(zip(materials,positions))}
def entry(material,i):
    token = (material,*original[0,i].astype(np.float32).round(6))
    if token in entries:
        return entries[token]
    j = lookup.match(material,original[0,i])
    if j is not None:
        entries[token] = j
        return j
    j = len(positions)
    positions.append(original[0,i].astype(np.float32))
    materials.append(material)
    corrections.append(np.zeros((len(keys),3),np.float32))
    normal_deltas.append(np.zeros(3,np.float32))
    entries[token] = j
    return j
done = set()
for i in mouth_ids:
    j = entry('Mouth_3',i)
    if j in done:
        continue
    corrections[j][:,1] += .08
    done.add(j)
for i in brow_ids:
    j = entry('Face_3',i)
    for k in range(len(keys)):
        p0 = original[k,i]+corrections[j][k]
        p0[2] -= .022
        hit,_,_,_ = tree.ray_cast((p0[0],-.4,p0[2]),(0,1,0),.6)
        if hit:
            p0[1] = hit.y-.0006
            corrections[j][k] = p0-original[k,i]
# Keep the reprojected brow strips facing their source pose. Ray hits on
# neighboring facets can otherwise introduce a fold in a narrow strip.
brow_entries = {int(i):entry('Face_3',int(i)) for i in brow_ids}
brow_faces = np.array([t.vertices[:] for t in source.loop_triangles
                       if source.materials[t.material_index].name=='Face_3'
                       and any(i in brow_entries for i in t.vertices)],np.int32)
for k in range(len(keys)):
    basis = original[k,brow_faces]
    rest = np.cross(basis[:,1]-basis[:,0],basis[:,2]-basis[:,0])
    area = np.linalg.norm(rest,axis=1)
    normal = rest/np.maximum(area[:,None],1e-20)
    for _ in range(24):
        posed = original[k].copy()
        for i,j in brow_entries.items():
            posed[i] += corrections[j][k]
        q = posed[brow_faces]
        signed = (np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])*normal).sum(axis=1)
        bad = np.flatnonzero((signed<0)&(area>1e-12))
        if not len(bad):
            break
        t,n = q[bad],normal[bad]
        g1 = np.cross(t[:,2]-t[:,0],n)
        g2 = np.cross(n,t[:,1]-t[:,0])
        gs = (-g1-g2,g1,g2)
        den = sum((g*g).sum(axis=1) for g in gs)
        scale = (area[bad]*.03-signed[bad])/np.maximum(den,1e-20)
        updates = {}
        for corner,g in enumerate(gs):
            for row,i in enumerate(brow_faces[bad,corner]):
                if int(i) in brow_entries:
                    j = brow_entries[int(i)]
                    updates.setdefault(j,[]).append(g[row]*scale[row])
        for j,values in updates.items():
            corrections[j][k] += .7*np.mean(values,axis=0)
done = set()
for i in np.unique(groups['Iris_1']):
    j = entry('Iris_1',i)
    if j in done:
        continue
    side = 1 if original[0,i,0]>0 else -1
    c = eyes[side]
    previous = corrections[j].copy()
    for k,key in enumerate(keys):
        p0 = original[k,i]+previous[k]
        p0[[0,2]] = c[[0,2]]+.68*(p0[[0,2]]-c[[0,2]])
        p0[1] = eye_y(p0[0],p0[2],c)-.0004
        corrections[j][k] = p0-original[k,i]
    p0 = original[0,i]+corrections[j][0]
    n = (p0-c)/np.array((rx*rx,ry*ry,rz*rz))
    normal_deltas[j] = n/np.linalg.norm(n)-source_n[i]
    done.add(j)

verts,ns,uvs,weights = list(head),list(head_n),list(head_uv),list(smooth(1.35,1.395,head[:,2]))
faces,slots = head_faces.tolist(),[2]*len(head_faces)
morph_parts = [head_morph]
# A tapered upper lid margin follows the actual rim vertices in every pose.
for side,ids in rim_paths.items():
    path = head[ids]
    t = (path[:,0]-path[0,0])/(path[-1,0]-path[0,0])
    width = .00005+.00065*np.maximum(0,np.sin(np.pi*np.clip(t,0,1)))**.7
    lower = path.copy()
    lower[:,1] -= .00045
    upper = lower.copy()
    upper[:,2] += width
    strip = np.stack((lower,upper),axis=1).reshape(-1,3)
    start = len(verts)
    verts.extend(strip)
    ns.extend(np.repeat(head_n[ids],2,axis=0))
    uvs.extend(np.full((len(strip),2),.5))
    weights.extend(np.ones(len(strip)))
    for j in range(len(ids)-1):
        a0 = start+2*j
        faces.extend(((a0,a0+2,a0+1),(a0+1,a0+2,a0+3)))
        slots.extend((1,1))
    morph_parts.append(np.repeat(head_morph[:,ids],2,axis=1))
for side,c in eyes.items():
    start = len(verts)
    seg,lat = 64,32
    # A closed ellipsoid with unique poles.
    eye = [(0,0,1)]
    for i in range(1,lat):
        phi = np.pi*i/lat
        eye.extend((np.sin(phi)*np.cos(2*np.pi*j/seg),
                    np.sin(phi)*np.sin(2*np.pi*j/seg),np.cos(phi)) for j in range(seg))
    eye.append((0,0,-1))
    eye = np.array(eye)
    xyz = c+eye*np.array((rx,ry,rz))
    en = eye/np.array((rx,ry,rz))
    en /= np.linalg.norm(en,axis=1)[:,None]
    verts.extend(xyz);ns.extend(en);uvs.extend(np.full((len(eye),2),.5));weights.extend(np.ones(len(eye)))
    for j in range(seg):
        k = (j+1)%seg
        faces.append((start,start+1+j,start+1+k));slots.append(0)
    for r in range(lat-2):
        a0,b0 = start+1+r*seg,start+1+(r+1)*seg
        for j in range(seg):
            k = (j+1)%seg
            faces.extend(((a0+j,b0+j,b0+k),(a0+j,b0+k,a0+k)));slots.extend((0,0))
    bottom = start+len(eye)-1
    for j in range(seg):
        a0 = start+1+(lat-2)*seg
        faces.append((a0+j,bottom,a0+(j+1)%seg));slots.append(0)
    em = np.zeros((len(keys)-1,len(eye),3),np.float32)
    morph_parts.append(em)
cut_faces = np.array([original[0,list(t.vertices)] for t in source.loop_triangles
                      if source.materials[t.material_index].name=='Complexion_0'],np.float32)
patch.update(source_positions=np.array(positions,np.float32),source_materials=np.array(materials),
             corrections=np.array(corrections,np.float32).transpose(1,0,2),
             normal_delta=np.array(normal_deltas,np.float32),
             vertices=np.array(verts,np.float32),normals=np.array(ns,np.float32),uv=np.array(uvs,np.float32),
             triangles=np.array(faces,np.int32),slots=np.array(slots,np.int32),
             morphs=np.concatenate(morph_parts,axis=1),head_weights=np.array(weights,np.float32),
             cut_faces=cut_faces,skin_rgb=make_face(mouth_z=1.382,mouth_x=-.0045))
with a.output.open('xb') as stream:
    np.savez_compressed(stream,**patch)
print('ANATOMICAL_HEAD',len(verts),'vertices',len(faces),'triangles',flush=True)
