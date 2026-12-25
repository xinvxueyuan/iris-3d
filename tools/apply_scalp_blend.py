"""Apply the same compact patch to a new Blender project."""
import argparse
from pathlib import Path
import sys
import bpy
import numpy as np

p=argparse.ArgumentParser()
for n in ('source','patch','output'):p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
p.add_argument('--preview',action='store_true',help='Render a small PNG instead of saving a project')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj=bpy.data.objects['Module_Face_Expressions'];mesh=obj.data
with np.load(a.patch,allow_pickle=False) as d:
    points=d['positions'];delta=d['delta'];nd=d['normal_delta']
lookup={tuple(v.round(6)):i for i,v in enumerate(points)}
keys=mesh.shape_keys.key_blocks if mesh.shape_keys else []
basis=np.array([v.co[:] for v in keys[0].data] if keys else [v.co[:] for v in mesh.vertices],np.float32)
mesh.calc_loop_triangles()
skin={i for t in mesh.loop_triangles if mesh.materials[t.material_index].name=='Complexion_0'
      for i in t.vertices}
changes={}
for i in skin:
    j=lookup.get(tuple(basis[i].round(6)))
    if j is not None:
        if np.linalg.norm(basis[i]-points[j])>2e-6:raise ValueError('Position mismatch')
        changes[i]=j
if len(set(changes.values()))!=len(set(lookup.values())):
    raise SystemExit('Incomplete patch coverage; expected the matching V68 source')
print('SCALP_BLEND_PATCH',len(changes),flush=True)
if a.execute:
    corner=np.empty(len(mesh.loops)*3,np.float32)
    mesh.corner_normals.foreach_get('vector',corner)
    corner=corner.reshape(-1,3)
    for poly in mesh.polygons:
        if mesh.materials[poly.material_index].name!='Complexion_0':continue
        for loop in poly.loop_indices:
            j=changes.get(mesh.loops[loop].vertex_index)
            if j is not None:
                n=corner[loop]+nd[j]
                corner[loop]=n/max(float(np.linalg.norm(n)),1e-15)
    for key in keys or [mesh]:
        collection=key.data if keys else mesh.vertices
        co=np.empty(len(collection)*3,np.float32);collection.foreach_get('co',co)
        co=co.reshape(-1,3)
        for i,j in changes.items():co[i]+=delta[j]
        collection.foreach_set('co',co.ravel())
    mesh.update()
    mesh.normals_split_custom_set(corner.tolist())
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.preview:
        from mathutils import Vector
        scene=bpy.context.scene
        for ob in scene.objects:
            if ob.type=='MESH':ob.hide_render=ob.name not in {
                'Module_Face_Expressions','Module_Body_Anatomy','Module_Body_Skin'}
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
        scene.render.filepath=str(a.output.resolve())
        bpy.ops.render.render(write_still=True)
    else:
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(a.output.resolve()),compress=True)
