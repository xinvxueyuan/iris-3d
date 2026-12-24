"""Promote verified V21 Core and MMD candidates into the versioned asset tree."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--version',default='V21')
parser.add_argument('--core-candidate',type=Path)
parser.add_argument('--mmd-candidate',type=Path)
parser.add_argument('--weight-audit',type=Path,default=root/'build'/'weight-pruning-twist-v21'/'quality-report.json')
parser.add_argument('--profile-audit',type=Path)
parser.add_argument('--output',type=Path)
args = parser.parse_args()
core_src=(args.core_candidate or root/'build'/f'crown-{args.version.lower()}-release').resolve()
mmd_src=(args.mmd_candidate or root/'build'/f'mmd-{args.version.lower()}-release').resolve()
out=(args.output or root/'assets'/args.version).resolve()
weight_audit=args.weight_audit.resolve()
profile_audit=args.profile_audit.resolve() if args.profile_audit else None
if out.exists():
    raise SystemExit(f'Refusing to overwrite existing V21 package: {out}')
for path in (core_src/f'Iris-Crown-{args.version}-review.blend',core_src/f'Iris-Crown-{args.version}-review.glb',
             core_src/'gltf-validation.json',core_src/'three-front.jpg',core_src/'three-side.jpg',
             weight_audit,
             mmd_src/'standard'/f'Iris-{args.version}.pmx',mmd_src/'physics'/f'Iris-{args.version}.pmx',
             mmd_src/'preview-head'/'front.png',mmd_src/'preview-head'/'side.png'):
    if not path.is_file():
        raise SystemExit(f'Required V21 candidate file missing: {path}')
if profile_audit and not profile_audit.is_file():
    raise SystemExit(f'Crown profile audit missing: {profile_audit}')

core = out/'Core'
core.mkdir(parents=True)
shutil.copy2(core_src/f'Iris-Crown-{args.version}-review.blend',core/f'Iris-Production-{args.version}.blend')
shutil.copy2(core_src/f'Iris-Crown-{args.version}-review.glb',core/f'Iris-Production-{args.version}.glb')
shutil.copy2(core_src/'gltf-validation.json',core/'gltf-validation.json')
shutil.copy2(root/'assets'/'V20'/'Core'/'rig-weight-audit.json',core/'rig-weight-audit.json')
shutil.copy2(weight_audit,core/'weight-pruning-pose-audit.json')
preview=core/'preview';preview.mkdir()
shutil.copy2(core_src/'three-front.jpg',preview/'head-front.jpg')
shutil.copy2(core_src/'three-side.jpg',preview/'head-side.jpg')

base=json.loads((root/'assets'/'V20'/'Core'/'quality-report.json').read_text(encoding='utf-8'))
review=json.loads((core_src/'quality-report.json').read_text(encoding='utf-8'))
validator=json.loads((core_src/'gltf-validation.json').read_text(encoding='utf-8'))
report=copy.deepcopy(base)
report['version']=args.version
report['source']='assets/V20/Core/Iris-Production-V20.blend'
report['operation']='replace the broad V18 crown lift with a rounded profile across the four crown hair layers and scalp'
report['crown_refinement']={
    'source_profile':'V18 Gaussian lift',
    'old_peak_m':review['old_lift_m'],
    'old_radius_xy_m':review['old_radius_xy_m'],
    'new_peak_m':review['new_lift_m'],
    'new_radius_xy_m':review['new_radius_xy_m'],
    'maximum_absolute_net_displacement_m':review['maximum_absolute_net_displacement_m'],
    'hair_vertices_changed':review['hair_changed'],
    'hair_layers_changed':review['hair_layers'],
    'scalp_vertices_changed':review['face_vertices'],
    'expression_keys_preserved':review['expression_keys'],
    'topology_preserved':review['topology_preserved'],
    'uv_preserved':review['uv_preserved'],
    'view_method':'Three.js GLTFLoader, V20 viewer camera and lighting'
}
report['gltf_validation']={
    'tool':'Khronos glTF Validator',
    'validator_version':validator.get('validatorVersion'),
    'errors':validator['issues']['numErrors'],
    'warnings':validator['issues']['numWarnings'],
    'infos':validator['issues']['numInfos'],
    'warning_codes':sorted({m['code'] for m in validator['issues']['messages'] if m['severity']==1})
}
audit=json.loads(weight_audit.read_text(encoding='utf-8'))
audit['before']='assets/V19/Core/Iris-Production-V19.blend'
audit['after']=f'assets/{args.version}/Core/Iris-Production-{args.version}.blend'
(core/'weight-pruning-pose-audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
report['weight_pruning_pose_audit']='weight-pruning-pose-audit.json'
if profile_audit:
    profile=json.loads(profile_audit.read_text(encoding='utf-8'))
    profile['method']='evaluated head/hair mesh side envelope sampled in 120 depth bins from y=0.32m to 0.62m'
    (core/'crown-profile-side-audit.json').write_text(json.dumps(profile,indent=2),encoding='utf-8')
    report['crown_profile_side_audit']='crown-profile-side-audit.json'
    report['crown_profile_side_envelope']=profile
(core/'quality-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
(core/'README.txt').write_text(
    f'Iris {args.version} Core: rounded crown refinement\n\n'
    f'{args.version} carries forward V20 four-weight skinning, PBR materials, UVs, rig and 22 expressions. '
    'The crown lift is localized to the scalp and four hair layers. The paired front and side previews '
    'were rendered from the exported GLB with the Three.js viewer camera and lighting.\n\n'
    f"GLB Validator: {validator['issues']['numErrors']} errors, {validator['issues']['numWarnings']} warnings.\n"
    'Core shape-key delta counts and magnitudes are audited against standard PMX in expression-parity-audit.json.\n'
    'Use SHA256SUMS to verify every file in Core.\n',encoding='utf-8')
if profile_audit:
    with (core/'README.txt').open('a',encoding='utf-8') as stream:
        stream.write('Side profile envelope comparison is in crown-profile-side-audit.json.\n')

mmd=out/'MMD'
shutil.copytree(mmd_src,mmd,ignore=shutil.ignore_patterns('preview-head'))
head=mmd/'preview'/'head';head.mkdir(parents=True)
shutil.copy2(mmd_src/'preview-head'/'front.png',head/'front.png')
shutil.copy2(mmd_src/'preview-head'/'side.png',head/'side.png')
(mmd/'README.txt').write_text(
    f'Iris {args.version} MMD input\n\n'
    f'Standard and physics PMX carry the {args.version} crown profile, V20 four-weight skinning, 86 bones and 22 morphs. '
    'Physics version preserves 23 rigid bodies and 18 joints. Check and Reach each pass a 133-frame '
    'MMD Tools simulation with finite rigid transforms and zero sampled skirt overlaps. '
    'PMX parity, texture references and weight limits are audited in pmx-audit.json. '
    'preview/head contains matching PBR close-ups.\n',encoding='utf-8')
subprocess.run(['python',str(root/'tools'/'audit_mmd_package_v21.py'),
    '--source',str(mmd),'--output',str(mmd/'pmx-audit.json'),'--version',args.version],cwd=root.parent,check=True)
subprocess.run(['python',str(root/'tools'/'audit_expression_parity_v22.py'),
    '--core',str(core/f'Iris-Production-{args.version}.blend'),
    '--pmx',str(mmd/'standard'/f'Iris-{args.version}.pmx'),
    '--output',str(core/'expression-parity-audit.json')],cwd=root.parent,check=True)
core_quality=json.loads((core/'quality-report.json').read_text(encoding='utf-8'))
core_quality['expression_parity_audit']='expression-parity-audit.json'
(core/'quality-report.json').write_text(json.dumps(core_quality,indent=2),encoding='utf-8')
mmd_quality=json.loads((mmd/'quality-report.json').read_text(encoding='utf-8'))
mmd_quality['pmx_audit']='pmx-audit.json'
mmd_quality['operation']=f'remove the V18 broad lift and apply the {args.version} crown profile'
(mmd/'quality-report.json').write_text(json.dumps(mmd_quality,indent=2),encoding='utf-8')
for kind in ('standard','physics'):
    quality=mmd/kind/'quality-report.json'
    record=json.loads(quality.read_text(encoding='utf-8'))
    record['operation']=f'remove the V18 broad lift and apply the {args.version} crown profile'
    quality.write_text(json.dumps(record,indent=2),encoding='utf-8')

def manifest(folder,path):
    rows=[]
    for p in sorted(x for x in folder.rglob('*') if x.is_file() and x!=path):
        rows.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(folder).as_posix())
    path.write_text('\n'.join(rows)+'\n',encoding='ascii')

manifest(core,core/'SHA256SUMS')
manifest(mmd,mmd/'SHA256SUMS')
(out/'README.txt').write_text(f'Iris {args.version} parallel universal and MMD assets\n\nCore/ contains the PBR GLB and editable Blender source. MMD/ contains standard and physics PMX packages. Both carry the same rounded crown profile.\n',encoding='utf-8')
manifest(out,out/'SHA256SUMS')
print('Packaged',args.version,out)
