"""Append the independent body to an existing Iris GLB without rewriting its meshes."""
import argparse
import json
import shutil
import struct
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
for name in ('source','body','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args()
if not args.source.is_file() or not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
with args.source.open('rb') as stream:
    magic,version,total,length,kind = struct.unpack('<4sIIII',stream.read(20))
    if (magic,version,kind) != (b'glTF',2,0x4e4f534a):
        raise SystemExit('Expected GLB 2.0')
    doc = json.loads(stream.read(length))
    bin_length, bin_kind = struct.unpack('<II',stream.read(8))
    if bin_kind != 0x004e4942 or stream.tell()+bin_length != total:
        raise SystemExit('Unexpected binary chunk')
    bin_start = stream.tell()
if len(doc['buffers']) != 1 or doc['buffers'][0]['byteLength'] > bin_length:
    raise SystemExit('Unexpected buffer layout')
with np.load(args.body,allow_pickle=False) as data:
    arrays = {k:data[k] for k in data.files}
def to_gltf(v):
    return v[..., [0,2,1]] * np.array([1,1,-1],np.float32)
pos = to_gltf(arrays['vertices']); normals = to_gltf(arrays['normals'])
tri = arrays['triangles']; uv = arrays['triangle_uv'].astype(np.float64)
uv[...,1] = 1-uv[...,1]
skin = doc['skins'][0]
joint_lookup = {doc['nodes'][node]['name']:i for i,node in enumerate(skin['joints'])}
names = arrays['joint_names']; ids = arrays['joint_ids']; weights = arrays['joint_weights']
used = set(str(names[i]) for i in ids[weights > 1e-7])
if not used <= joint_lookup.keys():
    raise SystemExit('Missing skin joints: '+str(sorted(used-joint_lookup.keys())))
mapped = np.zeros_like(ids,dtype=np.uint16)
for i,name in enumerate(names):
    if str(name) in joint_lookup: mapped[ids == i] = joint_lookup[str(name)]
weights = weights.copy()
weights[weights <= 1e-7] = 0
weights /= weights.sum(axis=1)[:,None]
mapped[weights == 0] = 0

lookup = {}; source_indices = []; texcoords = []; tangents = []; bitangents = []; indices = []
for face,q in zip(tri,uv):
    p = pos[face].astype(np.float64)
    e1,e2 = p[1]-p[0],p[2]-p[0]; d1,d2 = q[1]-q[0],q[2]-q[0]
    det = d1[0]*d2[1]-d1[1]*d2[0]
    if abs(det) < 1e-12: raise SystemExit('Degenerate UV')
    tangent = (e1*d2[1]-e2*d1[1])/det
    bitangent = (e2*d1[0]-e1*d2[0])/det
    for vertex,coord in zip(face,q):
        sign = 1 if np.dot(np.cross(normals[vertex],tangent),bitangent) >= 0 else -1
        key = (int(vertex),*np.round(coord,7),sign)
        if key not in lookup:
            lookup[key] = len(source_indices); source_indices.append(int(vertex))
            texcoords.append(coord); tangents.append(np.zeros(3)); bitangents.append(np.zeros(3))
        index = lookup[key]; indices.append(index)
        tangents[index] += tangent; bitangents[index] += bitangent
source_indices = np.array(source_indices); texcoords = np.array(texcoords,np.float32)
n = normals[source_indices]; t = np.array(tangents)
t -= n*np.sum(n*t,axis=1)[:,None]
t /= np.maximum(np.linalg.norm(t,axis=1)[:,None],1e-12)
signs = np.where(np.sum(np.cross(n,t)*np.array(bitangents),axis=1)>=0,1.,-1.)
t = np.column_stack((t,signs)).astype(np.float32)
micro = texcoords.copy(); micro[:,0] *= 8; micro[:,1] = 1-8*(1-micro[:,1])
index_type = np.uint16 if len(source_indices) < 65536 else np.uint32
payloads = []
def accessor(array, component, shape, target, bounds=False):
    array = np.ascontiguousarray(array); raw = array.tobytes()
    offset = bin_length + sum(len(x) for x in payloads)
    pad = (-offset)%4
    if pad: payloads.append(bytes(pad)); offset += pad
    view = len(doc['bufferViews'])
    doc['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(raw),'target':target})
    payloads.append(raw)
    item = {'bufferView':view,'componentType':component,'count':len(array),'type':shape}
    if bounds:
        item['min'] = array.min(axis=0).tolist(); item['max'] = array.max(axis=0).tolist()
    index = len(doc['accessors']); doc['accessors'].append(item); return index
attributes = {
    'POSITION':accessor(pos[source_indices].astype('<f4'),5126,'VEC3',34962,True),
    'NORMAL':accessor(n.astype('<f4'),5126,'VEC3',34962),
    'TANGENT':accessor(t.astype('<f4'),5126,'VEC4',34962),
    'TEXCOORD_0':accessor(texcoords.astype('<f4'),5126,'VEC2',34962),
    'TEXCOORD_1':accessor(micro.astype('<f4'),5126,'VEC2',34962),
    'JOINTS_0':accessor(mapped[source_indices].astype('<u2'),5123,'VEC4',34962),
    'WEIGHTS_0':accessor(weights[source_indices].astype('<f4'),5126,'VEC4',34962)}
index = accessor(np.array(indices,dtype=index_type),5123 if index_type == np.uint16 else 5125,'SCALAR',34963)
skin_mat = next(m for m in doc['materials'] if m['name']=='Complexion_0')
def linear(x): return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
material = len(doc['materials'])
rough = dict(skin_mat['pbrMetallicRoughness']['metallicRoughnessTexture']); rough['texCoord'] = 1
normal = dict(skin_mat['normalTexture']); normal['texCoord'] = 1; normal['scale'] = .9
doc['materials'].append({'name':'Iris_Body_Skin','doubleSided':True,
    'pbrMetallicRoughness':{'baseColorFactor':[linear(1),linear(223/255),linear(215/255),1],
        'metallicFactor':0,'roughnessFactor':1,'metallicRoughnessTexture':rough},
    'normalTexture':normal})
mesh = len(doc['meshes'])
doc['meshes'].append({'name':'Module_Body_Anatomy','primitives':[
    {'attributes':attributes,'indices':index,'material':material,'mode':4}]})
node = len(doc['nodes']); doc['nodes'].append({'name':'Module_Body_Anatomy','mesh':mesh,'skin':0})
doc['scenes'][doc['scene']]['nodes'].append(node)
extra = b''.join(payloads); extra += bytes((-len(extra))%4)
doc['buffers'][0]['byteLength'] = bin_length+len(extra)
encoded = json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode('utf-8')
encoded += b' '*((-len(encoded))%4)
print('GLB_BODY',json.dumps({'vertices':len(source_indices),'triangles':len(indices)//3,
      'added_binary_bytes':len(extra),'joints':len(used)}))
if args.execute:
    with args.source.open('rb') as source, args.output.open('xb') as out:
        out.write(struct.pack('<4sIIII',b'glTF',2,12+8+len(encoded)+8+bin_length+len(extra),
                              len(encoded),0x4e4f534a))
        out.write(encoded); out.write(struct.pack('<II',bin_length+len(extra),0x004e4942))
        source.seek(bin_start)
        remaining = bin_length
        while remaining:
            block = source.read(min(8*1024*1024,remaining))
            if not block: raise EOFError('Truncated source')
            out.write(block); remaining -= len(block)
        out.write(extra)
