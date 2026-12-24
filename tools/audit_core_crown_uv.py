"""Read-only area audit for the Core crown UV layers. Run with Blender."""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file():
    raise SystemExit('Source missing')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
results = []
for obj in bpy.data.objects:
    if obj.type != 'MESH' or not obj.data.uv_layers.get('UV_Crown_Bake'):
        continue
    mesh = obj.data
    slots = [i for i,m in enumerate(mesh.materials) if m and m.name == 'Hair_3']
    n = len(mesh.polygons)
    mats = np.empty(n,np.int32); starts = np.empty(n,np.int32); sizes = np.empty(n,np.int32)
    mesh.polygons.foreach_get('material_index',mats)
    mesh.polygons.foreach_get('loop_start',starts)
    mesh.polygons.foreach_get('loop_total',sizes)
    selected = np.isin(mats,slots)
    if not np.any(selected):
        continue
    starts, sizes = starts[selected], sizes[selected]
    loops = np.concatenate([np.arange(s,s+k,dtype=np.int32) for s,k in zip(starts,sizes)])
    base = np.cumsum(np.r_[0,sizes[:-1]])
    following = np.repeat(base,sizes) + (np.arange(len(loops))-np.repeat(base,sizes)+1) % np.repeat(sizes,sizes)
    values = np.empty(len(mesh.loops)*2,np.float32)
    mesh.uv_layers['UV_Crown_Bake'].data.foreach_get('uv',values)
    original_uv = values.reshape((-1,2))[loops].astype(np.float64)
    uv = original_uv.copy()
    # Translate each polygon to its first corner before the area sum. Small
    # islands near the edge of the atlas otherwise lose precision in float32.
    uv -= np.repeat(uv[base], sizes, axis=0)
    nxt = uv[following]
    areas = .5*np.add.reduceat(uv[:,0]*nxt[:,1]-nxt[:,0]*uv[:,1],base)
    near = np.flatnonzero(abs(areas)<1e-12)
    polygon_ids = np.flatnonzero(selected)
    details = []
    for i in near:
        poly = mesh.polygons[int(polygon_ids[i])]
        details.append({'polygon':poly.index,'geometry_area_m2':poly.area,
                        'uv_area':float(areas[i]),
                        'uv':[values.reshape((-1,2))[j].tolist() for j in poly.loop_indices]})
    results.append({'object':obj.name,'faces':len(areas),'zero_area':int(np.sum(abs(areas)<1e-12)),
                    'near_zero_faces':details,
                    'absolute_area_sum':float(np.abs(areas).sum()),
                    'bounds':[original_uv.min(axis=0).tolist(),original_uv.max(axis=0).tolist()],
                    'active_uv':mesh.uv_layers.active.name})
print('CORE_CROWN_UV',json.dumps(results))
