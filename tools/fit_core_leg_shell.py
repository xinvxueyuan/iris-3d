"""Fit leg clearance using cross sections of the existing tights surface."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

parser = argparse.ArgumentParser()
for name in ('source','body','output'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--clearance',type=float,default=.005)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
if not args.source.is_file() or not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
if not .002 <= args.clearance <= .012:
    raise SystemExit('Invalid clearance')
bpy.ops.wm.open_mainfile(filepath=str(args.source.resolve()))
obj = bpy.data.objects['Module_Tights_Tights']; obj.data.calc_loop_triangles()
tree = BVHTree.FromPolygons([(obj.matrix_world @ v.co)[:] for v in obj.data.vertices],
                           [t.vertices[:] for t in obj.data.loop_triangles], all_triangles=True)
with np.load(args.body,allow_pickle=False) as data:
    arrays = {k:data[k] for k in data.files}
p = arrays['vertices'].astype(np.float64)
heads = dict(zip(arrays['joint_names'],arrays['joint_heads'].astype(np.float64)))
def center(z, side):
    hip,knee,ankle = (heads[n+'.'+side] for n in ('UpperLeg','LowerLeg','Foot'))
    x = np.interp(z,[ankle[2],knee[2],hip[2]],[ankle[0],knee[0],hip[0]])
    y = np.interp(z,[.095,.14,.19,.24,.29,.34,.39,.43,.47,.50,.56,.60,.65,.70,.76,.81,.853,.91],
                  [.003,.003,.004,.005,.007,.009,.008,.003,-.009,-.017,-.023,-.024,-.018,-.008,-.004,-.002,0,0])
    return np.array((x,y,z))
zs = np.linspace(.13,.88,151); angles = np.arange(64)*2*np.pi/64
shells = {}; misses = {}
for side in ('L','R'):
    radii = np.full((len(zs),len(angles)),np.nan)
    for i,z in enumerate(zs):
        origin = center(z,side)
        for j,theta in enumerate(angles):
            direction = np.array((np.cos(theta),np.sin(theta),0.))
            traveled = 0.
            for _ in range(5):
                hit,n,_,distance = tree.ray_cast(origin+direction*traveled,direction,.20-traveled)
                if hit is None: break
                traveled += distance
                if np.dot(n,direction) > .05:
                    radii[i,j] = traveled; break
                traveled += .0001
    misses[side] = int(np.isnan(radii).sum())
    # Fill isolated missing angular samples from their section.
    for row in radii:
        good = np.flatnonzero(np.isfinite(row))
        if len(good) < 48:
            raise SystemExit('Insufficient shell coverage in a section')
        missing = np.flatnonzero(~np.isfinite(row))
        row[missing] = np.interp(missing,np.r_[good-64,good,good+64],np.tile(row[good],3))
    # A conservative neighborhood envelope suppresses scan irregularities.
    low = np.minimum.reduce([np.roll(radii,j,axis=1) for j in (-1,0,1)])
    padded = np.pad(low,((1,1),(0,0)),mode='edge')
    low = np.minimum.reduce([padded[k:k+len(zs)] for k in range(3)])
    for _ in range(2):
        pad = np.pad(low,((1,1),(0,0)),mode='edge')
        low = (2*low + np.roll(low,1,axis=1)+np.roll(low,-1,axis=1)+pad[:-2]+pad[2:])/6
    shells[side] = low
out = p.copy(); changed = 0
for i,point in enumerate(p):
    x,y,z = point
    if not .13 <= z <= .88: continue
    side = 'L' if x >= 0 else 'R'; c = center(z,side)
    radial = point[:2]-c[:2]; r = np.linalg.norm(radial)
    if r < 1e-8: continue
    angle = (np.arctan2(radial[1],radial[0]) % (2*np.pi))*64/(2*np.pi)
    zi = (z-zs[0])/(zs[-1]-zs[0])*(len(zs)-1)
    a,b = int(np.floor(zi)),int(np.floor(angle)) % 64
    a1,b1 = min(a+1,len(zs)-1),(b+1)%64
    f,g = zi-a,angle-b
    grid = shells[side]
    limit = ((1-f)*((1-g)*grid[a,b]+g*grid[a,b1])
             + f*((1-g)*grid[a1,b]+g*grid[a1,b1])) - args.clearance
    fade = min(1.,max(0.,(z-.13)/.025),max(0.,(.88-z)/.04))
    fade = fade*fade*(3-2*fade)
    factor = 1-fade*max(0.,1-max(0.,limit)/r)
    if factor < 1:
        out[i,:2] = c[:2]+radial*factor; changed += 1
tri = arrays['triangles']; a,b,c = (out[tri[:,j]] for j in range(3))
fn = np.cross(b-a,c-a); normals = np.zeros_like(out)
for j in range(3): np.add.at(normals,tri[:,j],fn)
normals /= np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-15)
delta = np.linalg.norm(out-p,axis=1)
q = arrays['triangle_uv'].astype(np.float64)
du = np.transpose(q[:,1:]-q[:,:1],(0,2,1))
dp = np.transpose(np.stack((b-a,c-a),axis=1),(0,2,1))
sv = np.linalg.svd(dp @ np.linalg.inv(du),compute_uv=False)
report = {'clearance_m':args.clearance,'sections':len(zs),'angles':64,'missing_ray_samples':misses,
          'vertices_changed':changed,'displacement_m_p95_p99_max':np.quantile(delta,[.95,.99,1]).tolist(),
          'uv_anisotropy_p50_p95_p99':np.quantile(sv[:,0]/np.maximum(sv[:,1],1e-15),[.5,.95,.99]).tolist(),
          'limitations':'Rest-pose cross sections approximate clearance; inspect posed and rest intersections.'}
print('LEG_SHELL',json.dumps(report),flush=True)
if args.execute:
    args.output.mkdir(parents=True)
    arrays['vertices'] = out.astype(np.float32); arrays['normals'] = normals.astype(np.float32)
    with (args.output/'body.npz').open('xb') as stream: np.savez_compressed(stream,**arrays)
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
