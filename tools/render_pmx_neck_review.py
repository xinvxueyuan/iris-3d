"""Review the actual generated PMX neck geometry in Blender without writing a PMX."""
import argparse
from pathlib import Path
import runpy
import sys

import bpy
import numpy as np
from mathutils import Vector

p = argparse.ArgumentParser()
for name in ('source', 'parser', 'patch', 'expressions', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--views', nargs='+')
p.add_argument('--region', choices=('neck', 'wrist'), default='neck')
p.add_argument('--wrist-patch', type=Path)
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not all(x.is_file() for x in (a.source, a.parser, a.patch, a.expressions)) or a.output.exists():
    raise SystemExit('Invalid paths')
if a.wrist_patch and not a.wrist_patch.is_file():
    raise SystemExit('Missing wrist patch')
if not a.execute:
    print('PMX_NECK_REVIEW_PLAN', a.output)
    raise SystemExit(0)

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
from face_texture import packed_image

# Reuse the production conversion, including material partitions and cuts.
argv = sys.argv
try:
    sys.argv = [str(tools/'apply_eye_patch_pmx.py'), '--source', str(a.source.resolve()),
                '--parser', str(a.parser.resolve()), '--patch', str(a.patch.resolve()),
                '--expressions', str(a.expressions.resolve()),
                '--output', str((a.output/'not-written.pmx').resolve())]
    if a.wrist_patch:
        sys.argv.extend(('--wrist-patch', str(a.wrist_patch.resolve())))
    result = runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    sys.argv = argv
model, patch = result['model'], result['patch']
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
vertices = np.array([v.co for v in model.vertices])[:, [0, 2, 1]]*.1
normals = np.array([v.normal for v in model.vertices])[:, [0, 2, 1]]
uv = np.array([v.uv for v in model.vertices])
uv[:, 1] = 1-uv[:, 1]
selected = {'Iris_Body_Skin', 'Iris_Ears', 'Iris_Brow', 'Iris_1',
            'EyePatch_Sclera', 'EyePatch_Lash'}
if a.region == 'wrist':
    selected = {'Iris_Body_Skin', 'Skin_8'}
faces, face_materials, materials = [], [], []
offset = 0
for mat in model.materials:
    count = mat.vertex_count//3
    part = model.faces[offset:offset+count]
    offset += count
    if mat.name_e not in selected:
        continue
    # Original PMX faces already match their transformed normals. The added
    # patch faces were reversed by the PMX writer.
    added = mat.name_e in {'Iris_Ears', 'EyePatch_Sclera', 'EyePatch_Lash'}
    def in_region(face):
        q = vertices[list(face)]
        if a.region == 'wrist':
            return np.any((q[:, 0] > .39) & (q[:, 2] > .93) & (q[:, 2] < 1.12))
        return np.max(q[:, 2]) > 1.27
    part = [tuple(reversed(f)) if added else tuple(f) for f in part if in_region(f)]
    if not part:
        continue
    face_materials.extend([len(materials)]*len(part))
    faces.extend(part)
    out = bpy.data.materials.new(mat.name_e)
    out.use_nodes = True
    tree = out.node_tree
    shader = tree.nodes.get('Principled BSDF')
    color = tuple(mat.diffuse[:3])+(1.,)
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Roughness'].default_value = .62
    image = None
    if mat.name_e == 'Iris_Ears':
        image = packed_image(bpy, 'Head albedo', patch['skin_rgb'])
    elif mat.name_e == 'Iris_1':
        image = packed_image(bpy, 'Iris albedo', patch['iris_rgb'])
    elif mat.name_e == 'Skin_8' and a.wrist_patch and result['wrist'].color is not None:
        image = packed_image(bpy, 'Wrist albedo', result['wrist'].color)
    elif mat.name_e in ('Iris_Body_Skin', 'Skin_8') and mat.texture >= 0:
        path = Path(model.textures[mat.texture].path)
        if not path.is_absolute():
            path = a.source.resolve().parent/path
        if not path.is_file():
            raise ValueError(f'Missing body texture {path.name}')
        image = bpy.data.images.load(str(path), check_existing=True)
    if image:
        tex = tree.nodes.new('ShaderNodeTexImage')
        tex.image = image
        multiply = tree.nodes.new('ShaderNodeMixRGB')
        multiply.blend_type = 'MULTIPLY'
        multiply.inputs[0].default_value = 1.
        multiply.inputs[2].default_value = color
        tree.links.new(tex.outputs['Color'], multiply.inputs[1])
        tree.links.new(multiply.outputs[0], shader.inputs['Base Color'])
    materials.append(out)
if offset != len(model.faces) or not faces:
    raise ValueError('Invalid PMX material partition')
ids, inverse = np.unique(np.array(faces), return_inverse=True)
tri = inverse.reshape(-1, 3)
mesh = bpy.data.meshes.new('PMX neck review')
mesh.from_pydata(vertices[ids].tolist(), [], tri.tolist())
mesh.update()
for mat in materials:
    mesh.materials.append(mat)
for poly, index in zip(mesh.polygons, face_materials):
    poly.material_index = index
    poly.use_smooth = True
layer = mesh.uv_layers.new(name='UVMap')
for loop in mesh.loops:
    layer.data[loop.index].uv = uv[ids[loop.vertex_index]]
mesh.normals_split_custom_set_from_vertices(normals[ids].tolist())
obj = bpy.data.objects.new('PMX neck review', mesh)
scene.collection.objects.link(obj)
scene.render.engine = 'CYCLES'
scene.cycles.samples = 8
scene.cycles.use_denoising = True
scene.render.threads_mode = 'FIXED'
scene.render.threads = 12
scene.render.resolution_x, scene.render.resolution_y = 640, 560
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'AgX'
scene.view_settings.exposure = -1.8
scene.world = bpy.data.worlds.new('Review world')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.35, .35, .35, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .5
target = Vector((.49122, -.0054, 1.02366) if a.region == 'wrist' else (0, -.015, 1.375))
for loc, power, size in [((-.8, -1.5, 2.4), 65, 1.), ((.8, -.8, 1.8), 30, .8),
                         ((.2, 1.2, 1.9), 35, .8)]:
    light = bpy.data.lights.new('Review light', 'AREA')
    light.energy, light.size = power, size
    ob = bpy.data.objects.new('Review light', light)
    scene.collection.objects.link(ob)
    ob.location = Vector(loc)+(target-Vector((0, -.015, 1.375)))
    ob.rotation_euler = (target-ob.location).to_track_quat('-Z', 'Y').to_euler()
cam = bpy.data.objects.new('Review camera', bpy.data.cameras.new('Review camera'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = 'ORTHO'
cam.data.ortho_scale = .16 if a.region == 'wrist' else .24
a.output.mkdir(parents=True, exist_ok=False)
views = ([('wrist-front', (.6, -2, .3)), ('wrist-side', (2, 0, .2)), ('wrist-quarter', (.8, -2, .6))]
         if a.region == 'wrist' else [('neck-front', (0, -2, .1)), ('neck-side', (2, 0, .1)),
                                     ('neck-rear', (.15, 2, .1)), ('neck-quarter', (.8, -2, .2))])
for label, direction in views:
    if a.views and label not in a.views:
        continue
    cam.location = target+Vector(direction)
    cam.rotation_euler = (target-cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = str((a.output/(label+'.png')).resolve())
    bpy.ops.render.render(write_still=True)
print('PMX_NECK_REVIEW', len(ids), 'vertices', len(faces), 'faces', flush=True)
