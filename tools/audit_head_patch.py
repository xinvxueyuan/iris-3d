"""Audit the source and added surfaces of the compact head patch."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from eye_patch_common import SourceLookup, load_patch

p = argparse.ArgumentParser()
for name in ('head','patch','output'):
    p.add_argument('--'+name,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a = p.parse_args()
if not a.head.is_file() or not a.patch.is_file() or a.output.exists():
    raise SystemExit('Invalid paths')
with np.load(a.head,allow_pickle=False) as f:
    head = {k:f[k] for k in f.files}
patch = load_patch(a.patch)
if list(head['morph_names'])!=list(patch['key_names']):
    raise SystemExit('Expression order mismatch')
lookup = SourceLookup(patch)
points,faces,mats = head['vertices'],head['triangles'],head['materials']
correction = np.zeros((len(patch['key_names'])+1,len(points),3),np.float32)
for material,name in enumerate(head['material_names']):
    ids = np.unique(faces[mats==material])
    for i in ids:
        j = lookup.match(str(name),points[i])
        if j is not None:
            correction[:,i] = patch['corrections'][:,j]
def cross(co,tri):
    q = co[tri]
    return np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
def compare(before,after):
    lengths = np.linalg.norm(before,axis=1)*np.linalg.norm(after,axis=1)
    valid = lengths>1e-14
    cosine = np.sum(before*after,axis=1)/np.maximum(lengths,1e-30)
    angle = np.degrees(np.arccos(np.clip(cosine[valid],-1,1)))
    return {'reversed':int(np.sum(valid & (cosine<0))),
            'angle_p95_deg':float(np.quantile(angle,.95)) if len(angle) else 0.,
            'angle_max_deg':float(angle.max()) if len(angle) else 0.}
changed = np.any(abs(correction)>1e-8,axis=(0,2))
active = np.any(changed[faces],axis=1)
with a.patch.open('rb') as stream:
    patch_hash = hashlib.file_digest(stream,'sha256').hexdigest()
report = {'patch_sha256':patch_hash,'source_affected_triangles':int(active.sum()),'poses':{}}
for k,name in enumerate(['Basis',*patch['key_names']]):
    original = points if k==0 else points+head['morph_delta'][k-1]
    updated = original+correction[k]
    stats = {}
    for m,material in enumerate(head['material_names']):
        tri = faces[active & (mats==m)]
        if len(tri):
            stats[str(material)] = compare(cross(original,tri),cross(updated,tri))
    report['poses'][str(name)] = stats
tri = patch['triangles']
base = cross(patch['vertices'],tri)
report['added'] = {'vertices':len(patch['vertices']),'triangles':len(tri),
                   'min_double_area_m2':float(np.linalg.norm(base,axis=1).min()),
                   'poses':{str(n):compare(base,cross(patch['vertices']+d,tri))
                            for n,d in zip(patch['key_names'],patch['morphs'])}}
print('HEAD_PATCH_AUDIT',json.dumps({'affected_triangles':int(active.sum()),
      'added_triangles':len(tri),'source_reversed_max':max(
          s['reversed'] for pose in report['poses'].values() for s in pose.values()),
      'added_reversed_max':max(s['reversed'] for s in report['added']['poses'].values())}))
if a.execute:
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2)
        f.write('\n')
