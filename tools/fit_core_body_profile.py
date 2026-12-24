"""Apply a smooth, rig-centered clearance profile to an independent body."""
import argparse
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--body', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
with np.load(args.body, allow_pickle=False) as data:
    arrays = {k: data[k] for k in data.files}
p = arrays['vertices'].astype(np.float64)
heads = dict(zip(arrays['joint_names'], arrays['joint_heads'].astype(np.float64)))
def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)
out = p.copy()
for i, point in enumerate(p):
    x,y,z = point; side = 'L' if x >= 0 else 'R'
    hip,knee,ankle = (heads[n+'.'+side] for n in ('UpperLeg','LowerLeg','Foot'))
    leg_x = np.interp(z,[ankle[2],knee[2],hip[2]],[ankle[0],knee[0],hip[0]])
    leg_x = abs(leg_x) * (2*smooth(-.04,.04,x)-1)
    leg_y = np.interp(z,[.095,.14,.19,.24,.29,.34,.39,.43,.47,.50,.56,.60,.65,.70,.76,.81,.853,.91],
                       [.003,.003,.004,.005,.007,.009,.008,.003,-.009,-.017,-.023,-.024,-.018,-.008,-.004,-.002,0,0])
    leg_center = np.array((leg_x,leg_y,z))
    torso_center = np.array((0.,0.,z))
    leg = 1-smooth(.85,.96,z)
    center = leg*leg_center + (1-leg)*torso_center
    scale = .90*leg + .92*(1-leg)
    shaped = center + (point-center)*scale
    start,end = heads['UpperArm.'+side],heads['Hand.'+side]
    axis = end-start; length = np.linalg.norm(axis); axis /= length
    arm_center = start + axis*np.clip(np.dot(point-start,axis),0,length)
    arm = smooth(.085,.17,abs(x))*smooth(.97,1.06,z)
    arm_shape = arm_center + (point-arm_center)*.87
    shaped = shaped*(1-arm) + arm_shape*arm
    foot = 1-smooth(.075,.16,z)
    foot_center = np.array((ankle[0],-.05,.04))
    shaped = shaped*(1-foot) + (foot_center+(point-foot_center)*.84)*foot
    neck = smooth(1.29,1.335,z)
    out[i] = shaped*(1-neck) + point*neck
tri = arrays['triangles']; a,b,c = (out[tri[:,j]] for j in range(3))
face_normals = np.cross(b-a,c-a); normals = np.zeros_like(out)
for j in range(3):
    np.add.at(normals,tri[:,j],face_normals)
normals /= np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-15)
delta = np.linalg.norm(out-p,axis=1)
q = arrays['triangle_uv'].astype(np.float64)
du = np.transpose(q[:,1:]-q[:,:1],(0,2,1))
dp = np.transpose(np.stack((b-a,c-a),axis=1),(0,2,1))
valid = abs(np.linalg.det(du)) > 1e-12
sv = np.linalg.svd(dp[valid] @ np.linalg.inv(du[valid]),compute_uv=False)
report = {'method': 'Smooth rig-centered clearance profile', 'vertices': len(out),
          'displacement_m_p50_p95_p99_max': np.quantile(delta,[.5,.95,.99,1]).tolist(),
          'uv_anisotropy_p50_p95_p99': np.quantile(sv[:,0]/np.maximum(sv[:,1],1e-15),[.5,.95,.99]).tolist(),
          'limitations': 'Profile clearance is approximate. Check clothing intersections and posed surfaces.'}
print('BODY_PROFILE',json.dumps(report))
if args.execute:
    args.output.mkdir(parents=True)
    arrays['vertices'] = out.astype(np.float32); arrays['normals'] = normals.astype(np.float32)
    with (args.output/'body.npz').open('xb') as stream:
        np.savez_compressed(stream, **arrays)
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
