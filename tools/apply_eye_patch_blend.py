"""Apply the experimental eye patch to a new Blender project."""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eye_patch_common import FaceCuts, SourceLookup, load_patch
from iris_texture import iris_uv, png_bytes
from face_texture import apply_blender_face
from wrist_patch_common import apply_blender_wrist

p = argparse.ArgumentParser()
for name in ('source', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--verify', action='store_true')
p.add_argument('--review', action='store_true', help='Render small review images to the output directory')
p.add_argument('--review-skin-only', action='store_true', help='Hide the source face during diagnostic review')
p.add_argument('--review-no-legacy-neck', action='store_true', help='Review the Core body without the legacy neck')
p.add_argument('--review-labels', nargs='+')
p.add_argument('--samples', type=int, default=16)
p.add_argument('--wrist-patch', type=Path, help='Apply a compatible wrist interface patch')
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
patch = load_patch(a.patch)
if a.wrist_patch:
    print('WRIST_BLEND_MATCHED', apply_blender_wrist(a.wrist_patch), flush=True)
if 'neck_interface_version' in patch:
    if int(patch['neck_interface_version']) not in (1, 2):
        raise ValueError('Unsupported neck interface')
    legacy_neck = bpy.data.objects['Module_Body_Skin']
    legacy_neck.hide_render = True
    legacy_neck.hide_viewport = True
lookup = SourceLookup(patch)
obj = bpy.data.objects['Module_Face_Expressions']
mesh = obj.data
keys = mesh.shape_keys.key_blocks
if [k.name for k in list(keys)[1:]] != list(patch['key_names']):
    raise RuntimeError('Unexpected expression order')
co = np.array([v.co[:] for v in keys[0].data])
mesh.calc_loop_triangles()
by_vertex, matched = {}, set()
for tri in mesh.loop_triangles:
    name = mesh.materials[tri.material_index].name
    if name not in set(patch['source_materials']):
        continue
    for i in tri.vertices:
        j = lookup.match(name, co[i])
        if j is not None:
            if i in by_vertex and np.max(abs(patch['corrections'][:,by_vertex[i]]-
                                               patch['corrections'][:,j]))>2e-6:
                raise RuntimeError('Conflicting material corrections')
            by_vertex[i] = j
            matched.add(j)
lookup.verify(matched)
corners = np.empty(len(mesh.loops)*3, np.float32)
mesh.corner_normals.foreach_get('vector', corners)
corners = corners.reshape(-1,3)
for loop in mesh.loops:
    j = by_vertex.get(loop.vertex_index)
    if j is not None:
        corners[loop.index] += patch['normal_delta'][j]
corners /= np.maximum(np.linalg.norm(corners,axis=1)[:,None],1e-12)
for k, key in enumerate(keys):
    xyz = np.array([v.co[:] for v in key.data], np.float32)
    for i, j in by_vertex.items():
        xyz[i] += patch['corrections'][k,j]
    key.data.foreach_set('co', xyz.ravel())
mesh.normals_split_custom_set(corners.tolist())
if 'cut_faces' in patch:
    import bmesh
    cuts = FaceCuts(patch['cut_faces'])
    by_polygon = {}
    for tri in mesh.loop_triangles:
        if mesh.materials[tri.material_index].name == 'Complexion_0':
            by_polygon.setdefault(tri.polygon_index,[]).append(cuts.match(co[list(tri.vertices)]))
    remove = []
    for pi, flags in by_polygon.items():
        if any(flags) and not all(flags):
            raise RuntimeError('Partial polygon cut')
        if all(flags):
            remove.append(pi)
    cuts.verify()
    corner_data = {}
    for poly in mesh.polygons:
        signature = tuple(sorted(poly.vertices))
        for loop in poly.loop_indices:
            corner_data[(signature,mesh.loops[loop].vertex_index)] = mesh.corner_normals[loop].vector[:]
    key_coords = [np.array([v.co[:] for v in k.data],np.float32) for k in keys]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    for f in [bm.faces[i] for i in remove]:
        bm.faces.remove(f)
    for edge in list(bm.edges):
        if not edge.link_faces:
            bm.edges.remove(edge)
    bm.to_mesh(mesh)
    bm.free()
    keys = mesh.shape_keys.key_blocks
    for key,coords in zip(keys,key_coords):
        key.data.foreach_set('co',coords.ravel())
    corners = np.empty((len(mesh.loops),3),np.float32)
    for poly in mesh.polygons:
        signature = tuple(sorted(poly.vertices))
        for loop in poly.loop_indices:
            corners[loop] = corner_data[(signature,mesh.loops[loop].vertex_index)]
    mesh.normals_split_custom_set(corners.tolist())
    mesh.calc_loop_triangles()
skin_slot = next(i for i,m in enumerate(mesh.materials) if m.name=='Complexion_0')
apply_blender_face(bpy, mesh, co, skin_slot, patch['skin_rgb'])
brow = bpy.data.materials.new('Iris_Brow')
brow.use_nodes = True
brow.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.075,.033,.022,1)
brow.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .75
brow_slot = len(mesh.materials)
mesh.materials.append(brow)
face_slot = next(i for i,m in enumerate(mesh.materials) if m.name=='Face_3')
for poly in mesh.polygons:
    if poly.material_index == face_slot and co[list(poly.vertices),2].mean()>1.49:
        poly.material_index = brow_slot
iris_slot = next(i for i,m in enumerate(mesh.materials) if m.name=='Iris_1')
uv = mesh.uv_layers['UVMap'].data
for tri in mesh.loop_triangles:
    if tri.material_index == iris_slot:
        for loop in tri.loops:
            uv[loop].uv = iris_uv(co[mesh.loops[loop].vertex_index])
rgb = patch['iris_rgb'][::-1].astype(np.float32)/255
rgba = np.ones((*rgb.shape[:2],4), np.float32)
rgba[:,:,:3] = rgb
image = bpy.data.images.new('Original radial iris', width=rgb.shape[1], height=rgb.shape[0])
image.pixels.foreach_set(rgba.ravel())
packed = png_bytes(patch['iris_rgb'])
image.pack(data=packed, data_len=len(packed))
if not image.packed_file:
    raise RuntimeError('Iris texture was not packed')
iris_mat = mesh.materials[iris_slot]
nodes = iris_mat.node_tree.nodes
tex_node = next(n for n in nodes if n.type=='TEX_IMAGE' and n.image and n.image.name.startswith('iris.png'))
tex_node.image = image
bsdf = next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
for socket in ('Emission Color','Normal'):
    for link in list(bsdf.inputs[socket].links):
        iris_mat.node_tree.links.remove(link)
bsdf.inputs['Roughness'].default_value = .22
bsdf.inputs['Emission Strength'].default_value = 0
bsdf.inputs['Specular IOR Level'].default_value = .35
data = bpy.data.meshes.new('Iris Eye Patch')
boundary = patch.get('blender_boundary',np.zeros_like(patch['vertices']))
new_basis = patch['vertices']+boundary
data.from_pydata(new_basis.tolist(), [], patch['triangles'].tolist())
data.update()
for name, color, rough in [('EyePatch_Sclera',(.82,.78,.74,1),.28),
                           ('EyePatch_Lash',(.025,.009,.012,1),.6)]:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = rough
    data.materials.append(mat)
data.materials.append(mesh.materials[skin_slot])
for poly, slot in zip(data.polygons, patch['slots']):
    poly.material_index = int(slot)
    poly.use_smooth = True
for name, scale in [('UVMap',1.),('UV_Face_Cyl',1.),('UV_Skin_Micro',16.)]:
    layer = data.uv_layers.new(name=name)
    for loop in data.loops:
        layer.data[loop.index].uv = patch['uv'][loop.vertex_index]*scale
data.uv_layers.active_index = 0
data.normals_split_custom_set_from_vertices(patch['normals'].tolist())
new = bpy.data.objects.new('Module_Eye_Patch', data)
bpy.context.scene.collection.objects.link(new)
rig = bpy.data.objects['Iris']
if 'skin_joint_weights' in patch:
    names = list(map(str, patch['skin_joint_names']))
    if any(name not in rig.data.bones for name in names):
        raise ValueError('Missing skin joint')
    groups = [new.vertex_groups.new(name=name) for name in names]
    for i, (ids, weights) in enumerate(zip(patch['skin_joint_ids'], patch['skin_joint_weights'])):
        for j, w in zip(ids, weights):
            if w > 1e-7:
                groups[j].add([i], float(w), 'REPLACE')
else:
    group = new.vertex_groups.new(name='Head')
if 'skin_joint_weights' not in patch and 'head_weights' in patch:
    neck_group = new.vertex_groups.new(name='Neck')
    for i,w in enumerate(patch['head_weights']):
        if w>1e-6:
            group.add([i],float(w),'REPLACE')
        if w<1-1e-6:
            neck_group.add([i],float(1-w),'REPLACE')
elif 'skin_joint_weights' not in patch:
    group.add(list(range(len(data.vertices))), 1., 'REPLACE')
mod = new.modifiers.new('Skin', 'ARMATURE')
mod.object = rig
new.shape_key_add(name='Basis')
for name, delta in zip(patch['key_names'], patch['morphs']):
    key = new.shape_key_add(name=str(name))
    coords = new_basis+delta
    key.data.foreach_set('co', coords.astype(np.float32).ravel())
    driver = key.driver_add('value').driver
    driver.type = 'AVERAGE'
    variable = driver.variables.new()
    variable.name = 'source'
    variable.type = 'SINGLE_PROP'
    variable.targets[0].id_type = 'KEY'
    variable.targets[0].id = mesh.shape_keys
    variable.targets[0].data_path = f'key_blocks["{name}"].value'
bpy.context.view_layer.update()
print('EYE_BLEND_PLAN', len(by_vertex), 'source vertices,', len(data.vertices),
      'new vertices,', len(new.data.shape_keys.key_blocks)-1, 'linked expressions')
if a.verify:
    values = [k.value for k in keys]
    for k in list(keys)[1:]:
        k.value = 0
    for name in ('Blink','Wink_L','Wink_R','Half_lids'):
        keys[name].value = .5
        bpy.context.view_layer.update()
        actual = new.data.shape_keys.key_blocks[name].value
        if abs(actual-.5)>1e-5:
            raise RuntimeError(f'Expression driver failed: {name} {actual}')
        keys[name].value = 0
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    def evaluated_points():
        ev = new.evaluated_get(dg)
        return np.array([v.co[:] for v in ev.data.vertices])
    before = evaluated_points()
    bone = rig.pose.bones['Head']
    original = bone.matrix_basis.copy()
    from mathutils import Matrix
    bone.matrix_basis = original @ Matrix.Rotation(.15, 4, 'Z')
    bpy.context.view_layer.update()
    moved = float(np.linalg.norm(evaluated_points()-before,axis=1).max())
    bone.matrix_basis = original
    for key, value in zip(keys, values):
        key.value = value
    bpy.context.view_layer.update()
    if moved < .001:
        raise RuntimeError('Head binding did not move the patch')
    print('EYE_BLEND_VERIFY', '4 expression drivers, head displacement', moved)
if a.execute and a.review:
    from mathutils import Vector
    scene = bpy.context.scene
    for ob in scene.objects:
        if ob.type == 'MESH':
            ob.hide_render = ob not in (obj,new,bpy.data.objects['Module_Body_Skin'],
                                        bpy.data.objects['Module_Body_Anatomy'])
        elif ob.type == 'LIGHT':
            ob.hide_render = True
    if a.review_skin_only:
        obj.hide_render = True
    if 'neck_interface_version' in patch or a.review_no_legacy_neck:
        bpy.data.objects['Module_Body_Skin'].hide_render = True
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = max(1,min(64,a.samples))
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = -1.8
    scene.world = bpy.data.worlds.new('Eye patch review')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.35,.35,.35,1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .5
    review_lights = []
    for loc, power, size in [((-.8,-1.5,2.4),65,1.),((.8,-.8,1.8),30,.8)]:
        light = bpy.data.lights.new('Review light','AREA')
        light.energy, light.size = power, size
        ob = bpy.data.objects.new('Review light',light)
        scene.collection.objects.link(ob)
        ob.location = loc
        review_lights.append((ob, ob.location.copy()))
        ob.rotation_euler = (Vector((0,0,1.45))-ob.location).to_track_quat('-Z','Y').to_euler()
    cam = bpy.data.objects.new('Review camera',bpy.data.cameras.new('Review camera'))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = .36
    scene.render.resolution_x, scene.render.resolution_y = 640, 560
    scene.render.resolution_percentage = 100
    a.output.mkdir(parents=True)
    for label, direction, pose, gaze in [
            ('body-quarter',(.8,-2,.12),None,None),
            ('wrist-front',(.6,-2,.3),None,None), ('wrist-side',(2,0,.2),None,None),
            ('wrist-quarter',(.8,-2,.6),None,None), ('wrist-flex',(.8,-2,.6),None,None),
            ('wrist-twist',(.8,-2,.6),None,None),
            ('neck-front',(0,-2,.1),None,None), ('neck-side',(2,0,.1),None,None),
            ('neck-rear',(.15,2,.1),None,None), ('neck-quarter',(.8,-2,.2),None,None),
            ('front-open',(0,-2,0),None,None), ('quarter-open',(.8,-2,.12),None,None),
            ('side-open',(2,-.12,.08),None,None),
            ('front-half',(0,-2,0),'Blink',None), ('quarter-closed',(.8,-2,.12),'Blink',None),
            ('quarter-wink-gaze',(.8,-2,.12),'Wink_L','Look_right')]:
        if a.review_labels and label not in a.review_labels:
            continue
        for key in list(keys)[1:]:
            key.value = 0
        if pose:
            keys[pose].value = .5 if label=='front-half' else 1
        if gaze:
            keys[gaze].value = .75
        rig = bpy.data.objects['Iris']
        for bone in ('Hand.L', 'LowerArmTwist.L'):
            rig.pose.bones[bone].matrix_basis.identity()
        if label.startswith('wrist-'):
            bpy.data.objects['Module_Hands_Skin'].hide_render = False
            target = Vector((.49122,-.0054,1.02366))
            cam.data.ortho_scale = .16
            scene.render.resolution_x, scene.render.resolution_y = 640, 560
            if label in ('wrist-flex', 'wrist-twist'):
                from mathutils import Quaternion
                name = 'Hand.L' if label == 'wrist-flex' else 'LowerArmTwist.L'
                axis = Vector((0,1,0)) if label == 'wrist-flex' else (
                    rig.data.bones['Hand.L'].head_local-rig.data.bones['LowerArm.L'].head_local).normalized()
                local = rig.data.bones[name].matrix_local.to_3x3().inverted() @ axis
                rig.pose.bones[name].rotation_mode = 'QUATERNION'
                rig.pose.bones[name].rotation_quaternion = Quaternion(local.normalized(), np.deg2rad(35 if label=='wrist-flex' else 60))
        elif label=='body-quarter':
            bpy.data.objects['Module_Hands_Skin'].hide_render = False
            target = Vector((0,0,.80))
            cam.data.ortho_scale = 1.85
            scene.render.resolution_x, scene.render.resolution_y = 720, 900
        elif label.startswith('neck-'):
            target = Vector((0,-.015,1.375))
            cam.data.ortho_scale = .24
            scene.render.resolution_x, scene.render.resolution_y = 640, 560
        else:
            target = Vector((0,-.06,1.485))
            cam.data.ortho_scale = .36
            scene.render.resolution_x, scene.render.resolution_y = 640, 560
        for light, original in review_lights:
            light.location = original + (target-Vector((0,-.06,1.485)) if label.startswith('wrist-') else Vector((0,0,0)))
            light.rotation_euler = (target-light.location).to_track_quat('-Z','Y').to_euler()
        cam.location = target+Vector(direction)
        cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
        bpy.context.view_layer.update()
        scene.render.filepath = str((a.output/(label+'.png')).resolve())
        bpy.ops.render.render(write_still=True)
elif a.execute:
    a.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(a.output.resolve()), compress=True)
