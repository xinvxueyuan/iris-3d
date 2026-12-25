"""Broaden joint transitions on the independent body for stress-pose review."""
import argparse
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--body',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args()
if not args.body.is_file() or args.output.exists():
    raise SystemExit('Missing input or output already exists')
with np.load(args.body,allow_pickle=False) as data:
    arrays = {k:data[k] for k in data.files}
names = arrays['joint_names']; heads = dict(zip(names,arrays['joint_heads'].astype(np.float64)))
lookup = {str(n):i for i,n in enumerate(names)}
def smooth(a,b,x):
    t = min(1.,max(0.,(x-a)/(b-a))); return t*t*(3-2*t)
def chain(names,boundaries,widths,t):
    result = {names[0]:1.}
    for name,center,width in zip(names[1:],boundaries,widths):
        alpha = smooth(center-width,center+width,t)
        result = {k:v*(1-alpha) for k,v in result.items()}; result[name] = alpha
    return result
def weights(p):
    x,y,z = p; side = 'L' if x >= 0 else 'R'; ax = abs(x)
    torso = chain(['Hips','Spine','Chest'],[1.025,1.19],[.085,.09],z)
    neck = smooth(1.295,1.36,z)
    torso = {k:v*(1-neck) for k,v in torso.items()}; torso['Neck'] = neck
    head = smooth(1.35,1.40,z)
    torso = {k:v*(1-head) for k,v in torso.items()}; torso['Head'] = head
    leg_alpha = 1-smooth(.82,1.01,z)
    if leg_alpha:
        width = .0005+.035*smooth(.78,.87,z); left = smooth(-width,width,x)
        torso = {k:v*(1-leg_alpha) for k,v in torso.items()}
        for label,share in (('L',left),('R',1-left)):
            knee,ankle = heads['LowerLeg.'+label],heads['Foot.'+label]
            leg = chain(['UpperLeg.'+label,'LowerLeg.'+label,'Foot.'+label],
                        [-knee[2],-ankle[2]],[.115,.06],-z)
            toe = smooth(.07,.14,-y)*(1-smooth(.04,.10,z))
            leg = {k:v*(1-toe) for k,v in leg.items()}; leg['Toes.'+label] = toe
            for k,v in leg.items(): torso[k] = torso.get(k,0)+leg_alpha*share*v
    start,end = heads['UpperArm.'+side],heads['Hand.'+side]
    axis = end-start; length = np.linalg.norm(axis); axis /= length
    t = float(np.dot(p-start,axis))
    distance = np.linalg.norm(p-(start+axis*np.clip(t,0,length)))
    arm = smooth(-.08,.11,t)*smooth(.045,.15,ax)*(1-smooth(.075,.17,distance))
    shoulder = smooth(.035,.13,ax)*smooth(1.22,1.32,z)*(1-arm)
    torso = {k:v*(1-shoulder) for k,v in torso.items()}; torso['Shoulder.'+side] = shoulder
    arm_chain = chain(['UpperArm.'+side,'UpperArmTwist.'+side,'LowerArm.'+side,
                       'LowerArmTwist.'+side,'Hand.'+side],
                      [.16,.238,.385,length],[.075,.095,.09,.06],t)
    result = {k:v*(1-arm) for k,v in torso.items()}
    for k,v in arm_chain.items(): result[k] = result.get(k,0)+arm*v
    return result
ids = np.zeros_like(arrays['joint_ids']); values = np.zeros_like(arrays['joint_weights'])
discarded = []
for i,p in enumerate(arrays['vertices'].astype(np.float64)):
    all_weights = sorted(((k,v) for k,v in weights(p).items() if v>1e-7),key=lambda v:-v[1])
    keep = all_weights[:4]; total = sum(v for k,v in keep)
    discarded.append(sum(v for k,v in all_weights[4:]))
    for j,(name,value) in enumerate(keep):
        ids[i,j] = lookup[name]; values[i,j] = value/total
report = {'vertices':len(ids),'max_influences':int((values>1e-7).sum(axis=1).max()),
          'max_sum_error':float(abs(values.sum(axis=1)-1).max()),
          'discarded_weight_p95_p99_max':np.quantile(discarded,[.95,.99,1]).tolist(),
          'method':'Wider smooth joint transitions with four-influence pruning'}
print('BODY_REWEIGHT',json.dumps(report))
if args.execute:
    args.output.mkdir(parents=True)
    arrays['joint_ids'] = ids; arrays['joint_weights'] = values
    with (args.output/'body.npz').open('xb') as stream: np.savez_compressed(stream,**arrays)
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
