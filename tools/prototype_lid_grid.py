"""Render a swept eyelid surface in memory for expression review."""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
sys.path.insert(0, str(Path(__file__).resolve().parent))
from iris_texture import iris_uv, make_iris, png_bytes
from face_texture import make_face, apply_blender_face, face_uv
from reference_face import reference_fit
from reference_ears import fit_ears
from head_proportions import compact_vault, extend_lower_face, guard_surface, shape_lips

p = argparse.ArgumentParser()
p.add_argument('--source', type=Path, required=True)
p.add_argument('--output', type=Path)
p.add_argument('--patch-output', type=Path)
p.add_argument('--execute', action='store_true')
p.add_argument('--diagnostic', action='store_true')
p.add_argument('--frames', type=float, nargs='+', default=[0., .25, .5, .75, 1.])
p.add_argument('--pose', default='Blink', choices=['Blink','Wink_L','Wink_R','Half_lids',
                                                    'Look_left','Look_right','Look_up','Look_down'])
p.add_argument('--gaze', choices=['Look_left','Look_right','Look_up','Look_down'])
p.add_argument('--front', action='store_true')
p.add_argument('--reference', type=Path)
p.add_argument('--scalp-patch', type=Path)
p.add_argument('--compact-vault', action='store_true')
p.add_argument('--lower-face', action='store_true')
p.add_argument('--lips', action='store_true')
p.add_argument('--ears', action='store_true')
a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not a.source.is_file() or not (a.output or a.patch_output):
    raise SystemExit('Invalid paths')
if any(path.exists() for path in (a.output, a.patch_output) if path):
    raise SystemExit('Output already exists')
if not a.execute:
    raise SystemExit('Preview only')
bpy.ops.wm.open_mainfile(filepath=str(a.source.resolve()))
obj = bpy.data.objects['Module_Face_Expressions']
mesh = obj.data
mesh.calc_loop_triangles()
keys = mesh.shape_keys.key_blocks
co = np.array([v.co[:] for v in keys[0].data])
original_co = co.copy()
original_keys = [np.array([v.co[:] for v in key.data]) for key in keys]
skin_slot = next(i for i, m in enumerate(mesh.materials) if m.name == 'Complexion_0')
tri = [t for t in mesh.loop_triangles if t.material_index == skin_slot]
normal_delta = np.zeros_like(co, dtype=np.float32)
if a.reference or a.scalp_patch or a.compact_vault or a.lower_face or a.lips:
    source_normals = np.array([v.normal[:] for v in mesh.vertices])
    shift = np.zeros_like(co, dtype=np.float32)
    skin_ids = {i for t in tri for i in t.vertices}
    if a.reference:
        if not a.reference.is_file():
            raise RuntimeError('Missing reference')
        attach = {i for t in mesh.loop_triangles
                  if mesh.materials[t.material_index].name in ('Complexion_0','Face_3','Mouth_3')
                  for i in t.vertices}
        shift, normal_delta = reference_fit(a.reference, co, [t.vertices[:] for t in tri],
                                            attach, source_normals)
        normal_delta[[i for i in range(len(co)) if i not in skin_ids]] = 0
    if a.scalp_patch:
        with np.load(a.scalp_patch,allow_pickle=False) as d:
            points, delta, nd = d['positions'], d['delta'], d['normal_delta']
        lookup = {tuple(v.round(6)):i for i,v in enumerate(points)}
        matched = set()
        for i in skin_ids:
            j = lookup.get(tuple(co[i].astype(np.float32).round(6)))
            if j is not None:
                shift[i] += delta[j]
                normal_delta[i] += nd[j]
                matched.add(j)
        if len(matched) != len(lookup):
            raise RuntimeError('Incomplete scalp patch match')
    if a.compact_vault:
        active = np.flatnonzero((co+shift)[:,2]>1.425)
        warp, normals = compact_vault((co+shift)[active],source_normals[active]+normal_delta[active])
        shift[active] += warp
        normal_delta[active] = normals-source_normals[active]
    if a.lips:
        active = np.flatnonzero(((co+shift)[:,2]>1.38)&((co+shift)[:,2]<1.42)&
                                ((co+shift)[:,1]<-.06))
        warp, normals = shape_lips((co+shift)[active],source_normals[active]+normal_delta[active])
        shift[active] += warp
        normal_delta[active] = normals-source_normals[active]
    if a.lower_face:
        active = np.flatnonzero(((co+shift)[:,2]>1.34)&((co+shift)[:,2]<1.44))
        warp, normals = extend_lower_face((co+shift)[active],source_normals[active]+normal_delta[active])
        shift[active] += warp
        normal_delta[active] = normals-source_normals[active]
    shift, normal_delta = guard_surface(co, [t.vertices[:] for t in tri], shift, normal_delta)
    corners = np.empty(len(mesh.loops)*3, np.float32)
    mesh.corner_normals.foreach_get('vector', corners)
    corners = corners.reshape(-1,3)
    for loop in mesh.loops:
        corners[loop.index] += normal_delta[loop.vertex_index]
    corners /= np.maximum(np.linalg.norm(corners,axis=1)[:,None],1e-12)
    for key in keys:
        xyz = np.array([v.co[:] for v in key.data], np.float32)+shift
        key.data.foreach_set('co', xyz.ravel())
    mesh.normals_split_custom_set(corners.tolist())
    co += shift
tree = BVHTree.FromPolygons(co.tolist(), [t.vertices[:] for t in tri], all_triangles=True)
uv = mesh.uv_layers['UVMap'].data
def skin_at(x, z):
    hit, _, index, _ = tree.ray_cast((x, -.4, z), (0, 1, 0), .6)
    if hit is None:
        raise RuntimeError('Missing frontal skin surface')
    t = tri[index]
    xyz = [Vector(co[i]) for i in t.vertices]
    tex = [Vector((*uv[i].uv, 0)) for i in t.loops]
    texco = barycentric_transform(hit, *xyz, *tex)
    normals = [mesh.vertices[i].normal.copy() for i in t.vertices]
    normal = barycentric_transform(hit, *xyz, *normals).normalized()
    return hit.y, (texco.x, texco.y), normal[:]

def eye_faces(names):
    return [t.vertices[:] for t in mesh.loop_triangles if mesh.materials[t.material_index].name in names]
iris_tree = BVHTree.FromPolygons(co.tolist(), eye_faces(('Iris_1',)), all_triangles=True)
def smooth(lo, hi, x):
    t = np.clip((x-lo)/(hi-lo), 0., 1.)
    return t*t*(3-2*t)

vertices, closed, faces, face_mats, texcoords, vertex_sides, normals = [], [], [], [], [], [], []
nu, nv = 49, 17
def white_y(x, z, cx):
    yskin, _, _ = skin_at(x, z)
    r2 = ((x-cx)/.0255)**2 + ((z-1.4501)/.016)**2
    return yskin - .0008 - .0012*max(0., 1-r2)
def closure_line(u):
    return 1.4501 - .0055*(1-u*u)
def retract(x, z, cx, iris=False):
    u = np.clip((x-cx)/.0265, -.995, .995)
    arc = np.sqrt(1-u*u)
    top, bottom = 1.4501+.017*arc, 1.4501-.017*arc
    line = closure_line(u)
    crossing = (top-z)/max(top-line, 1e-6) if z>=line else (z-bottom)/max(line-bottom, 1e-6)
    r2 = ((x-cx)/.0255)**2 + ((z-1.4501)/.016)**2
    depth = .0008 + .0012*max(0., 1-r2) + (.0008 if iris else 0.)
    return min(.025, (depth+.00035)/np.clip(crossing, .1, 1.))

# A clean almond-shaped sclera replaces the source's oversized eye shell.
for side, cx in ((1, .0423), (-1, -.0513)):
    offset = len(vertices)
    for i in range(nu):
        u = -.999 + 1.998*i/(nu-1)
        arc = np.sqrt(1-u*u)
        x = cx + .0255*u
        for j in range(nv):
            z = 1.4501 + (2*j/(nv-1)-1)*.016*arc
            _, tex, normal = skin_at(x, z)
            point = (x, white_y(x, z, cx), z)
            vertices.append(point)
            closed.append((x, point[1]+retract(x, z, cx), z))
            texcoords.append(tex)
            vertex_sides.append(side)
            normals.append(normal)
    for i in range(nu-1):
        for j in range(nv-1):
            q = offset+i*nv+j
            faces.append((q, q+nv, q+nv+1, q+1))
            face_mats.append(2)
# A narrow lash edge follows the moving upper lid.
for side, cx in ((1, .0423), (-1, -.0513)):
    offset = len(vertices)
    for i in range(nu):
        u = -.995 + 1.99*i/(nu-1)
        arc = np.sqrt(1-u*u)
        x = cx + .0265*u
        edge = 1.4501 + .017*arc
        line = closure_line(u)
        for j in range(3):
            t = j/2
            z0 = edge - .0013*t*arc
            yskin, uv1, normal = skin_at(x, z0)
            y0 = yskin - .0009
            z1 = line - .0013*t*arc
            yclosed, _, _ = skin_at(x, z1)
            front = yclosed - .0009
            vertices.append((x, y0, z0))
            closed.append((x, front, z1))
            texcoords.append(uv1)
            vertex_sides.append(side)
            normals.append(normal)
    for i in range(nu-1):
        for j in range(2):
            q = offset+i*3+j
            faces.append((q, q+3, q+4, q+1))
            face_mats.append(1)

if a.ears:
    if not a.reference:
        raise RuntimeError('Ears require the pinned reference')
    skin_n = source_normals+normal_delta
    skin_n /= np.maximum(np.linalg.norm(skin_n,axis=1)[:,None],1e-12)
    ear_co, ear_n, ear_faces = fit_ears(a.reference, co, [t.vertices[:] for t in tri], skin_n)
    start = len(vertices)
    for point, normal in zip(ear_co,ear_n):
        vertices.append(tuple(point))
        closed.append(tuple(point))
        texcoords.append(tuple(face_uv(point)))
        vertex_sides.append(1 if point[0]>0 else -1)
        normals.append(tuple(normal))
    for f in ear_faces:
        faces.append(tuple(start+int(i) for i in f))
        face_mats.append(0)

data = bpy.data.meshes.new('Swept lid review')
data.from_pydata(vertices, [], faces)
data.update()
data.normals_split_custom_set_from_vertices(normals)
data.materials.append(mesh.materials[skin_slot])
lash = bpy.data.materials.new('Lid edge review')
lash.diffuse_color = (.025, .009, .012, 1)
lash.use_nodes = True
lash.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (.025, .009, .012, 1)
data.materials.append(lash)
white = bpy.data.materials.new('Sclera review')
white.diffuse_color = (.82, .78, .74, 1)
white.use_nodes = True
white.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (.82, .78, .74, 1)
white.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value = .28
data.materials.append(white)
for poly, slot in zip(data.polygons, face_mats):
    poly.material_index = slot
    poly.use_smooth = True
layer = data.uv_layers.new(name='UVMap')
for poly in data.polygons:
    for loop in poly.loop_indices:
        layer.data[loop].uv = texcoords[data.loops[loop].vertex_index]
for name, scale in [('UV_Face_Cyl',1.),('UV_Skin_Micro',16.)]:
    layer = data.uv_layers.new(name=name)
    for loop in data.loops:
        layer.data[loop.index].uv = np.array(texcoords[loop.vertex_index])*scale
data.uv_layers.active_index = 0
patch = bpy.data.objects.new('Swept lid review', data)
bpy.context.scene.collection.objects.link(patch)
patch.shape_key_add(name='Basis')
for name, strength, side in [('Blink', 1., 0), ('Wink_L', 1., 1), ('Wink_R', 1., -1), ('Half_lids', .5, 0)]:
    key = patch.shape_key_add(name=name)
    coords = np.array(vertices)
    target = np.array(closed)
    mask = np.ones(len(coords), bool) if side == 0 else np.array(vertex_sides) == side
    coords[mask] += strength*(target[mask]-coords[mask])
    key.data.foreach_set('co', coords.astype(np.float32).ravel())

if mesh.shape_keys.animation_data:
    mesh.shape_keys.animation_data_clear()
# Retire the source eye shell and makeup pieces. Keep the iris texture and
# reproject its surface onto the replacement sclera.
eye_ids = np.unique(eye_faces(('Eyes_3',)))
parent = {}
def root(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x
for f in eye_faces(('Eyes_3',)):
    q = [tuple(co[i].round(6)) for i in f]
    parent[root(q[0])] = root(q[1])
    parent[root(q[0])] = root(q[2])
parts = {}
for i in eye_ids:
    parts.setdefault(root(tuple(co[i].round(6))), []).append(i)
shell = np.unique([i for ids in parts.values()
                   if len(ids)>700 and np.ptp(co[ids, 1])>.045 for i in ids])
if len(shell) != 1548:
    raise RuntimeError('Unexpected eyeball topology')
makeup = np.unique(eye_faces(('Face_3',)))
makeup = makeup[(co[makeup, 1]<-.07) & (co[makeup, 2]>1.415) & (co[makeup, 2]<1.480)]
retired = np.unique(np.concatenate((eye_ids, makeup)))
iris_all = np.unique(eye_faces(('Iris_1',)))
iris_depth = np.zeros(len(co))
for i in iris_all:
    x, y, z = co[i]
    cx = .0423 if x > 0 else -.0513
    hit, _, _, _ = iris_tree.ray_cast((x, -.4, z), (0, 1, 0), .6)
    if hit:
        iris_depth[i] = y-hit.y
def iris_surface_y(x, z, cx):
    r = np.sqrt(((x-cx)/.0255)**2 + ((z-1.4501)/.016)**2)
    yskin, _, _ = skin_at(x, z)
    return white_y(x,z,cx)-.0008 + .0045*smooth(.92, 1.07, r)
for key in keys:
    coords = np.array([v.co[:] for v in key.data])
    coords[retired, 1] += .12
    active = np.array([], dtype=int)
    if key.name in ('Blink', 'Wink_L', 'Wink_R', 'Half_lids'):
        active = iris_all
        if key.name in ('Wink_L', 'Wink_R'):
            active = active[co[active, 0]*(1 if key.name == 'Wink_L' else -1)>0]
        coords[active] = co[active]
    for i in iris_all:
        x, _, z = coords[i]
        cx = .0423 if co[i,0]>0 else -.0513
        coords[i,1] = iris_surface_y(x,z,cx)+iris_depth[i]
    if len(active):
        coords[active,1] += np.array([retract(co[i, 0], co[i, 2], .0423 if co[i, 0]>0 else -.0513, True)
                                     for i in active]) * (.5 if key.name=='Half_lids' else 1.)
    key.data.foreach_set('co', coords.astype(np.float32).ravel())
iris_rgb = make_iris()
skin_rgb = make_face()
if a.patch_output:
    # Store corrections relative to the original absolute shape keys. The
    # export adapters convert these to relative glTF/PMX morph offsets.
    corrections = np.array([np.array([v.co[:] for v in key.data])-original
                            for key, original in zip(keys, original_keys)], np.float32)
    changed = np.any(abs(corrections)>1e-8, axis=(0,2)) | np.any(abs(normal_delta)>1e-7,axis=1)
    mesh.calc_loop_triangles()
    material_ids, source_ids, names = [], [], []
    for slot, mat in enumerate(mesh.materials):
        ids = sorted({i for t in mesh.loop_triangles if t.material_index==slot
                      for i in t.vertices if changed[i]})
        for i in ids:
            material_ids.append(slot)
            source_ids.append(i)
        names.append(mat.name)
    source_ids = np.array(source_ids, np.int32)
    key_names = [key.name for key in keys]
    new_basis = np.array(vertices, np.float32)
    new_delta = np.zeros((len(keys), len(vertices), 3), np.float32)
    for name, strength, side in [('Blink',1.,0), ('Wink_L',1.,1),
                                 ('Wink_R',1.,-1), ('Half_lids',.5,0)]:
        mask = np.ones(len(vertices), bool) if not side else np.array(vertex_sides)==side
        new_delta[key_names.index(name),mask] = strength*(np.array(closed)[mask]-new_basis[mask])
    triangles, slots = [], []
    for face, slot in zip(faces, face_mats):
        for j in range(1,len(face)-1):
            triangles.append((face[0],face[j],face[j+1]))
            slots.append({2:0,1:1,0:2}[slot])
    if any(slot not in (0,1,2) for slot in face_mats):
        raise RuntimeError('Unexpected surface in export')
    a.patch_output.parent.mkdir(parents=True, exist_ok=True)
    with a.patch_output.open('xb') as stream:
        np.savez_compressed(stream, source_positions=original_co[source_ids].astype(np.float32),
            source_materials=np.array(names)[material_ids],
            corrections=corrections[:,source_ids], normal_delta=normal_delta[source_ids],
            key_names=np.array(key_names[1:]),
            vertices=new_basis, morphs=new_delta[1:], normals=np.array(normals,np.float32),
            triangles=np.array(triangles,np.int32), slots=np.array(slots,np.int32),
            uv=np.array(texcoords,np.float32), iris_rgb=iris_rgb, skin_rgb=skin_rgb)
    print('EYE_PATCH_EXPORTED', len(source_ids), len(vertices), len(triangles), flush=True)
    raise SystemExit(0)
apply_blender_face(bpy, mesh, original_co, skin_slot, skin_rgb)
data.materials[0] = mesh.materials[skin_slot]
brow = bpy.data.materials.new('Iris_Brow')
brow.use_nodes = True
brow.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.075,.033,.022,1)
brow.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .75
brow_slot = len(mesh.materials)
mesh.materials.append(brow)
face_slot = next(i for i,m in enumerate(mesh.materials) if m.name=='Face_3')
for poly in mesh.polygons:
    if poly.material_index == face_slot and original_co[list(poly.vertices),2].mean()>1.49:
        poly.material_index = brow_slot
iris_slot = next(i for i,m in enumerate(mesh.materials) if m.name=='Iris_1')
for t in mesh.loop_triangles:
    if t.material_index == iris_slot:
        for loop in t.loops:
            uv[loop].uv = iris_uv(co[mesh.loops[loop].vertex_index])
image = bpy.data.images.new('Original radial iris', width=iris_rgb.shape[1], height=iris_rgb.shape[0])
rgb = iris_rgb[::-1].astype(np.float32)/255
rgba = np.ones((*rgb.shape[:2],4), np.float32)
rgba[:,:,:3] = rgb
image.pixels.foreach_set(rgba.ravel())
packed = png_bytes(iris_rgb)
image.pack(data=packed, data_len=len(packed))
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
for ob in bpy.context.scene.objects:
    if ob.type == 'MESH':
        ob.hide_render = ob not in (obj, patch)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.view_settings.view_transform = 'AgX'
scene.view_settings.exposure = -1.8
for ob in scene.objects:
    if ob.type == 'LIGHT':
        ob.hide_render = True
scene.world = bpy.data.worlds.new('Review world')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.35, .35, .35, 1)
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .5
for loc, power, size in [((-.8,-1.5,2.4),55,1.), ((.8,-.8,1.8),25,.8)]:
    light = bpy.data.lights.new('Review light', 'AREA')
    light.energy, light.size = power, size
    ob = bpy.data.objects.new('Review light', light)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector((0,0,1.45))-ob.location).to_track_quat('-Z','Y').to_euler()
cam = bpy.data.objects.new('Review camera', bpy.data.cameras.new('Review camera'))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = 'ORTHO'
cam.data.ortho_scale = .21
target = Vector((0,-.10,1.454))
cam.location = target + Vector((0,-2,0) if a.front else (.35,-2,.08))
cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
scene.render.resolution_x, scene.render.resolution_y = 480, 360
scene.render.resolution_percentage = 100
if a.diagnostic:
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.color_type = 'MATERIAL'
    colors = {'Complexion_0':(.8,.35,.2,1), 'Face_3':(.05,.8,.1,1),
              'Iris_1':(.9,.8,.05,1), 'Eyes_3':(.05,.2,.9,1),
              'Lid edge review':(.1,.02,.02,1)}
    for mat in bpy.data.materials:
        if mat.name in colors:
            mat.diffuse_color = colors[mat.name]
a.output.mkdir(parents=True)
for value in a.frames:
    for block in list(keys)[1:]:
        block.value = 0
    for block in list(data.shape_keys.key_blocks)[1:]:
        block.value = 0
    keys[a.pose].value = value
    data.shape_keys.key_blocks[a.pose].value = value
    if a.gaze and a.gaze != a.pose:
        keys[a.gaze].value = .75
    bpy.context.view_layer.update()
    scene.render.filepath = str((a.output/f'{a.pose}-{value:.2f}.png').resolve())
    bpy.ops.render.render(write_still=True)
