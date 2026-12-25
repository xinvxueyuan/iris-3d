"""Apply an experimental eye patch to a new V68 GLB."""
import argparse
import copy
import io
import json
import mmap
from pathlib import Path
import struct
import subprocess

import numpy as np
from eye_patch_common import FaceCuts, SourceLookup, blender_from_gltf, gltf, load_patch
from iris_texture import iris_uv, png_bytes
from face_texture import face_uv
from patch_normals import morph_normal_deltas
from wrist_patch_common import WristPatch

p = argparse.ArgumentParser()
for name in ('source', 'patch', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
p.add_argument('--validator', type=Path, help='Validate the generated GLB in memory using gltf-validator')
p.add_argument('--wrist-patch', type=Path, help='Apply a compatible wrist interface patch')
a = p.parse_args()
if not a.source.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
patch = load_patch(a.patch)
patch_normal_morphs = morph_normal_deltas(patch) if 'neck_interface_version' in patch else None
lookup = SourceLookup(patch)
cuts = FaceCuts(patch['cut_faces']) if 'cut_faces' in patch else None
payloads = []
with a.source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
    magic, version, total, n, kind = struct.unpack_from('<4sIIII', raw)
    if (magic, version, kind) != (b'glTF', 2, 0x4e4f534a):
        raise ValueError('Invalid GLB')
    doc = json.loads(raw[20:20+n])
    size, kind = struct.unpack_from('<II', raw, 20+n)
    base = 28+n
    if kind != 0x004e4942 or base+size != total or len(doc['buffers']) != 1:
        raise ValueError('Unexpected binary layout')
    types = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
    widths = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
    def view(index, dtype, count, width, offset=0):
        v = doc['bufferViews'][index]
        dt = np.dtype(dtype)
        return np.ndarray((count, width), dt, buffer=raw,
            offset=base+v.get('byteOffset', 0)+offset,
            strides=(v.get('byteStride', dt.itemsize*width), dt.itemsize)).copy()
    def read(index):
        ac = doc['accessors'][index]
        dt, width = types[ac['componentType']], widths[ac['type']]
        arr = (view(ac['bufferView'], dt, ac['count'], width, ac.get('byteOffset', 0))
               if 'bufferView' in ac else np.zeros((ac['count'], width), dt))
        if 'sparse' in ac:
            s = ac['sparse']
            ix, val = s['indices'], s['values']
            ids = view(ix['bufferView'], types[ix['componentType']], s['count'], 1,
                       ix.get('byteOffset', 0))[:, 0]
            arr[ids] = view(val['bufferView'], dt, s['count'], width, val.get('byteOffset', 0))
        return arr
    def add(array, component, shape, target=None, bounds=False):
        array = np.ascontiguousarray(array)
        offset = size+sum(map(len, payloads))
        padding = (-offset) % 4
        if padding:
            payloads.append(bytes(padding))
            offset += padding
        v = {'buffer': 0, 'byteOffset': offset, 'byteLength': array.nbytes}
        if target:
            v['target'] = target
        vi = len(doc['bufferViews'])
        doc['bufferViews'].append(v)
        ac = {'bufferView': vi, 'componentType': component, 'count': len(array), 'type': shape}
        if bounds:
            ac['min'] = np.atleast_1d(array.min(axis=0)).tolist()
            ac['max'] = np.atleast_1d(array.max(axis=0)).tolist()
        ai = len(doc['accessors'])
        doc['accessors'].append(ac)
        payloads.append(array.tobytes())
        return ai
    def add_png(rgb, name):
        png = png_bytes(rgb)
        offset = size+sum(map(len, payloads))
        padding = (-offset)%4
        if padding:
            payloads.append(bytes(padding))
            offset += padding
        vi = len(doc['bufferViews'])
        doc['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(png)})
        payloads.append(png)
        ii = len(doc.setdefault('images', []))
        doc['images'].append({'name':name,'bufferView':vi,'mimeType':'image/png'})
        ti = len(doc.setdefault('textures', []))
        doc['textures'].append({'source':ii})
        return ti
    def tangents(pos, normal, uv, tri):
        e1,e2 = pos[tri[:,1]]-pos[tri[:,0]],pos[tri[:,2]]-pos[tri[:,0]]
        d1,d2 = uv[tri[:,1]]-uv[tri[:,0]],uv[tri[:,2]]-uv[tri[:,0]]
        det = d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]
        valid = abs(det)>1e-12
        tangent,bitangent = np.zeros_like(pos),np.zeros_like(pos)
        t = np.zeros_like(e1); b = np.zeros_like(e1)
        t[valid] = (e1[valid]*d2[valid,1,None]-e2[valid]*d1[valid,1,None])/det[valid,None]
        b[valid] = (e2[valid]*d1[valid,0,None]-e1[valid]*d2[valid,0,None])/det[valid,None]
        for corner in range(3):
            np.add.at(tangent,tri[:,corner],t)
            np.add.at(bitangent,tri[:,corner],b)
        tangent -= normal*np.sum(tangent*normal,axis=1)[:,None]
        for i in np.flatnonzero(np.linalg.norm(tangent,axis=1)<1e-8):
            tangent[i] = np.cross(normal[i],np.eye(3)[np.argmin(abs(normal[i]))])
        tangent /= np.maximum(np.linalg.norm(tangent,axis=1)[:,None],1e-12)
        sign = np.where(np.sum(np.cross(normal,tangent)*bitangent,axis=1)<0,-1.,1.)
        return np.column_stack((tangent,sign)).astype('<f4')
    node = next(x for x in doc['nodes'] if x.get('name') == 'Module_Face_Expressions')
    mesh = doc['meshes'][node['mesh']]
    names = list(patch['key_names'])
    if mesh['extras']['targetNames'] != names:
        raise ValueError('Morph order differs')
    matched = set()
    changed = 0
    brow_primitive = None
    removed_primitives = set()
    skin_material = copy.deepcopy(next(m for m in doc['materials'] if m['name']=='Complexion_0'))
    skin_material['name'] = 'Iris_Face_Skin'
    skin_material['pbrMetallicRoughness']['baseColorTexture'] = {
        'index':add_png(patch['skin_rgb'],'Original face albedo'),'texCoord':2}
    skin_index = len(doc['materials'])
    doc['materials'].append(skin_material)
    for prim in mesh['primitives']:
        mat = doc['materials'][prim['material']]['name']
        if mat not in set(patch['source_materials']):
            continue
        attrs = prim['attributes']
        xyz = read(attrs['POSITION'])
        blender = blender_from_gltf(xyz)
        if mat == 'Complexion_0':
            uv = face_uv(blender)
            micro = uv*16
            micro[:,1] = 1-micro[:,1]
            uv[:,1] = 1-uv[:,1]
            attrs['TEXCOORD_2'] = add(uv.astype('<f4'),5126,'VEC2',34962)
            attrs['TEXCOORD_1'] = add(micro.astype('<f4'),5126,'VEC2',34962)
            prim['material'] = skin_index
        indices, sources = [], []
        for i, pos in enumerate(blender):
            j = lookup.match(mat, pos)
            if j is not None:
                indices.append(i)
                sources.append(j)
                matched.add(j)
        if not indices:
            continue
        ids, src = np.array(indices), np.array(sources)
        correction = patch['corrections'][:, src]
        if mat == 'Iris_1':
            tex = read(attrs['TEXCOORD_0'])
            tex[ids] = np.array([iris_uv(v) for v in blender[ids]])
            tex[ids,1] = 1-tex[ids,1]
            attrs['TEXCOORD_0'] = add(tex.astype('<f4'), 5126, 'VEC2', 34962)
        xyz[ids] += gltf(correction[0])
        attrs['POSITION'] = add(xyz.astype('<f4'), 5126, 'VEC3', 34962, True)
        nd = gltf(patch['normal_delta'][src])
        normal = read(attrs['NORMAL'])
        source_tangent = read(attrs['TANGENT']) if mat == 'Iris_1' and 'TANGENT' in attrs else None
        if np.any(nd):
            normal[ids] += nd
            normal[ids] /= np.maximum(np.linalg.norm(normal[ids],axis=1)[:,None],1e-12)
            attrs['NORMAL'] = add(normal.astype('<f4'),5126,'VEC3',34962)
            if 'TANGENT' in attrs:
                tangent = read(attrs['TANGENT'])
                t = tangent[ids,:3]
                t -= normal[ids]*np.sum(t*normal[ids],axis=1)[:,None]
                tangent[ids,:3] = t/np.maximum(np.linalg.norm(t,axis=1)[:,None],1e-12)
                attrs['TANGENT'] = add(tangent.astype('<f4'),5126,'VEC4',34962)
        if mat == 'Iris_1' and 'cut_faces' in patch:
            sphere = patch['vertices'][np.unique(patch['triangles'][patch['slots'] == 0])]
            centers = []
            for side in (-1, 1):
                half = sphere[(sphere[:,0]+.0045)*side > 0]
                centers.append((half.min(axis=0)+half.max(axis=0))*.5)
            pos = blender_from_gltf(xyz[ids])
            center = np.where((pos[:,0] > -.0045)[:,None], centers[1], centers[0])
            analytic = (pos-center)/np.array((.021**2,.0206**2,.0168**2))
            analytic /= np.maximum(np.linalg.norm(analytic,axis=1)[:,None],1e-12)
            normal[ids] = gltf(analytic)
            attrs['NORMAL'] = add(normal.astype('<f4'),5126,'VEC3',34962)
            tri = read(prim['indices']).reshape(-1,3).astype(int)
            q = xyz[tri]
            cross = np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
            flip = (cross*normal[tri].mean(axis=1)).sum(axis=1) < 0
            tri[flip] = tri[flip,::-1]
            dtype = '<u2' if len(xyz)<65536 else '<u4'
            prim['indices'] = add(tri.reshape(-1).astype(dtype),5123 if dtype=='<u2' else 5125,'SCALAR',34963)
            if source_tangent is not None:
                tangent = source_tangent
                t = tangent[ids,:3]
                t -= normal[ids]*np.sum(t*normal[ids],axis=1)[:,None]
                tangent[ids,:3] = t/np.maximum(np.linalg.norm(t,axis=1)[:,None],1e-12)
                attrs['TANGENT'] = add(tangent.astype('<f4'),5126,'VEC4',34962)
        if mat == 'Complexion_0':
            tri = read(prim['indices']).reshape(-1,3).astype(int)
            if cuts:
                keep = np.array([not cuts.match(blender[f]) for f in tri])
                tri = tri[keep]
                if not len(tri):
                    removed_primitives.add(id(prim))
                    changed += len(ids)
                    continue
                dtype = '<u2' if len(xyz)<65536 else '<u4'
                prim['indices'] = add(tri.reshape(-1).astype(dtype),
                                      5123 if dtype=='<u2' else 5125,'SCALAR',34963)
            attrs['TANGENT'] = add(tangents(xyz,normal,micro,tri),5126,'VEC4',34962)
        for j, target in enumerate(prim['targets']):
            delta = read(target['POSITION'])
            delta[ids] += gltf(correction[j+1]-correction[0])
            target['POSITION'] = add(delta.astype('<f4'), 5126, 'VEC3', 34962, True)
            if mat == 'Iris_1' and 'cut_faces' in patch:
                posed = blender_from_gltf(xyz[ids]+delta[ids])
                center = np.where((posed[:,0] > -.0045)[:,None], centers[1], centers[0])
                pn = (posed-center)/np.array((.021**2,.0206**2,.0168**2))
                pn /= np.maximum(np.linalg.norm(pn,axis=1)[:,None],1e-12)
                ndelta = (read(target['NORMAL']) if 'NORMAL' in target
                          else np.zeros_like(normal))
                ndelta[ids] = gltf(pn)-normal[ids]
                target['NORMAL'] = add(ndelta.astype('<f4'),5126,'VEC3',34962)
        if mat == 'Face_3':
            triangles = read(prim['indices']).reshape(-1,3)
            brow = blender[triangles,2].mean(axis=1)>1.49
            if not brow.any() or brow.all():
                raise ValueError('Unexpected eyebrow partition')
            brow_primitive = copy.deepcopy(prim)
            dtype = '<u2' if len(xyz)<65536 else '<u4'
            component = 5123 if dtype=='<u2' else 5125
            prim['indices'] = add(triangles[~brow].reshape(-1).astype(dtype), component, 'SCALAR', 34963)
            brow_primitive['indices'] = add(triangles[brow].reshape(-1).astype(dtype), component, 'SCALAR', 34963)
        changed += len(ids)
    lookup.verify(matched)
    if cuts:
        cuts.verify()
    mesh['primitives'] = [p for p in mesh['primitives'] if id(p) not in removed_primitives]
    if brow_primitive is None:
        raise ValueError('Missing eyebrow primitive')
    brow_primitive['material'] = len(doc['materials'])
    doc['materials'].append({'name':'Iris_Brow','doubleSided':True,'pbrMetallicRoughness':{
        'baseColorFactor':[.075,.033,.022,1], 'metallicFactor':0, 'roughnessFactor':.75}})
    mesh['primitives'].append(brow_primitive)
    iris_mat = next(m for m in doc['materials'] if m['name']=='Iris_1')
    texture_index = add_png(patch['iris_rgb'],'Original radial iris')
    iris_mat['pbrMetallicRoughness'] = {'baseColorTexture':{'index':texture_index},
                                      'metallicFactor':0,'roughnessFactor':.22}
    for field in ('emissiveTexture','emissiveFactor','normalTexture'):
        iris_mat.pop(field, None)
    skin = doc['skins'][node['skin']]
    head = next(i for i, n in enumerate(skin['joints']) if doc['nodes'][n].get('name') == 'Head')
    materials = []
    for name, color, rough in [('EyePatch_Sclera', (.82,.78,.74,1), .28),
                                ('EyePatch_Lash', (.025,.009,.012,1), .6)]:
        materials.append(len(doc['materials']))
        doc['materials'].append({'name': name, 'doubleSided': True, 'pbrMetallicRoughness': {
            'baseColorFactor': color, 'metallicFactor': 0, 'roughnessFactor': rough}})
    for slot, material in enumerate([*materials, skin_index]):
        faces = patch['triangles'][patch['slots'] == slot]
        if not len(faces):
            continue
        ids, inverse = np.unique(faces, return_inverse=True)
        indices = inverse.reshape(-1).astype('<u2' if len(ids)<65536 else '<u4')
        joints = np.zeros((len(ids),4), '<u2')
        joints[:,0] = head
        weights = np.zeros((len(ids),4), '<f4')
        weights[:,0] = 1
        if 'skin_joint_weights' in patch:
            joint_lookup = {doc['nodes'][node].get('name'): i for i, node in enumerate(skin['joints'])}
            names = list(map(str, patch['skin_joint_names']))
            if not set(names) <= joint_lookup.keys():
                raise ValueError('Missing patch skin joints')
            indices_by_name = np.array([joint_lookup[name] for name in names], dtype='<u2')
            weights = patch['skin_joint_weights'][ids].astype('<f4')
            joints = indices_by_name[patch['skin_joint_ids'][ids]]
            joints[weights == 0] = 0
        elif 'head_weights' in patch:
            neck = next(i for i,n in enumerate(skin['joints']) if doc['nodes'][n].get('name')=='Neck')
            weights[:,0] = patch['head_weights'][ids]
            joints[:,1] = neck
            weights[:,1] = 1-weights[:,0]
            joints[weights==0] = 0
        attrs = {'POSITION': add(gltf(patch['vertices'][ids]).astype('<f4'), 5126, 'VEC3', 34962, True),
                 'NORMAL': add(gltf(patch['normals'][ids]).astype('<f4'), 5126, 'VEC3', 34962),
                 'JOINTS_0': add(joints, 5123, 'VEC4', 34962),
                 'WEIGHTS_0': add(weights, 5126, 'VEC4', 34962)}
        if slot == 2:
            uv = patch['uv'][ids].copy()
            micro = uv*16
            uv[:,1] = 1-uv[:,1]
            micro[:,1] = 1-micro[:,1]
            attrs['TEXCOORD_0'] = add(uv.astype('<f4'),5126,'VEC2',34962)
            attrs['TEXCOORD_1'] = add(micro.astype('<f4'),5126,'VEC2',34962)
            attrs['TEXCOORD_2'] = add(uv.astype('<f4'),5126,'VEC2',34962)
            pos = gltf(patch['vertices'][ids])
            normal = gltf(patch['normals'][ids])
            tri = indices.reshape(-1,3).astype(int)
            e1,e2 = pos[tri[:,1]]-pos[tri[:,0]],pos[tri[:,2]]-pos[tri[:,0]]
            d1,d2 = micro[tri[:,1]]-micro[tri[:,0]],micro[tri[:,2]]-micro[tri[:,0]]
            det = d1[:,0]*d2[:,1]-d1[:,1]*d2[:,0]
            valid = abs(det)>1e-12
            tangent,bitangent = np.zeros_like(pos),np.zeros_like(pos)
            t = np.zeros_like(e1); b = np.zeros_like(e1)
            t[valid] = (e1[valid]*d2[valid,1,None]-e2[valid]*d1[valid,1,None])/det[valid,None]
            b[valid] = (e2[valid]*d1[valid,0,None]-e1[valid]*d2[valid,0,None])/det[valid,None]
            for corner in range(3):
                np.add.at(tangent,tri[:,corner],t)
                np.add.at(bitangent,tri[:,corner],b)
            tangent -= normal*np.sum(tangent*normal,axis=1)[:,None]
            length = np.linalg.norm(tangent,axis=1)
            for i in np.flatnonzero(length<1e-8):
                tangent[i] = np.cross(normal[i],np.eye(3)[np.argmin(abs(normal[i]))])
            tangent /= np.maximum(np.linalg.norm(tangent,axis=1)[:,None],1e-12)
            sign = np.where(np.sum(np.cross(normal,tangent)*bitangent,axis=1)<0,-1.,1.)
            attrs['TANGENT'] = add(np.column_stack((tangent,sign)).astype('<f4'),5126,'VEC4',34962)
        targets = []
        for k,d in enumerate(patch['morphs']):
            target = {'POSITION': add(gltf(d[ids]).astype('<f4'), 5126, 'VEC3', 34962, True)}
            if patch_normal_morphs is not None:
                target['NORMAL'] = add(gltf(patch_normal_morphs[k,ids]).astype('<f4'),5126,'VEC3',34962)
            targets.append(target)
        mesh['primitives'].append({'attributes': attrs, 'indices': add(indices,
            5123 if indices.dtype.itemsize == 2 else 5125, 'SCALAR', 34963),
            'material': material, 'mode': 4, 'targets': targets})
    if a.wrist_patch:
        wrist = WristPatch(a.wrist_patch, 'core')
        hand_node = next(n for n in doc['nodes'] if n.get('name') == 'Module_Hands_Skin')
        hand_mesh = doc['meshes'][hand_node['mesh']]
        joint_nodes = doc['skins'][hand_node['skin']]['joints']
        joint_map = {doc['nodes'][node]['name']: i for i, node in enumerate(joint_nodes)}
        for prim in hand_mesh['primitives']:
            if doc['materials'][prim['material']]['name'] != 'Skin_8':
                continue
            attrs = prim['attributes']
            xyz, normal = read(attrs['POSITION']), read(attrs['NORMAL'])
            positions = blender_from_gltf(xyz)
            pairs = [(i, wrist.match(p)) for i, p in enumerate(positions) if .44 < abs(p[0]) < .55]
            pairs = [(i, j) for i, j in pairs if j is not None]
            if not pairs:
                continue
            dst, src = np.array(pairs).T
            xyz[dst] += gltf(wrist.data['delta'][src])
            normal[dst] += gltf(wrist.data['normal_delta'][src])
            normal[dst] /= np.maximum(np.linalg.norm(normal[dst], axis=1)[:, None], 1e-12)
            joints, weights = read(attrs['JOINTS_0']), read(attrs['WEIGHTS_0'])
            names = list(map(str, wrist.data['joint_names']))
            if not set(names) <= joint_map.keys():
                raise ValueError('Missing wrist joints')
            mapped = np.array([joint_map[n] for n in names], dtype=np.uint16)
            weights[dst] = wrist.data['joint_weights'][src]
            joints[dst] = mapped[wrist.data['joint_ids'][src]]
            joints[dst] = np.where(weights[dst] > 0, joints[dst], 0)
            attrs['POSITION'] = add(xyz.astype('<f4'), 5126, 'VEC3', 34962, True)
            attrs['NORMAL'] = add(normal.astype('<f4'), 5126, 'VEC3', 34962)
            attrs['JOINTS_0'] = add(joints.astype('<u2'), 5123, 'VEC4', 34962)
            attrs['WEIGHTS_0'] = add(weights.astype('<f4'), 5126, 'VEC4', 34962)
            if 'TANGENT' in attrs:
                tangent = read(attrs['TANGENT'])
                t = tangent[dst, :3]
                t -= normal[dst]*np.sum(t*normal[dst], axis=1)[:, None]
                tangent[dst, :3] = t/np.maximum(np.linalg.norm(t, axis=1)[:, None], 1e-12)
                attrs['TANGENT'] = add(tangent.astype('<f4'), 5126, 'VEC4', 34962)
            if wrist.color is not None:
                material = copy.deepcopy(doc['materials'][prim['material']])
                material['name'] = 'Iris_Wrist_Hand_Skin'
                material['pbrMetallicRoughness']['baseColorTexture']['index'] = add_png(wrist.color, 'Wrist albedo')
                prim['material'] = len(doc['materials'])
                doc['materials'].append(material)
        wrist.verify()
        print('WRIST_GLB_MATCHED', len(wrist.matched), flush=True)
    extra = b''.join(payloads)
    extra += bytes((-len(extra)) % 4)
    doc['buffers'][0]['byteLength'] = size+len(extra)
    encoded = json.dumps(doc, separators=(',', ':'), ensure_ascii=False).encode()
    encoded += b' '*((-len(encoded)) % 4)
print('EYE_GLB_PLAN', json.dumps({'matched_vertices': changed, 'added_bytes': len(extra),
                                  'head_joint': head, 'new_triangles': len(patch['triangles'])}))
def write_glb(out):
    with a.source.open('rb') as src:
        out.write(struct.pack('<4sIIII', b'glTF', 2, 28+len(encoded)+size+len(extra), len(encoded), 0x4e4f534a))
        out.write(encoded)
        out.write(struct.pack('<II', size+len(extra), 0x004e4942))
        src.seek(base)
        remaining = size
        while remaining:
            block = src.read(min(8*1024*1024, remaining))
            if not block:
                raise EOFError()
            out.write(block)
            remaining -= len(block)
        out.write(extra)

if a.validator:
    script = """
const fs = require('node:fs');
const validator = require(process.argv[1]);
validator.validateBytes(new Uint8Array(fs.readFileSync(0)), {maxIssues: 1000}).then(r => {
  process.stdout.write(JSON.stringify({errors:r.issues.numErrors, warnings:r.issues.numWarnings,
    infos:r.issues.numInfos, messages:r.issues.messages.filter(m=>m.severity<2).slice(0,20)}));
  if (r.issues.numErrors) process.exitCode=1;
}).catch(e=>{process.stderr.write(String(e));process.exitCode=1});
"""
    buffer = io.BytesIO()
    write_glb(buffer)
    result = subprocess.run(['node', '-e', script, str(a.validator.resolve())],
                            input=buffer.getvalue(), capture_output=True)
    print('EYE_GLB_VALIDATION', result.stdout.decode(), result.stderr.decode())
    if result.returncode:
        raise SystemExit(result.returncode)
if a.execute:
    with a.output.open('xb') as out:
        write_glb(out)
