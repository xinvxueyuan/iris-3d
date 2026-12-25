"""Render orthographic body reviews with consistent lighting."""
import argparse
from pathlib import Path
import sys
import bpy
from mathutils import Vector

p=argparse.ArgumentParser()
for n in ('source','output'): p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--execute',action='store_true')
p.add_argument('--dressed',action='store_true')
p.add_argument('--head',action='store_true')
p.add_argument('--material',action='store_true')
p.add_argument('--views',nargs='+',choices=['front','quarter','side','rear'],
               default=['front','quarter','side','rear'])
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or a.output.exists(): raise SystemExit('Invalid paths')
if not a.execute: raise SystemExit('Preview only')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
visible={'Module_Body_Anatomy','Module_Body_Skin','Module_Face_Expressions','Module_Hands_Skin'}
if 'Module_Bare_Scalp' in bpy.data.objects: visible.add('Module_Bare_Scalp')
if a.dressed:
    visible.update({'Module_Hoodie_Blouse','Module_Sleeves_Sleeves','Module_Sleeves_Sleeves.001',
        'Module_Tights_Tights','Module_Shoes_Shoes','Module_Skirt_Skirt','Module_Lining_Lining',
        'Module_Ruffle_Skirt','Module_Belt_Belt'})
for c in bpy.data.collections:
    if c.name.startswith('Module_'): c.hide_render=False
for o in bpy.context.scene.objects:
    if o.type=='MESH':
        o.hide_render=o.name not in visible or o.name=='Module_Body_Skin' and o.hide_viewport
skin=bpy.data.materials['Iris_Body_Skin'].diffuse_color[:]
for name in visible:
    for slot in bpy.data.objects[name].material_slots:
        if slot.material and slot.material.name in {'Skin_3','Skin_8','Complexion_0','Iris_Body_Skin'}:
            slot.material.diffuse_color=skin
s=bpy.context.scene
s.render.engine='BLENDER_WORKBENCH'
s.display.shading.light='STUDIO'; s.display.shading.color_type='MATERIAL'
s.display.shading.show_shadows=True; s.display.shading.show_cavity=True
s.display.shading.cavity_type='BOTH'
if a.material:
    s.render.engine='CYCLES';s.cycles.samples=16;s.cycles.use_denoising=True
    s.view_settings.view_transform='AgX';s.view_settings.exposure=-1.8
    for ob in s.objects:
        if ob.type=='LIGHT':ob.hide_render=True
    s.world=bpy.data.worlds.new('Review world');s.world.use_nodes=True
    s.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.35,.35,.35,1)
    s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.5
    for loc,power,size in [((-.8,-1.5,2.4),55,1.0),((.8,-.8,1.8),25,.8),((0,.8,2.1),35,.7)]:
        light=bpy.data.lights.new('Review light','AREA');light.energy=power;light.size=size
        ob=bpy.data.objects.new('Review light',light);s.collection.objects.link(ob);ob.location=loc
        ob.rotation_euler=(Vector((0,0,1.45))-ob.location).to_track_quat('-Z','Y').to_euler()
s.render.resolution_x=840; s.render.resolution_y=1120; s.render.resolution_percentage=100
c=bpy.data.cameras.new('Review'); o=bpy.data.objects.new('Review',c)
s.collection.objects.link(o); s.camera=o; c.type='ORTHO'; c.ortho_scale=1.85
a.output.mkdir(parents=True)
for name,d in [('front',(0,-3,.03)),('quarter',(1.5,-3,.12)),('side',(3,0,.03)),('rear',(0,3,.03))]:
    if name not in a.views: continue
    target=Vector((0,-.015,1.505) if a.head else (0,0,.83)); o.location=target+Vector(d)
    if a.head: c.ortho_scale=.34
    o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()
    s.render.filepath=str((a.output/(name+'.png')).resolve())
    bpy.ops.render.render(write_still=True)
