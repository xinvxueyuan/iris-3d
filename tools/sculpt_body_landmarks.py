"""Shape anatomical planes and landmarks on the independent body candidate."""
import argparse
import json
from pathlib import Path
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--body',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--strength',type=float,default=1.)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args()
if not args.body.is_file() or args.output.exists() or not 0 < args.strength <= 1.5:
    raise SystemExit('Invalid input, output or strength')
with np.load(args.body,allow_pickle=False) as data: a = {k:data[k] for k in data.files}
p = a['vertices'].astype(np.float64); normals = a['normals'].astype(np.float64)
x,y,z = p.T; ax = abs(x)
def smooth(lo,hi,v):
    t = np.clip((v-lo)/(hi-lo),0,1); return t*t*(3-2*t)
offset = np.zeros(len(p)); parts = {}
def bump(name, center, radii, amount, gate=1.):
    global offset
    d = (p-np.array(center))/np.array(radii)
    value = amount*np.exp(-.5*np.sum(d*d,axis=1))*gate
    offset += value; parts[name] = float(abs(value).max())
front = np.maximum(0,-normals[:,1])**2
back = np.maximum(0,normals[:,1])**2
side = np.maximum(0,abs(normals[:,0]))**2
# Chest wall, clavicles, sternum, shoulder blades and lumbar groove.
bump('ribcage', (0,-.052,1.205), (.085,.04,.085), .008, front)
bump('sternum', (0,-.060,1.255), (.013,.035,.057), .0025, front)
bump('abdomen', (0,-.045,1.065), (.055,.035,.08), .003, front)
bump('navel', (0,-.05,1.038), (.008,.025,.009), -.0035, front)
bump('spinal_groove', (0,.05,1.17), (.012,.035,.16), -.004, back)
for s in (-1,1):
    # A sloping collarbone and lower rib margin.
    clav_z = 1.316 - .12*ax
    offset += .0055*np.exp(-.5*((z-clav_z)/.008)**2
        -.5*((x-s*.059)/.046)**2-.5*((y+.045)/.04)**2)*front
    rib_z = 1.15 + .24*ax
    offset += .0035*np.exp(-.5*((z-rib_z)/.014)**2
        -.5*((x-s*.063)/.042)**2-.5*((y+.045)/.035)**2)*front
    bump('scapula'+str(s),(s*.063,.05,1.255),(.038,.035,.052),.006,back)
    bump('latissimus'+str(s),(s*.075,.045,1.16),(.033,.032,.075),.0035,back)
    bump('iliac_crest'+str(s),(s*.105,0,.963),(.028,.065,.020),.006,side)
    bump('gluteal_plane'+str(s),(s*.064,.051,.908),(.047,.035,.045),.008,back)
    bump('hip_front'+str(s),(s*.084,-.047,.957),(.032,.03,.028),.004,front)
    bump('deltoid'+str(s),(s*.126,0,1.303),(.034,.048,.030),.005)
    bump('biceps'+str(s),(s*.205,-.031,1.251),(.050,.025,.048),.0045,front)
    bump('triceps'+str(s),(s*.217,.026,1.241),(.048,.025,.045),.004,back)
    bump('elbow'+str(s),(s*.303,.018,1.165),(.020,.021,.022),.004,back)
    bump('forearm'+str(s),(s*.365,-.019,1.119),(.047,.021,.042),.004,front)
    bump('quadriceps'+str(s),(s*.075,-.049,.715),(.043,.034,.12),.006,front)
    bump('vastus_medialis'+str(s),(s*.047,-.043,.557),(.024,.025,.045),.0045,front)
    bump('patella'+str(s),(s*.071,-.054,.510),(.024,.022,.030),.0045,front)
    bump('calf_medial'+str(s),(s*.051,.035,.412),(.025,.028,.062),.005,back)
    bump('calf_lateral'+str(s),(s*.096,.035,.380),(.023,.025,.060),.004,back)
    bump('tibial_crest'+str(s),(s*.071,-.025,.298),(.012,.021,.110),.003,front)
    bump('outer_ankle'+str(s),(s*.095,.003,.094),(.012,.020,.019),.004,side)
    bump('inner_ankle'+str(s),(s*.057,-.002,.111),(.013,.020,.020),.003,side)
# Preserve the measured neck and wrist interfaces.
protect = (1-smooth(1.305,1.337,z)) * (1-smooth(.425,.48,ax))
offset *= protect*args.strength
out = p + normals*offset[:,None]
# Gentle toe contour variation along the front of each foot.
for s in (-1,1):
    foot = (z < .070) & (s*x > 0)
    for dx,extent,width in [(-.023,.006,.008),(-.009,.005,.007),(.004,.003,.006),
                            (.016,.001,.006),(.026,-.002,.005)]:
        strength = np.exp(-.5*((x-s*(.0765+dx))/width)**2
                          -.5*((y+.132)/.018)**2) * foot * args.strength
        out[:,1] -= extent*strength
tri = a['triangles']; v0,v1,v2 = (out[tri[:,j]] for j in range(3))
fn = np.cross(v1-v0,v2-v0); n = np.zeros_like(out)
for j in range(3): np.add.at(n,tri[:,j],fn)
n /= np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-15)
q = a['triangle_uv'].astype(np.float64)
du = np.transpose(q[:,1:]-q[:,:1],(0,2,1))
dp = np.transpose(np.stack((v1-v0,v2-v0),axis=1),(0,2,1))
sv = np.linalg.svd(dp @ np.linalg.inv(du),compute_uv=False)
report = {'strength':args.strength,'vertices':len(out),
          'displacement_m_p95_p99_max':np.quantile(np.linalg.norm(out-p,axis=1),[.95,.99,1]).tolist(),
          'uv_anisotropy_p50_p95_p99':np.quantile(sv[:,0]/np.maximum(sv[:,1],1e-15),[.5,.95,.99]).tolist(),
          'limitations':'Art-directed anatomical landmarks; visual review and posed fit remain necessary.'}
print('BODY_SCULPT',json.dumps(report))
if args.execute:
    args.output.mkdir(parents=True); a['vertices']=out.astype(np.float32); a['normals']=n.astype(np.float32)
    with (args.output/'body.npz').open('xb') as f: np.savez_compressed(f,**a)
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
