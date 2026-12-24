"""Build the optional Cycles illustration scene from the portable PBR project."""
from pathlib import Path
import bpy
from mathutils import Vector

root = Path("outputs/Iris-V11").resolve()
bpy.ops.wm.open_mainfile(filepath=str(root/"Universal/Iris.blend"))
scene=bpy.context.scene
camera=scene.camera
scene.render.use_persistent_data=True
scene.cycles.samples=6
scene.cycles.max_bounces=3
scene.cycles.transparent_max_bounces=12
scene.render.filepath="//Iris-Toon.png"
scene.view_settings.view_transform='Standard'
scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.54,.62,.82,1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value=.8
bpy.context.preferences.filepaths.save_version=0

def node(tree, kind, x, y, name):
    item=tree.nodes.new('ShaderNode'+kind)
    item.location=(x,y)
    item.name=item.label=name
    return item

def gradient(tree, source, x, y, name, entries):
    ramp=node(tree,'ValToRGB',x,y,name)
    ramp.color_ramp.interpolation='LINEAR'
    colors=ramp.color_ramp.elements
    colors.remove(colors[1])
    for i,(at,color) in enumerate(entries):
        e=colors.new(at) if i else colors[0]
        e.position=at
        e.color=(*color,1)
    tree.links.new(source,ramp.inputs[0])
    return ramp.outputs[0]

def multiply(tree, a, b, x, y, name, weight=1):
    mix=node(tree,'MixRGB',x,y,name)
    mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=weight
    tree.links.new(a,mix.inputs[1])
    tree.links.new(b,mix.inputs[2])
    return mix.outputs[0]

def light_group(name, shade, edge, ao_strength):
    group=bpy.data.node_groups.new('Iris • '+name,'ShaderNodeTree')
    group.interface.new_socket(name='Light',in_out='OUTPUT',socket_type='NodeSocketColor')
    n=node(group,'NewGeometry',-980,160,'Surface')
    dot=node(group,'VectorMath',-745,300,'Key direction')
    dot.operation='DOT_PRODUCT'
    dot.inputs[1].default_value=Vector((-.45,-.58,.68)).normalized()
    group.links.new(n.outputs['Normal'],dot.inputs[0])
    val=node(group,'Math',-540,300,'Half Lambert')
    val.operation='MULTIPLY_ADD'
    val.inputs[1].default_value=.5
    val.inputs[2].default_value=.5
    group.links.new(dot.outputs['Value'],val.inputs[0])
    mid=tuple(c*.49+.49 for c in shade)
    toon=gradient(group,val.outputs[0],-300,360,'Three tone',[
        (.1,shade),(.438,shade),(.509,mid),(.59,mid),(.688,(1,.99,.99)),(.96,(1.04,1.02,1.01))])
    view=node(group,'VectorMath',-740,-60,'View facing')
    view.operation='DOT_PRODUCT'
    group.links.new(n.outputs['Normal'],view.inputs[0])
    group.links.new(n.outputs['Incoming'],view.inputs[1])
    ink=gradient(group,view.outputs['Value'],-300,-20,'Violet contour',[
        (.0,(.23,.18,.32)),(edge,(.42,.34,.51)),(edge+.05,(.94,.9,1)),(.38,(1,1,1))])
    shaded=multiply(group,toon,ink,80,240,'Outline',.52 if name=='Porcelain' else .86)
    ao=node(group,'AmbientOcclusion',-260,-370,'Local contact')
    ao.inputs['Distance'].default_value=.038
    ao.samples=4
    result=multiply(group,shaded,ao.outputs['Color'],335,220,'Contact',ao_strength)
    out=group.nodes.new('NodeGroupOutput')
    out.location=(590,220)
    group.links.new(result,out.inputs[0])
    return group

profiles={
    'Face':light_group('Porcelain',(.976,.89,.876),.045,.09),
    'Fabric':light_group('Fabric',(.53,.541,.774),.085,.37),
    'Hair':light_group('Pearl',(.61,.578,.787),.071,.29),
    'Detail':light_group('Iris',(.92,.905,.97),.01,.06)
}
for m in bpy.data.materials:
    if not m.use_nodes or not m.users:continue
    tree=m.node_tree
    image=next((n for n in tree.nodes if n.type=='TEX_IMAGE'),None)
    if not image:continue
    tag=m.name.split('_')[0]
    profile='Face' if tag in ('Complexion','Skin') else ('Hair' if tag=='Hair' else ('Detail' if tag in ('Eyes','Face','Iris','Mouth') else 'Fabric'))
    for n in list(tree.nodes):
        if n!=image:tree.nodes.remove(n)
    image.location=(-630,120)
    group=tree.nodes.new('ShaderNodeGroup')
    group.node_tree=profiles[profile];group.location=(-565,-220)
    surface=multiply(tree,image.outputs['Color'],group.outputs[0],-230,60,'Pigment')
    ink=node(tree,'Emission',25,60,'Paint')
    tree.links.new(surface,ink.inputs[0])
    ink.inputs[1].default_value=1.12 if tag=='Iris' else 1
    result=ink.outputs[0]
    if image.image.name.startswith('wisps'):
        fade=node(tree,'MixShader',330,160,'Feather')
        air=node(tree,'BsdfTransparent',40,290,'Air')
        tree.links.new(image.outputs['Alpha'],fade.inputs[0])
        tree.links.new(air.outputs[0],fade.inputs[1])
        tree.links.new(result,fade.inputs[2])
        result=fade.outputs[0]
    out=node(tree,'OutputMaterial',630,120,'Output')
    tree.links.new(result,out.inputs['Surface'])

bpy.ops.wm.save_as_mainfile(filepath=str(root/'Universal/Iris-Toon.blend'),compress=True)
def render(label,w,h):
    scene.render.resolution_x=w;scene.render.resolution_y=h
    scene.render.filepath=str(root/(label+'.png'))
    bpy.ops.render.render(write_still=True)

render("Toon-A",880,1100)
camera.location=(0,-4,1.432)
camera.data.ortho_scale=.506
render("Toon-Face",820,820)
camera.location=(1.57,-3.68,1.13)
camera.rotation_euler=(Vector((0,0,1.13))-camera.location).to_track_quat('-Z','Y').to_euler()
camera.data.ortho_scale=1.02
render("Toon-Detail",880,880)
