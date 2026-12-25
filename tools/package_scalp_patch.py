"""Package a compact, optional V68 scalp refinement."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

p=argparse.ArgumentParser()
p.add_argument('--patch',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
if not a.patch.is_file() or a.output.exists():raise SystemExit('Invalid paths')
with __import__('numpy').load(a.patch,allow_pickle=False) as d:
    report=json.loads(str(d['report']))
if report['inverted_triangles']:raise SystemExit('Patch contains inverted triangles')
print('SCALP_PATCH_PACKAGE',json.dumps(report))
if a.execute:
    a.output.mkdir(parents=True)
    dest=a.output/'scalp-patch.npz'
    with a.patch.open('rb') as src,dest.open('xb') as out:shutil.copyfileobj(src,out)
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    (a.output/'README.txt').write_text(
        'V69 optional scalp patch for the V68 hairless model.\n'
        'The patch adjusts positions by at most 2 mm and preserves expression offsets.\n'
        'Use tools/apply_scalp_glb.py, tools/apply_scalp_pmx.py or tools/apply_scalp_blend.py.\n'
        'Each tool previews by default and writes a new file only with --execute.\n'
        'For PMX, supply the MMD Tools PMX parser and retain the V68 texture folder.\n'
        'Residual sharp edges remain; review expressions and appearance before production use.\n',
        encoding='utf-8')
    rows=[]
    for f in sorted(a.output.iterdir()):
        if f.is_file():
            with f.open('rb') as stream:h=hashlib.file_digest(stream,'sha256').hexdigest()
            rows.append(f'{h}  {f.name}')
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
