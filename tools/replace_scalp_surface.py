"""Cut the original upper scalp and bridge a smooth, hairless cranial surface."""
import argparse
import json
import math
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

p=argparse.ArgumentParser()
for n in ('source','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
p.add_argument('--smooth-transition',action='store_true')
p.add_argument('--tangent-transition',action='store_true',help='Match radial slopes at the scalp rim')
p.add_argument('--welded-normals',action='store_true',help='Share angle-weighted normals across complexion seams')
p.add_argument('--retriangulate',action='store_true',help='Optimize local UV-safe scalp diagonals')
p.add_argument('--preview-render',action='store_true',help='Write a small review image instead of a Blender project')
p.add_argument('--geometry-audit',action='store_true',help='Print seam metrics without writing a project')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists():raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj=bpy.data.objects['Module_Face_Expressions'];old=obj.data
keys=old.shape_keys.key_blocks if old.shape_keys else []
key_names=[k.name for k in keys]; key_values=[k.value for k in keys]
coords=[np.array([v.co[:] for v in k.data],float) for k in keys] if keys else [
    np.array([v.co[:] for v in old.vertices],float)]
basis=coords[0]; verts=list(basis.copy()); key_co=[list(v.copy()) for v in coords]
weights=[{g.group:g.weight for g in v.groups} for v in old.vertices]
group_names=[g.name for g in obj.vertex_groups]
uv0=old.uv_layers.active.data; mats=list(old.materials)
uvm=old.uv_layers['UV_Skin_Micro'].data
base=1.492; faces=[]; material_ids=[]; face_uv=[]; face_micro=[]; boundary={}
def crossing(i,j):
    t=(base-basis[i,2])/(basis[j,2]-basis[i,2])
    pos=basis[i]*(1-t)+basis[j]*t
    key=tuple(np.round(pos,7))
    if key in boundary:return boundary[key],t
    idx=len(verts);boundary[key]=idx;verts.append(pos)
    for k,values in enumerate(coords):key_co[k].append(values[i]*(1-t)+values[j]*t)
    w={}
    for group in weights[i].keys()|weights[j].keys():
        w[group]=weights[i].get(group,0)*(1-t)+weights[j].get(group,0)*t
    weights.append(w)
    return idx,t
for poly in old.polygons:
    ids=list(poly.vertices); loops=list(poly.loop_indices)
    tex=[np.array(uv0[l].uv[:]) for l in loops]
    micro=[np.array(uvm[l].uv[:]) for l in loops]
    if mats[poly.material_index].name!='Complexion_0':
        faces.append(ids);material_ids.append(poly.material_index);face_uv.append(tex);face_micro.append(micro);continue
    result=[];q=[];qm=[]
    for k,i in enumerate(ids):
        j=ids[(k+1)%len(ids)];u,v=tex[k],tex[(k+1)%len(ids)]
        inside=basis[i,2]<=base; next_inside=basis[j,2]<=base
        if inside:result.append(i);q.append(u);qm.append(micro[k])
        if inside!=next_inside:
            idx,t=crossing(i,j);result.append(idx);q.append(u*(1-t)+v*t)
            qm.append(micro[k]*(1-t)+micro[(k+1)%len(ids)]*t)
    if len(result)>=3:
        faces.append(result);material_ids.append(poly.material_index);face_uv.append(q);face_micro.append(qm)
rim=sorted(boundary.values(),key=lambda i:math.atan2(verts[i][1]+.01,verts[i][0]))
if len(rim)<40:raise RuntimeError('Insufficient scalp boundary')
# Blend the old forehead and occiput into a smooth elliptical seam.
skin_vertices={i for f,mat in zip(faces,material_ids) if mats[mat].name=='Complexion_0' for i in f}
for i in skin_vertices:
    pos=np.array(verts[i]);x,y,z=pos
    t=np.clip((z-1.467)/(base-1.467),0,1);t=t*t*(3-2*t)
    theta=math.atan2((y+.01)/.105,x/.106)
    target=np.array((.106*math.cos(theta),-.01+.105*math.sin(theta)))
    change=np.array((*(t*(target-pos[:2])),0.))
    verts[i]=pos+change
    for values in key_co:values[i]=np.array(values[i])+change
head_group=obj.vertex_groups['Head'].index
cap_mat=next(i for i,m in enumerate(mats) if m.name=='Complexion_0')
rim_uv={}
for f,mat,tex in zip(faces,material_ids,face_uv):
    if mat==cap_mat:
        for i,q in zip(f,tex):
            if i in boundary.values():rim_uv.setdefault(i,np.array(q))
if any(i not in rim_uv for i in rim):raise RuntimeError('Missing rim UV')
center_uv=np.mean([rim_uv[i] for i in rim],axis=0)
ring_uv=[rim_uv[i] for i in rim]
rim_slopes={}
if a.tangent_transition:
    sample=np.array([verts[i] for i in skin_vertices if base-.012<verts[i][2]<base-.0005])
    angles=np.arctan2(sample[:,1]+.01,sample[:,0])
    radii=np.hypot(sample[:,0],sample[:,1]+.01)
    dz=sample[:,2]-base
    for i in rim:
        theta=math.atan2(verts[i][1]+.01,verts[i][0])
        da=np.arctan2(np.sin(angles-theta),np.cos(angles-theta))
        w=np.exp(-.5*(da/.065)**2-.5*(dz/.006)**2)
        radius=math.hypot(verts[i][0],verts[i][1]+.01)
        slope=np.sum(w*dz*(radii-radius))/max(1e-12,np.sum(w*dz*dz))
        rim_slopes[i]=float(np.clip(slope,-1.2,1.2))
previous=rim
for r in range(1,25):
    t=r/25*math.pi/2; ring=[]
    for i in rim:
        pos=np.array(verts[i]);theta=math.atan2(pos[1]+.01,pos[0])
        radius=math.hypot(pos[0],pos[1]+.01)
        blend=min(1,r/7);blend=blend*blend*(3-2*blend)
        height=.105*math.sin(t)
        if a.tangent_transition:
            join=.030
            if height<join:
                u=height/join
                target=.109*(1-(join/.105)**2)**.425
                slope=-.109*.85*join/.105**2*(1-(join/.105)**2)**(-.575)
                radius=((2*u**3-3*u**2+1)*radius+(u**3-2*u**2+u)*join*rim_slopes[i]
                        +(-2*u**3+3*u**2)*target+(u**3-u**2)*join*slope)
            else:radius=.109*(1-(height/.105)**2)**.425
        else:radius=((1-blend)*radius+blend*.109)*math.cos(t)**.85
        point=np.array((radius*math.cos(theta),-.01+radius*math.sin(theta),base+height))
        idx=len(verts);verts.append(point);ring.append(idx);weights.append({head_group:1.})
        for k in range(len(key_co)):key_co[k].append(point.copy())
    for j in range(len(rim)):
        k=(j+1)%len(rim);faces.append((previous[j],previous[k],ring[k],ring[j]))
        material_ids.append(cap_mat)
        def blend_uv(index,level):
            t=level/25
            return (1-t)*rim_uv[rim[index]]+t*center_uv
        face_uv.append([blend_uv(j,r-1),blend_uv(k,r-1),blend_uv(k,r),blend_uv(j,r)])
        face_micro.append([np.array(q)*16 for q in face_uv[-1]])
    previous=ring
idx=len(verts);point=np.array((0,-.01,base+.105));verts.append(point);weights.append({head_group:1.})
for values in key_co:values.append(point.copy())
for j in range(len(rim)):
    k=(j+1)%len(rim);faces.append((previous[j],previous[k],idx));material_ids.append(cap_mat)
    face_uv.append([blend_uv(j,24),blend_uv(k,24),center_uv])
    face_micro.append([np.array(q)*16 for q in face_uv[-1]])
# The source eyebrow strips sit well in front of the exposed forehead.
# Re-seat only those strips; eyelids and lashes remain untouched.
skin_faces=[f for f,mat in zip(faces,material_ids) if mat==cap_mat]
skin_tree=BVHTree.FromPolygons(np.array(verts).tolist(),skin_faces)
brow_ids={i for f,mat in zip(faces,material_ids) if mats[mat].name=='Face_3'
          for i in f if verts[i][2]>1.491 and verts[i][1]<-.125}
for i in brow_ids:
    pos=np.array(verts[i])
    hit,normal,_,distance=skin_tree.ray_cast((pos[0],-.4,pos[2]),(0,1,0),.5)
    if hit is None:continue
    change=np.array((0.,hit.y-.0012-pos[1],0.))
    verts[i]=pos+change
    for values in key_co:values[i]=np.array(values[i])+change
if a.smooth_transition:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
    from scalp_smoothing import smooth_scalp
    skin_faces=[f for f,mat in zip(faces,material_ids) if mat==cap_mat]
    change=smooth_scalp(np.array(verts),skin_faces)
    # Only the complexion participates; leave eyes, brows and mouth unchanged.
    skin_ids={i for f in skin_faces for i in f}
    for i in skin_ids:
        verts[i]=np.array(verts[i])+change[i]
        for values in key_co:values[i]=np.array(values[i])+change[i]
if a.retriangulate:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
    from scalp_retriangulate import improve_scalp
    triangles=[]; texcoords=[]; owners=[]; micro_by_corner={}
    for pi,(face,mat,tex,mic) in enumerate(zip(faces,material_ids,face_uv,face_micro)):
        if mat!=cap_mat:continue
        for i,q,mq in zip(face,tex,mic):
            micro_by_corner[(i,*np.round(q,7))]=mq
        for j in range(1,len(face)-1):
            corners=(0,j,j+1)
            triangles.append([face[k] for k in corners])
            texcoords.append([tex[k] for k in corners]);owners.append(pi)
    triangles=np.array(triangles);texcoords=np.array(texcoords)
    revised,revised_uv,flips=improve_scalp(np.array(verts),triangles,texcoords)
    changed=np.any(revised!=triangles,axis=1)
    affected=set(np.array(owners)[changed].tolist())
    if affected:
        by_owner={}
        for i,owner in enumerate(owners):by_owner.setdefault(owner,[]).append(i)
        nf=[];nm=[];nu=[];nmi=[]
        for pi,(face,mat,tex,mic) in enumerate(zip(faces,material_ids,face_uv,face_micro)):
            if pi not in affected:
                nf.append(face);nm.append(mat);nu.append(tex);nmi.append(mic);continue
            for i in by_owner[pi]:
                f=revised[i].tolist();q=revised_uv[i]
                nf.append(f);nm.append(mat);nu.append(q)
                nmi.append([micro_by_corner[(v,*np.round(t,7))] for v,t in zip(f,q)])
        faces,material_ids,face_uv,face_micro=nf,nm,nu,nmi
    print('SCALP_FLIPS',flips,'affected polygons',len(affected),flush=True)
if a.geometry_audit:
    from collections import defaultdict
    points=np.array(verts)
    triangles=np.array([(f[0],f[i],f[i+1]) for f,mat in zip(faces,material_ids)
                        if mat==cap_mat for i in range(1,len(f)-1)])
    q=points[triangles];normal=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    area=np.linalg.norm(normal,axis=1)
    normal/=np.maximum(area[:,None],1e-20)
    edges=defaultdict(list)
    for i,t in enumerate(q):
        ids=[tuple(v.round(6)) for v in t]
        for x,y in zip(ids,ids[1:]+ids[:1]):
            if x!=y:edges[tuple(sorted((x,y)))].append(i)
    angles=[]
    for (x,y),ids in edges.items():
        if len(ids)==2 and 1.49<=(x[2]+y[2])/2<=1.515 and min(area[ids])>1e-12:
            angles.append(np.degrees(np.arccos(np.clip(normal[ids[0]]@normal[ids[1]],-1,1))))
    print('SCALP_GEOMETRY',json.dumps({'edges':len(angles),
          'dihedral_p50_p95_max_deg':np.quantile(angles,[.5,.95,1]).tolist(),
          'edges_over_30_deg':int(np.sum(np.array(angles)>30)),
          'degenerate_triangles':int((area<1e-12).sum())}),flush=True)
    raise SystemExit(0)
mesh=bpy.data.meshes.new('Continuous bare head')
mesh.from_pydata(np.array(verts).tolist(),[],faces);mesh.update()
for mat in mats:mesh.materials.append(mat)
for poly,mat in zip(mesh.polygons,material_ids):poly.material_index=mat;poly.use_smooth=True
if a.welded_normals:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
    from scalp_normals import complexion_normals
    skin_faces=[f for f,mat in zip(faces,material_ids) if mat==cap_mat]
    normals,valid=complexion_normals(verts,skin_faces)
    corner=np.empty(len(mesh.loops)*3,np.float32)
    mesh.corner_normals.foreach_get('vector',corner)
    corner=corner.reshape(-1,3)
    for poly,mat in zip(mesh.polygons,material_ids):
        if mat!=cap_mat:continue
        for loop in poly.loop_indices:
            index=mesh.loops[loop].vertex_index
            if valid[index]:corner[loop]=normals[index]
    mesh.normals_split_custom_set(corner.tolist())
layer=mesh.uv_layers.new(name='UVMap')
layer.data.foreach_set('uv',np.array([q for f in face_uv for q in f],np.float32).ravel())
micro=mesh.uv_layers.new(name='UV_Skin_Micro')
micro.data.foreach_set('uv',np.array([q for f in face_micro for q in f],np.float32).ravel())
mesh.uv_layers.active_index=0
obj.data=mesh
for name in group_names:obj.vertex_groups.new(name=name)
for i,w in enumerate(weights):
    for group,value in w.items():
        if value>1e-7:obj.vertex_groups[group].add([i],float(value),'REPLACE')
for name,values,value in zip(key_names,key_co,key_values):
    key=obj.shape_key_add(name=name,from_mix=False)
    key.data.foreach_set('co',np.array(values,np.float32).ravel())
    key.value=value
hidden=[]
for o in list(bpy.data.objects):
    if o.name.startswith(('Module_Hair_Hair','Module_Wisps_Hair','Module_Flowers_Flowers','Module_Ribbons_Ribbon')):
        hidden.append(o.name);bpy.data.objects.remove(o,do_unlink=True)
report={'boundary_vertices':len(rim),'vertices':len(verts),'shape_keys':len(key_names),
        'top_z_m':base+.105,'removed_modules':hidden}
print('BARE_HEAD_BRIDGE',json.dumps(report),flush=True)
if a.execute:
    a.output.mkdir(parents=True);bpy.context.preferences.filepaths.save_version=0
    if a.preview_render:
        from mathutils import Vector
        scene=bpy.context.scene
        keep={'Module_Face_Expressions','Module_Body_Anatomy','Module_Hands_Skin'}
        for ob in scene.objects:
            if ob.type=='MESH':ob.hide_render=ob.name not in keep
        scene.render.engine='BLENDER_WORKBENCH'
        scene.display.shading.light='STUDIO'
        scene.display.shading.show_cavity=True
        scene.display.shading.cavity_type='BOTH'
        scene.render.resolution_x=640;scene.render.resolution_y=640
        scene.render.resolution_percentage=100
        cam=bpy.data.objects.new('Review camera',bpy.data.cameras.new('Review camera'))
        scene.collection.objects.link(cam);scene.camera=cam;cam.data.type='ORTHO'
        cam.data.ortho_scale=.32
        target=Vector((0,-.015,1.505));cam.location=target+Vector((1,-2,.2))
        cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str((a.output/'quarter.png').resolve())
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str((a.output/'Iris-Bare-Head.blend').resolve()),compress=True)
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
