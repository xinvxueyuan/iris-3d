"""Package the optional V68 eye-socket smoothing patch without duplicating models."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

p = argparse.ArgumentParser()
for name in ('head', 'patch', 'review', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
images = [a.review/'before-quarter.png', a.review/'after-quarter.png']
if not a.head.is_file() or not a.patch.is_file() or not all(f.is_file() for f in images) or a.output.exists():
    raise SystemExit('Invalid paths')
audit = Path(__file__).with_name('audit_orbit_patch.py')
result = subprocess.run([sys.executable, str(audit), '--head', str(a.head), '--patch', str(a.patch)],
                        check=True, capture_output=True, text=True)
metrics = json.loads(result.stdout.strip().removeprefix('ORBIT_AUDIT '))
with np.load(a.patch, allow_pickle=False) as d:
    report = json.loads(str(d['report']))
report['audit'] = metrics
report['scope'] = 'Optional V68 complexion patch; independent of V69.'
print('ORBIT_PACKAGE', json.dumps({k:v for k,v in report.items() if k!='audit'}))
if a.execute:
    a.output.mkdir(parents=True)
    with a.patch.open('rb') as src, (a.output/'orbit-patch.npz').open('xb') as dst:
        shutil.copyfileobj(src, dst)
    (a.output/'report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    for src in images:
        with src.open('rb') as inp, (a.output/src.name).open('xb') as out:
            shutil.copyfileobj(inp, out)
    (a.output/'README.txt').write_text(
        'V70 可选眼眶上方皮肤修正，基于 V68。\n'
        '使用 tools/apply_scalp_blend.py、apply_scalp_glb.py 或 apply_scalp_pmx.py，'
        '传入此目录的 orbit-patch.npz。各工具默认只检查，使用 --execute 写入新文件。\n'
        'PMX 需要 MMD Tools 的 PMX 解析器，并保留原贴图目录。\n'
        '本补丁与 V69 独立，不能直接叠加到已修改的文件。\n'
        '修正限于眼眶上方局部皮肤，最大位移 3 mm。预览使用简化光照。'
        '原始眼部组件和闭眼表情仍有缺陷，尚未修复。\n', encoding='utf-8')
    rows = []
    for f in sorted(a.output.iterdir()):
        with f.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(f'{digest}  {f.name}')
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n', encoding='ascii')
