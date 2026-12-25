"""Apply the experimental eye patch to a new V68 PMX."""
import argparse
import copy
import importlib.util
import io
import json
from pathlib import Path

import numpy as np
from eye_patch_common import FaceCuts, SourceLookup, load_patch
from iris_texture import iris_uv, png_bytes
from face_texture import face_uv
from wrist_patch_common import WristPatch
from pmx_wrist_subdivide import subdivide_wrist

p = argparse.ArgumentParser()
for name in ('source', 'parser', 'patch', 'expressions', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--validate-memory', action='store_true')
p.add_argument('--wrist-patch', type=Path, help='Apply a compatible wrist interface patch')
a = p.parse_args()
if not all(f.is_file() for f in (a.source,a.parser,a.patch,a.expressions)) or a.output.exists():
    raise SystemExit('Invalid paths')
spec = importlib.util.spec_from_file_location('pmx', str(a.parser.resolve()))
pmx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pmx)
model = pmx.load(str(a.source.resolve()))
patch = load_patch(a.patch)
lookup = SourceLookup(patch)
expressions = json.loads(a.expressions.read_text(encoding='utf-8'))
def to_pmx(v):
    return np.asarray(v)[..., [0,2,1]]*10
def from_pmx(v):
    return np.asarray(v)[..., [0,2,1]]*.1

wrist_texture_path = None
if a.wrist_patch:
    wrist = WristPatch(a.wrist_patch, 'pmx')
    mapping = json.loads((Path(__file__).resolve().parents[1]/'source/core-bone-map.json').read_text(encoding='utf-8'))
    if wrist.subdivision_levels:
        if wrist.subdivision_levels != 2:
            raise ValueError('Unsupported wrist subdivision')
        subdivide_wrist(model, pmx, mapping, wrist.subdivision_levels)
    bones = {mapping[b.name]: i for i, b in enumerate(model.bones) if b.name in mapping}
    if not set(map(str, wrist.data['joint_names'])) <= bones.keys():
        raise ValueError('Missing PMX wrist joints')
    offset = 0
    hand_ids = set()
    for mat in model.materials:
        count = mat.vertex_count//3
        if mat.name_e == 'Skin_8':
            hand_ids.update(i for f in model.faces[offset:offset+count] for i in f)
        offset += count
    changed_hand = set()
    for i in hand_ids:
        vertex = model.vertices[i]
        pos = from_pmx(vertex.co)
        j = wrist.match(pos)
        if j is None:
            continue
        changed_hand.add(i)
        vertex.co = tuple(to_pmx(pos+wrist.data['delta'][j]))
        normal = np.array(vertex.normal)+wrist.data['normal_delta'][j, [0,2,1]]
        vertex.normal = tuple(normal/max(np.linalg.norm(normal), 1e-12))
        row = [(bones[name], w) for name, w in wrist.weights(j)]
        weight = pmx.BoneWeight()
        if len(row) == 1:
            weight.type, weight.bones = pmx.BoneWeight.BDEF1, [row[0][0]]
        elif len(row) == 2:
            weight.type, weight.bones = pmx.BoneWeight.BDEF2, [b for b,w in row]
            weight.weights = [row[0][1]]
        else:
            row += [(row[0][0], 0.)]*(4-len(row))
            weight.type, weight.bones = pmx.BoneWeight.BDEF4, [b for b,w in row]
            weight.weights = [w for b,w in row]
        vertex.weight = weight
    wrist.verify()
    if any(getattr(item, 'index', -1) in changed_hand for morph in model.morphs
           for item in getattr(morph, 'offsets', ())):
        raise ValueError('Unexpected wrist vertex morph')
    if wrist.color is not None:
        wrist_texture_path = a.output.resolve().parent/'Iris-Wrist-Color.png'
        wrist_texture_bytes = png_bytes(wrist.color)
        if wrist_texture_path.exists() and wrist_texture_path.read_bytes() != wrist_texture_bytes:
            raise ValueError('A different wrist texture already exists')
        hand_mat = next(m for m in model.materials if m.name_e == 'Skin_8')
        hand_mat.texture = len(model.textures)
        tex = pmx.Texture()
        tex.path = str(wrist_texture_path)
        model.textures.append(tex)
    print('WRIST_PMX_MATCHED', len(changed_hand), flush=True)

by_name = {m.name: m for m in model.morphs}
if not all(isinstance(by_name.get(expressions[str(n)]), pmx.VertexMorph) for n in patch['key_names']):
    raise ValueError('Missing vertex morph')
matched, changed = set(), {}
offset = 0
for mat in model.materials:
    count = mat.vertex_count//3
    if mat.name_e == 'Complexion_0':
        skin_ids = {i for face in model.faces[offset:offset+count] for i in face}
        for i in skin_ids:
            u, v = face_uv(from_pmx(model.vertices[i].co))
            model.vertices[i].uv = (float(u), float(1-v))
    if mat.name_e in set(patch['source_materials']):
        ids = {i for face in model.faces[offset:offset+count] for i in face}
        for i in ids:
            j = lookup.match(mat.name_e, from_pmx(model.vertices[i].co))
            if j is not None:
                matched.add(j)
                changed[i] = j
    offset += count
lookup.verify(matched)
if 'cut_faces' in patch:
    cuts = FaceCuts(patch['cut_faces'])
    rebuilt,offset = [],0
    for mat in model.materials:
        count = mat.vertex_count//3
        faces = model.faces[offset:offset+count]
        offset += count
        if mat.name_e == 'Complexion_0':
            faces = [f for f in faces if not cuts.match([from_pmx(model.vertices[i].co) for i in f])]
            mat.vertex_count = 3*len(faces)
        rebuilt.extend(faces)
    cuts.verify()
    model.faces = rebuilt
face_offset = 0
for mat in model.materials:
    count = mat.vertex_count//3
    if mat.name_e == 'Face_3':
        original_faces = model.faces[face_offset:face_offset+count]
        brow_faces = [f for f in original_faces
                      if np.mean([from_pmx(model.vertices[i].co)[2] for i in f])>1.49]
        brow_set = set(brow_faces)
        other_faces = [f for f in original_faces if f not in brow_set]
        if not brow_faces or not other_faces:
            raise ValueError('Unexpected eyebrow partition')
        model.faces[face_offset:face_offset+count] = other_faces
        mat.vertex_count = 3*len(other_faces)
        brow = copy.deepcopy(mat)
        brow.name = brow.name_e = 'Iris_Brow'
        brow.diffuse, brow.specular = (.075,.033,.022,1), (.1,.1,.1)
        brow.ambient, brow.shininess = (.025,.011,.007), 12
        brow.texture = brow.sphere_texture = -1
        brow.sphere_texture_mode = 0
        brow.enabled_toon_edge = False
        brow.vertex_count = 3*len(brow_faces)
        model.faces.extend(brow_faces)
        model.materials.append(brow)
        break
    face_offset += count
else:
    raise ValueError('Missing face material')
for i, j in changed.items():
    model.vertices[i].co = tuple(np.array(model.vertices[i].co)+to_pmx(patch['corrections'][0,j]))
    normal = np.array(model.vertices[i].normal)+patch['normal_delta'][j,[0,2,1]]
    model.vertices[i].normal = tuple(normal/max(np.linalg.norm(normal),1e-12))
    if patch['source_materials'][j] == 'Iris_1':
        u, v = iris_uv(patch['source_positions'][j])
        model.vertices[i].uv = (float(u), float(1-v))
if 'cut_faces' in patch:
    # The source iris has mixed winding after reprojection onto the new globe.
    # Orient each face outward and use the ellipsoid's analytic normal.
    sphere = patch['vertices'][np.unique(patch['triangles'][patch['slots'] == 0])]
    centers = {}
    for side in (-1, 1):
        half = sphere[(sphere[:, 0]+.0045)*side > 0]
        centers[side] = (half.min(axis=0)+half.max(axis=0))*.5
    offset = 0
    for mat in model.materials:
        count = mat.vertex_count//3
        if mat.name_e == 'Iris_1':
            faces = model.faces[offset:offset+count]
            ids = {i for face in faces for i in face}
            analytic = {}
            for i in ids:
                pos = from_pmx(model.vertices[i].co)
                c = centers[1 if pos[0] > -.0045 else -1]
                normal = (pos-c)/np.array((.021**2, .0206**2, .0168**2))
                normal /= max(np.linalg.norm(normal), 1e-12)
                analytic[i] = normal
                model.vertices[i].normal = tuple(normal[[0, 2, 1]])
            fixed = []
            for face in faces:
                q = np.array([from_pmx(model.vertices[i].co) for i in face])
                cross = np.cross(q[1]-q[0], q[2]-q[0])
                normal = sum(analytic[i] for i in face)
                fixed.append(tuple(reversed(face)) if np.dot(cross, normal) < 0 else face)
            model.faces[offset:offset+count] = fixed
            break
        offset += count
texture_path = a.output.resolve().parent/'Iris-EyePatch-Color.png'
texture_bytes = png_bytes(patch['iris_rgb'])
if texture_path.exists() and texture_path.read_bytes() != texture_bytes:
    raise ValueError('A different eye texture already exists at the output path')
texture = pmx.Texture()
texture.path = str(texture_path)
iris_mat = next(m for m in model.materials if m.name_e == 'Iris_1')
iris_mat.texture = len(model.textures)
iris_mat.diffuse = (1.,1.,1.,1.)
iris_mat.specular = (.2,.2,.2)
iris_mat.shininess = 24
iris_mat.sphere_texture = -1
iris_mat.sphere_texture_mode = 0
model.textures.append(texture)
skin_path = a.output.resolve().parent/'Iris-FacePatch-Color.png'
skin_bytes = png_bytes(patch['skin_rgb'])
if skin_path.exists() and skin_path.read_bytes() != skin_bytes:
    raise ValueError('A different face texture already exists at the output path')
skin_texture = pmx.Texture()
skin_texture.path = str(skin_path)
skin_mat = next(m for m in model.materials if m.name_e == 'Complexion_0')
skin_mat.texture = len(model.textures)
skin_mat.diffuse = (1.,1.,1.,1.)
model.textures.append(skin_texture)
head = next(i for i,b in enumerate(model.bones) if b.name_e == 'Head')
start = len(model.vertices)
neck = next((i for i,b in enumerate(model.bones) if b.name_e=='Neck'),None)
if 'skin_joint_weights' in patch:
    mapping = json.loads((Path(__file__).resolve().parents[1]/'source/core-bone-map.json').read_text(encoding='utf-8'))
    bone_lookup = {mapping[b.name]: i for i,b in enumerate(model.bones) if b.name in mapping}
    joint_names = list(map(str, patch['skin_joint_names']))
    if not set(joint_names) <= bone_lookup.keys():
        raise ValueError('Missing PMX skin joint')
for index,(pos, normal, uv) in enumerate(zip(patch['vertices'], patch['normals'], patch['uv'])):
    v = pmx.Vertex()
    v.co = tuple(to_pmx(pos))
    v.normal = tuple(np.asarray(normal)[[0,2,1]])
    v.uv = (float(uv[0]),float(1-uv[1]))
    v.weight = pmx.BoneWeight()
    w = float(patch['head_weights'][index]) if 'head_weights' in patch else 1.
    if 'skin_joint_weights' in patch:
        active = [(bone_lookup[joint_names[j]], float(w)) for j,w in
                  zip(patch['skin_joint_ids'][index], patch['skin_joint_weights'][index]) if w > 1e-7]
        if len(active) == 1:
            v.weight.type = pmx.BoneWeight.BDEF1
            v.weight.bones = [active[0][0]]
        elif len(active) == 2:
            v.weight.type = pmx.BoneWeight.BDEF2
            v.weight.bones = [b for b,w in active]
            v.weight.weights = [active[0][1]]
        else:
            if len(active) < 3:
                raise ValueError('Unweighted PMX vertex')
            active += [(active[0][0], 0.)]*(4-len(active))
            v.weight.type = pmx.BoneWeight.BDEF4
            v.weight.bones = [b for b,w in active]
            v.weight.weights = [w for b,w in active]
    elif w<1-1e-6:
        if neck is None:
            raise ValueError('Missing neck bone')
        v.weight.type = pmx.BoneWeight.BDEF2
        v.weight.bones, v.weight.weights = [head,neck],[w]
    else:
        v.weight.type = pmx.BoneWeight.BDEF1
        v.weight.bones = [head]
    v.edge_scale = 0
    model.vertices.append(v)
for slot, name, color in [(0,'EyePatch_Sclera',(.82,.78,.74,1)),
                          (1,'EyePatch_Lash',(.025,.009,.012,1)),
                          (2,'Iris_Ears',(1.,1.,1.,1))]:
    if not np.any(patch['slots']==slot):
        continue
    mat = copy.deepcopy(skin_mat) if slot==2 else pmx.Material()
    mat.name = mat.name_e = name
    mat.diffuse = color
    mat.specular = (.1,.1,.1)
    mat.shininess = 12
    mat.ambient = tuple(c*.3 for c in color[:3])
    mat.edge_color = (0,0,0,0)
    mat.enabled_toon_edge = False
    mat.enabled_drop_shadow = slot==2
    if slot == 2 and 'neck_interface_version' in patch:
        if int(patch['neck_interface_version']) not in (1, 2):
            raise ValueError('Unsupported neck interface')
        body = next(m for m in model.materials if m.name_e == 'Iris_Body_Skin')
        mat.diffuse, mat.ambient = body.diffuse, body.ambient
        mat.specular, mat.shininess = body.specular, body.shininess
    mat.vertex_count = 0
    for face in patch['triangles'][patch['slots']==slot]:
        model.faces.append(tuple(start+int(i) for i in face[::-1]))
        mat.vertex_count += 3
    model.materials.append(mat)
for k, name in enumerate(patch['key_names']):
    morph = by_name[expressions[str(name)]]
    offsets = {o.index: o for o in morph.offsets}
    def add_offset(i, delta):
        if np.linalg.norm(delta) < 1e-9:
            return
        if i not in offsets:
            obj = pmx.VertexMorphOffset()
            obj.index, obj.offset = i, (0.,0.,0.)
            offsets[i] = obj
        offsets[i].offset = tuple(np.array(offsets[i].offset)+to_pmx(delta))
    for i, j in changed.items():
        add_offset(i, patch['corrections'][k+1,j]-patch['corrections'][0,j])
    for j in np.flatnonzero(np.linalg.norm(patch['morphs'][k],axis=1)>1e-9):
        add_offset(start+int(j), patch['morphs'][k,j])
    morph.offsets = list(offsets.values())
print('EYE_PMX_PLAN', json.dumps({'matched_vertices':len(changed),
      'added_vertices':len(patch['vertices']), 'head_bone':head, 'morphs':len(patch['key_names'])}))

def serialize(path, buffer):
    fs = pmx.FileWriteStream.__new__(pmx.FileWriteStream)
    pmx.FileStream.__init__(fs, str(path), buffer, None)
    fs._FileWriteStream__fout = buffer
    header = pmx.Header(model)
    header.additional_uvs = 0
    header.save(fs)
    fs.setHeader(header)
    model.save(fs)

if a.validate_memory:
    buffer = io.BytesIO()
    serialize(a.source.resolve().parent/'in-memory.pmx', buffer)
    buffer.seek(0)
    fs = pmx.FileReadStream.__new__(pmx.FileReadStream)
    pmx.FileStream.__init__(fs, str(a.source.resolve()), buffer, None)
    fs._FileReadStream__fin = buffer
    header = pmx.Header()
    header.load(fs)
    fs.setHeader(header)
    check = pmx.Model()
    check.load(fs)
    if len(check.vertices) != len(model.vertices) or len(check.faces) != len(model.faces):
        raise RuntimeError('PMX round-trip count mismatch')
    if check.faces != model.faces:
        raise RuntimeError('PMX round-trip face mismatch')
    position_error = max(float(np.max(abs(np.array(v.co)-w.co)))
                         for v,w in zip(model.vertices,check.vertices))
    morph_error = 0.
    for original, decoded in zip(model.morphs,check.morphs):
        left = {o.index:np.array(o.offset) for o in original.offsets}
        right = {o.index:np.array(o.offset) for o in decoded.offsets}
        if left.keys() != right.keys():
            raise RuntimeError('PMX round-trip morph indices mismatch')
        morph_error = max(morph_error, max((float(np.max(abs(v-right[i])))
                           for i,v in left.items()), default=0.))
    if position_error>2e-5 or morph_error>2e-5:
        raise RuntimeError('PMX round-trip precision mismatch')
    print('EYE_PMX_ROUNDTRIP', json.dumps({'bytes':len(buffer.getvalue()),
          'position_error_pmx_units':position_error, 'morph_error_pmx_units':morph_error,
          'materials':len(check.materials)}))
if a.execute:
    if wrist_texture_path is not None and not wrist_texture_path.exists():
        with wrist_texture_path.open('xb') as out:
            out.write(wrist_texture_bytes)
    if not texture_path.exists():
        with texture_path.open('xb') as out:
            out.write(texture_bytes)
    if not skin_path.exists():
        with skin_path.open('xb') as out:
            out.write(skin_bytes)
    with a.output.open('xb') as out:
        serialize(a.output.resolve(), out)
