"""Package the V40 independent-body candidate and synchronized PMX modules."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from pipeline.png_metadata import strip_png_text

parser = argparse.ArgumentParser()
parser.add_argument('--parser',type=Path,required=True)
parser.add_argument('--execute',action='store_true')
args = parser.parse_args()
build = root/'build'; out = root/'assets/V40'
body = build/'v40-body-wide-weights/body.npz'
core = build/'v40-wide-core/Iris-Production-V40.blend'
mmd = build/'v40-wide-mmd'; modules = build/'v40-pmx-modules'
required = [args.parser,body,core,build/'v40-wide-core.glb',
    build/'v40-wide-core/report.json',build/'v40-body-rigged/report.json',
    build/'v40-body-rigged-profile/report.json',build/'v40-body-rigged-shell/report.json',
    build/'v40-body-wide-weights/report.json',build/'v40-core-parity-corrected.log',
    build/'v40-wide-strain.json',build/'v40-wide-moderate.json',
    build/'v40-wide-glb-validation.json',modules/'report.json']
required += [mmd/k/'Iris-V40.pmx' for k in ('standard','physics')]
required += [modules/k/f'Iris-{k}-V40.pmx' for k in ('body','outfit','accessories')]
required += [build/f'v40-wide-{n}.glb' for n in ('Check','Reach')]
required += [build/f'v40-wide-{n}-validation.json' for n in ('Check','Reach')]
required += [build/f'v40-wide-motion-{n}.json' for n in ('Check','Reach')]
required += [build/f'v40-pose-review/{n}.png' for n in ('reach','step','crouch')]
required += [build/f'v40-final-fit-review/{mode}-{view}.png'
             for mode in ('body','dressed') for view in ('front','quarter','rear')]
if out.exists() or not all(p.is_file() for p in required):
    raise SystemExit('Missing input or output already exists')
if not args.execute:
    print('Preview only: create',out,'from',len(required),'inputs'); raise SystemExit(0)
def write_json(path,data):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(data,stream,indent=2,ensure_ascii=False); stream.write('\n')
def run_report(command,prefix):
    result = subprocess.run(command,cwd=root,capture_output=True,text=True,encoding='utf-8',check=True)
    line = next(line for line in result.stdout.splitlines() if line.startswith(prefix+' '))
    return json.loads(line[len(prefix)+1:])
def manifest(folder):
    rows = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file()):
        with path.open('rb') as stream: digest = hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {path.relative_to(folder).as_posix()}')
    with (folder/'SHA256SUMS').open('x',encoding='ascii') as stream: stream.write('\n'.join(rows)+'\n')
def read_log(path,prefix):
    raw = path.read_bytes()
    text = raw.decode('utf-16') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('utf-8-sig')
    return json.loads(next(s[len(prefix)+1:] for s in text.splitlines() if s.startswith(prefix+' ')))
def preview(source,dest):
    with dest.open('xb') as stream: stream.write(strip_png_text(source.read_bytes()))

out.mkdir(); dest = out/'Core'; dest.mkdir()
shutil.copy2(core,dest/'Iris-Body-Candidate-V40.blend')
shutil.copy2(build/'v40-wide-core.glb',dest/'Iris-Body-Candidate-V40.glb')
shutil.copy2(body,dest/'body-source.npz')
for source,name in [(build/'v40-body-rigged/report.json','body-topology.json'),
    (build/'v40-body-rigged-profile/report.json','body-profile.json'),
    (build/'v40-body-rigged-shell/report.json','leg-shell-fit.json'),
    (build/'v40-body-wide-weights/report.json','weight-profile.json'),
    (build/'v40-wide-strain.json','joint-strain-stress.json'),
    (build/'v40-wide-moderate.json','joint-strain-moderate.json'),
    (build/'v40-wide-glb-validation.json','gltf-validation.json')]:
    shutil.copy2(source,dest/name)
write_json(dest/'existing-surface-parity.json',
           read_log(build/'v40-core-parity-corrected.log','CORE_SURFACE_PARITY'))
clips = dest/'motion'; clips.mkdir()
for name in ('Check','Reach'):
    shutil.copy2(build/f'v40-wide-{name}.glb',clips/f'Iris-{name}.glb')
    shutil.copy2(build/f'v40-wide-{name}-validation.json',clips/f'{name}-gltf-validation.json')
for name,path in [('static',build/'v40-wide-core.glb')]+[(n,build/f'v40-wide-{n}.glb') for n in ('Check','Reach')]:
    write_json(dest/f'{name}-body-glb-audit.json',run_report(
        [sys.executable,'tools/audit_body_glb.py','--source',str(path)],'GLB_BODY_AUDIT'))
preview_dir = dest/'preview'; preview_dir.mkdir()
for mode in ('body','dressed'):
    for view in ('front','quarter','rear'):
        preview(build/f'v40-final-fit-review/{mode}-{view}.png',preview_dir/f'{mode}-{view}.png')
for name in ('reach','step','crouch'):
    preview(build/f'v40-pose-review/{name}.png',preview_dir/f'{name}.png')
shutil.copy2(build/'v40-final-fit-review/fit-report.json',dest/'rest-fit-report.json')
(dest/'README.txt').write_text('V40 body candidate. The independent body is a fitted, inferred '
    'surface with four-influence weights and two UV layers. Rest-pose clothing intersections '
    'remain. Neck and wrist boundaries overlap the existing skin modules. Review before production use.\n',
    encoding='utf-8')

dest = out/'MMD'; dest.mkdir()
for kind in ('standard','physics'):
    shutil.copytree(mmd/kind,dest/kind)
    write_json(dest/f'{kind}-body-audit.json',run_report([sys.executable,'tools/audit_pmx_body.py',
        '--baseline',str(root/f'assets/V39/MMD/{kind}/Iris-V39.pmx'),
        '--candidate',str(dest/kind/'Iris-V40.pmx'),'--parser',str(args.parser.resolve()),
        '--body',str(body),'--mapping',str(mmd/'body-source-map.json'),
        '--bone-map',str(root/'source/core-bone-map.json')],'PMX_BODY_AUDIT'))
shutil.copy2(mmd/'body-source-map.json',dest)
shutil.copy2(mmd/'report.json',dest/'body-plan.json')
for name in ('Check','Reach'):
    shutil.copy2(root/f'assets/V39/MMD/{name}.vmd',dest/f'{name}.vmd')
    data = json.loads((build/f'v40-wide-motion-{name}.json').read_text(encoding='utf-8-sig'))
    data['model'] = 'physics/Iris-V40.pmx'; data['motion'] = f'{name}.vmd'
    write_json(dest/f'{name}-motion-audit.json',data)
for kind in ('body','outfit','accessories'):
    shutil.copytree(modules/kind,dest/'modules'/kind)
shutil.copy2(modules/'report.json',dest/'modules/report.json')
write_json(dest/'modules/audit.json',run_report([sys.executable,'tools/audit_pmx_modules.py',
    '--source',str(dest/'standard/Iris-V40.pmx'),'--modules',str(dest/'modules'),
    '--parser',str(args.parser.resolve())],'PMX_MODULE_AUDIT'))
(dest/'README.txt').write_text('The standard and physics PMX files contain the complete model. '
    'The body, outfit and accessories modules use the same skeleton and can be loaded together '
    'with the same VMD. Separate modules are standard models without rigid-body simulation. '
    'Use the complete physics model for the supplied hair and skirt physics. Native MMD playback '
    'has not been verified.\n',encoding='utf-8')
(out/'README.txt').write_text('Iris V40 independent body candidate for Core and MMD. '
    'The body is inferred from the rig and clothing. Review fit and extreme poses before production use. '
    'V39 remains available as the previous MMD baseline.\n',encoding='utf-8')
for folder in (out/'Core',out/'MMD',out): manifest(folder)
print('Created',out)
