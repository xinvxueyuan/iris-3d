"""Render a fixed front and side PBR preview from the V19 standard PMX."""
import argparse,sys
from pathlib import Path
from mathutils import Vector
import bpy
parser=argparse.ArgumentParser();parser.add_argument('--mmd-tools',type=Path,required=True);parser.add_argument('--deps',type=Path,required=True);parser.add_argument('--pmx',type=Path,required=True);parser.add_argument('--out-dir',type=Path,required=True);parser.add_argument('--head-crop',action='store_true');parser.add_argument('--morph',action='append',default=[],help='Set a named PMX morph, NAME=VALUE');parser.add_argument('--list-morphs',action='store_true');args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
addon=args.mmd_tools.resolve();deps=args.deps.resolve();pmx=args.pmx.resolve();out=args.out_dir.resolve()
if out.exists():raise SystemExit(f'Refusing to overwrite preview directory: {out}')
sys.path.insert(0,str(addon.parent));sys.path.insert(0,str(deps))
bpy.ops.preferences.addon_enable(module='mmd_tools')
for obj in list(bpy.context.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
bpy.ops.mmd_tools.import_model(filepath=str(pmx),types={'MESH','ARMATURE','MORPHS'},scale=.08,clean_model=True,remove_doubles=False)
if args.list_morphs:
    for obj in bpy.context.scene.objects:
        keys=[k.name for k in obj.data.shape_keys.key_blocks] if obj.type=='MESH' and obj.data.shape_keys else []
        if keys or getattr(obj,'mmd_type','')=='MMD_ROOT':print('MMD_IMPORTED_MORPHS',obj.name,obj.type,keys,getattr(obj,'mmd_type',''))
for spec in args.morph:
    if '=' not in spec:raise SystemExit(f'Invalid --morph value: {spec}')
    name,value=spec.rsplit('=',1);value=float(value);found=0
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH' or not obj.data.shape_keys:continue
        key=obj.data.shape_keys.key_blocks.get(name)
        if key is not None:key.value=value;found+=1
    if not found:raise SystemExit(f'PMX morph was not imported into Blender: {name}')
print('MMD_MORPH_VALUES',args.morph)
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=12;scene.cycles.use_denoising=True;scene.cycles.max_bounces=3
scene.render.resolution_x=600;scene.render.resolution_y=800;scene.render.resolution_percentage=100
scene.view_settings.view_transform='Standard';scene.view_settings.exposure=-.6
scene.world=bpy.data.worlds.new('MMD V19 preview');scene.world.use_nodes=True;scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.3,.34,.45,1);scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.4
for loc,power,size,color in [((-2,-3,3),240,3,(1,.91,.84)),((2,-2,2),160,2,(.78,.86,1)),((0,2,3),260,3,(1,.88,.82))]:
    bpy.ops.object.light_add(type='AREA',location=loc);light=bpy.context.object;light.data.energy=power;light.data.shape='DISK';light.data.size=size;light.data.color=color;light.rotation_euler=(Vector((0,0,.7))-light.location).to_track_quat('-Z','Y').to_euler()
camera_data=bpy.data.cameras.new('V19 MMD Preview');cam=bpy.data.objects.new('V19 MMD Preview',camera_data);scene.collection.objects.link(cam);scene.camera=cam;camera_data.type='ORTHO';camera_data.ortho_scale=.82 if args.head_crop else 2.4
target=Vector((0,0,1.27 if args.head_crop else .66));out.mkdir(parents=True)
for label,vector in [('front',(0,-4,0)),('side',(4,0,0))]:
    cam.location=target+Vector(vector);cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();scene.render.filepath=str(out/f'{label}.png');bpy.ops.render.render(write_still=True)
print('MMD_V19_PBR_PREVIEW',out)
