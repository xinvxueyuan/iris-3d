"""Prepare a separate neutral VRM T-pose without altering the A-pose masters."""
from pathlib import Path
import bpy, bmesh, math, sys
from mathutils import Vector

base=Path('outputs/Iris-V12/VRM').resolve()
base.mkdir(exist_ok=True,parents=True)
source=Path('outputs/Iris-V12/Universal').resolve()
if not source.exists():
    source=Path(__file__).resolve().parents[1]/'assets/V12/Universal'
bpy.ops.wm.open_mainfile(filepath=str(source/'Iris.blend'))
scene=bpy.context.scene
rig=bpy.data.objects['Iris']
bpy.context.preferences.filepaths.save_version=0
bpy.ops.object.select_all(action='DESELECT')
# A separate head-accessory mesh allows first-person cameras to hide hair clips.
costume=bpy.data.objects['Costume']
group=costume.vertex_groups['Head'].index
head_ids={v.index for v in costume.data.vertices if any(g.group==group and g.weight>.99 for g in v.groups)}
accessory=costume.copy();accessory.data=costume.data.copy()
scene.collection.objects.link(accessory);accessory.name='Ornaments'
for obj,keep in [(costume,False),(accessory,True)]:
    bm=bmesh.new();bm.from_mesh(obj.data)
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if (v.index in head_ids)!=keep],context='VERTS')
    bm.to_mesh(obj.data);bm.free();obj.data.update()
    assert obj.data.polygons
    obj.select_set(True);bpy.context.view_layer.objects.active=obj
    bpy.ops.object.material_slot_remove_unused()
    obj.select_set(False)
def arm(v,name):
    x,y,z=v
    s=1 if x>0 else -1
    t=(abs(x)-.1125)*.8+(1.3077-z)*.6
    k=-(abs(x)-.1125)*.6+(1.3077-z)*.8
    h=-y-.0054
    for i,digit in enumerate(('Index','Middle','Ring','Little')):
        if name.startswith(digit):
            u=max(0,min(1,(t/.0009-(585+[0,1,0,-1][i]))/[58,64,60,47][i]))
            k-=.0009*[58,64,60,47][i]*u*[-.145,-.035,.07,.175][i]
            h-=.0009*(5*u*u-1.7*math.sin(math.pi*u)-1+i*.35)
    if name.startswith('Thumb'):
        u=max(0,min(1,(t/.0009-550)/37.05))
        h-=.0009*(3+7*u)
        k-=.0009*3.45*u
    if name.startswith(('Hand','Thumb','Index','Middle','Ring','Little')):
        return Vector((s*(.1125+t),k-.0054,1.3077-h))
    return Vector((s*(.1125+t),y,1.3077-k))
arm_names=('Shoulder','UpperArm','LowerArm','Hand','Thumb','Index','Middle','Ring','Little')
for obj in (costume,bpy.data.objects['Body']):
    for vert in obj.data.vertices:
        n=obj.vertex_groups[max(vert.groups,key=lambda w:w.weight).group].name
        if n.startswith(arm_names):
            # Hands turn at the concealed cuff. Keep the embroidered sleeve facing forward.
            if obj.name=='Body' and n.startswith('LowerArm'):n='Hand'
            vert.co=arm(vert.co,n)
        if n.startswith('Foot') and obj==costume:
            x,y,z=vert.co
            vert.co.x=x+(1 if x>0 else -1)*(-y-.0477)*.12
        if vert.co.z<0:vert.co.z=0
    obj.data.update()
rig.select_set(True);bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode='EDIT')
E=rig.data.edit_bones
old={b.name:(b.head.copy(),b.tail.copy(),b.use_connect) for b in E}
for b in E:b.use_connect=False
for side,s in [('.L',1),('.R',-1)]:
    for name in ('UpperArm','UpperArmTwist','LowerArm','LowerArmTwist','Hand'):
        b=E[name+side]
        b.head=arm(old[b.name][0],name)
        b.tail=arm(old[b.name][1],name)
        b.head.z=b.tail.z=1.3077
        b.head.y=b.tail.y=-.0054
    for digit in ('Index','Middle','Ring','Little','Thumb'):
        start=arm(old[digit+'1'+side][0],digit)
        start.z=1.3077
        for i in range(1,4):
            b=E[digit+str(i)+side]
            length=(old[b.name][1]-old[b.name][0]).length
            b.head=start
            b.tail=start+Vector((s,-1 if digit=='Thumb' else 0,0)).normalized()*length
            start=b.tail.copy()
    E['Hand'+side].tail=E['Middle1'+side].head.copy()
for b in E:
    if b.parent and old[b.name][2] and (b.head-b.parent.tail).length<1e-4:b.use_connect=True
bpy.ops.object.mode_set(mode='OBJECT')
# Explicit spring tips define directions for the last segment in VRMC_springBone.
bpy.ops.object.mode_set(mode='EDIT')
for b in list(E):
    if b.name.startswith(('Pleat','Locks3')):
        t=E.new(b.name+'_tip');t.head=b.tail;t.tail=t.head+Vector((0,0,-.025));t.parent=b;t.use_connect=True
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
for side in ['.L','.R']:
    assert abs(rig.data.bones['Hand'+side].head_local.z-1.3077)<1e-5
scene.camera.data.ortho_scale=1.86
scene.render.resolution_x=scene.render.resolution_y=1024
scene.render.filepath='//Iris-T.png'
scene.render.resolution_percentage=100
bpy.ops.wm.save_as_mainfile(filepath=str(base/'Iris-T.blend'),compress=True)
bpy.ops.export_scene.gltf(filepath=str(base/'Iris-T.glb'),export_format='GLB',export_skins=True,export_animations=False,export_morph=True,export_yup=True,export_cameras=False,export_lights=False)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from glb_io import promote_skinned_meshes
promote_skinned_meshes(base/'Iris-T.glb')
