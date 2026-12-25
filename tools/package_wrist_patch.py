"""Package a verified wrist patch and small review assets into a new directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from public_png import copy_public_png

p = argparse.ArgumentParser()
for name in ('patch', 'head', 'fit', 'validation', 'finger-skin', 'core-motion', 'baseline-motion',
             'pmx-standard', 'pmx-physics', 'core-review', 'pmx-review',
             'baseline-core', 'baseline-pmx', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--version', required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
reports = {'fit.json':a.fit, 'validation.json':a.validation, 'finger-skin.json':a.finger_skin, 'core-motion.json':a.core_motion,
           'baseline-core-motion.json':a.baseline_motion, 'pmx-standard-motion.json':a.pmx_standard,
           'pmx-physics-motion.json':a.pmx_physics}
images = {'core-front.png':a.core_review/'wrist-front.png',
          'core-twist.png':a.core_review/'wrist-twist.png',
          'pmx-front.png':a.pmx_review/'wrist-front.png',
          'pmx-quarter.png':a.pmx_review/'wrist-quarter.png',
          'baseline-core-front.png':a.baseline_core/'wrist-front.png',
          'baseline-pmx-quarter.png':a.baseline_pmx/'wrist-quarter.png'}
if not a.version.isalnum() or a.output.exists() or not all(
        f.is_file() for f in (a.patch,a.head,*reports.values(),*images.values())):
    raise SystemExit('Invalid paths')
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
sha = digest(a.patch)
data = {n:json.loads(f.read_text(encoding='utf-8-sig')) for n,f in reports.items()}
for name in ('fit.json','finger-skin.json','core-motion.json','pmx-standard-motion.json','pmx-physics-motion.json'):
    if data[name].get('patch_sha256') != sha:
        raise ValueError('Mismatched evidence: '+name)
v = data['validation.json']
if v['wrist_sha256'] != sha or v['head_sha256'] != digest(a.head):
    raise ValueError('Validation belongs to a different patch')
if v['glb']['errors'] or v['glb']['warnings'] or not v['blender']['wrist_matched']:
    raise ValueError('Format validation failed')
for format_name in ('core','pmx'):
    fit = data['fit.json'][format_name]
    if fit['reversed_faces'] or any(s['outside'] for s in fit['proximal_exposure'].values()):
        raise ValueError('Invalid fitted surface')
for name in ('pmx-standard-motion.json','pmx-physics-motion.json'):
    for pose in data[name]['poses'].values():
        for side in pose.values():
            if side['candidate'][1] > side['baseline'][1]:
                raise ValueError('PMX motion regressed')
print(json.dumps({'version':a.version,'patch_sha256':sha,
                  'files':1+len(reports)+len(images)+2}),flush=True)
if a.execute:
    a.output.mkdir(parents=True,exist_ok=False)
    for src,name in [(a.patch,'wrist-patch.npz'),*((f,n) for n,f in reports.items())]:
        with src.open('rb') as inp,(a.output/name).open('xb') as out:
            shutil.copyfileobj(inp,out)
    for name,src in images.items():
        copy_public_png(src,a.output/name)
    (a.output/'README.txt').write_text(
        f'{a.version} Iris 腕部连接实验候选，基于 V74 头部和 V68 身体。\n'
        '使用 tools/apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 apply_eye_patch_pmx.py，'
        '传入 --patch assets/V74/head-patch.npz --wrist-patch assets/V75/wrist-patch.npz。'
        '默认仅检查，--execute 写入新文件。\n'
        'PMX 腕部局部细分，保留 UV 和蒙皮。预览使用 Blender 光照。'
        '原生 MMD 回放、极端动作和手指形变仍需验证。\n',encoding='utf-8')
    rows = [f'{digest(f)}  {f.name}' for f in sorted(a.output.iterdir())]
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
