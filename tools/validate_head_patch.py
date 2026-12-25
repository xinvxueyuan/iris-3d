"""Validate the compact patch without writing full model copies."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

p = argparse.ArgumentParser()
for name in ('patch','parser','validator','review-log','output'):
    p.add_argument('--'+name,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a = p.parse_args()
root = Path(__file__).resolve().parents[1]
if not all(x.exists() for x in (a.patch,a.parser,a.validator,a.review_log)) or a.output.exists():
    raise SystemExit('Invalid paths')
def run(args):
    return subprocess.run([sys.executable,*map(str,args)],cwd=root,check=True,
                          capture_output=True,text=True,encoding='utf-8').stdout
def record(output, prefix):
    line = next(s for s in output.splitlines() if s.startswith(prefix))
    return json.JSONDecoder().raw_decode(line[len(prefix):].strip())[0]
glb = run([root/'tools/apply_eye_patch_glb.py','--source',root/'assets/V68/Core/Iris-Bare-Head-V68.glb',
           '--patch',a.patch.resolve(),'--output',a.output.with_suffix('.glb').resolve(),
           '--validator',a.validator.resolve()])
report = {'glb':record(glb,'EYE_GLB_VALIDATION '),'pmx':{}}
for kind in ('standard','physics'):
    output = run([root/'tools/apply_eye_patch_pmx.py','--source',root/f'assets/V68/MMD/{kind}/Iris-V68.pmx',
        '--parser',a.parser.resolve(),'--patch',a.patch.resolve(),
        '--expressions',root/'source/core-expressions.json',
        '--output',(a.output.with_suffix('')/'model.pmx').resolve(),
        '--validate-memory'])
    report['pmx'][kind] = record(output,'EYE_PMX_ROUNDTRIP ')
log = a.review_log.read_text(encoding='utf-8-sig')
match = re.search(r'EYE_BLEND_VERIFY (\d+) expression drivers, head displacement ([\d.eE+-]+)',log)
if not match or 'Blender quit' not in log or 'Traceback (most recent call last)' in log:
    raise ValueError('Missing successful Blender verification')
report['blender'] = {'verified_expression_drivers':int(match[1]),
                     'head_displacement_m':float(match[2])}
with a.patch.open('rb') as f:
    report['patch_sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
report['native_mmd_playback'] = 'Not verified'
print('HEAD_FORMAT_VALIDATION',json.dumps(report))
if a.execute:
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2)
        f.write('\n')
