"""Export rest-hand UV triangles and positions for local texture diagnostics."""
import argparse
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('source', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
uvs = []; centers = []
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue
    mesh = obj.data
    slots = {i for i, m in enumerate(mesh.materials) if m and m.name == 'Skin_8'}
    if not slots:
        continue
    mesh.calc_loop_triangles(); n = len(mesh.loop_triangles)
    mats = np.empty(n, np.int32); loops = np.empty(n*3, np.int32); vertices = np.empty(n*3, np.int32)
    mesh.loop_triangles.foreach_get('material_index', mats)
    mesh.loop_triangles.foreach_get('loops', loops); mesh.loop_triangles.foreach_get('vertices', vertices)
    mask = np.isin(mats, list(slots))
    if not mask.any():
        continue
    uv = np.empty(len(mesh.loops)*2, np.float32); mesh.uv_layers['UVMap'].data.foreach_get('uv', uv)
    co = np.empty(len(mesh.vertices)*3, np.float32); mesh.vertices.foreach_get('co', co)
    matrix = np.asarray(obj.matrix_world, np.float64)
    co = co.reshape(-1, 3) @ matrix[:3,:3].T + matrix[:3,3]
    q = uv.reshape(-1,2)[loops.reshape(-1,3)[mask]].copy(); q[:,:,1] = 1-q[:,:,1]
    uvs.append(q); centers.append(co[vertices.reshape(-1,3)[mask]].mean(axis=1))
if not uvs:
    raise SystemExit('No hand triangles')
print('HAND_UV_TRIANGLES', sum(len(q) for q in uvs))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, uv=np.concatenate(uvs), center=np.concatenate(centers))
