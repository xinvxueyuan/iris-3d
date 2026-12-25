"""Package a compact head candidate and its actual review evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

import numpy as np

p = argparse.ArgumentParser()
for name in ('patch','audit','validation','review','output'):
    p.add_argument('--'+name,type=Path,required=True)
p.add_argument('--execute',action='store_true')
a = p.parse_args()
views = ['quarter-open.png','side-open.png','front-half.png','quarter-closed.png','quarter-wink-gaze.png']
if (not all(x.is_file() for x in (a.patch,a.audit,a.validation))
        or not all((a.review/x).is_file() for x in views) or a.output.exists()):
    raise SystemExit('Invalid paths')
audit = json.loads(a.audit.read_text(encoding='utf-8'))
validation = json.loads(a.validation.read_text(encoding='utf-8'))
with a.patch.open('rb') as stream:
    patch_hash = hashlib.file_digest(stream,'sha256').hexdigest()
if validation['patch_sha256'] != patch_hash:
    raise SystemExit('Validation belongs to a different patch')
if any(s['reversed'] for pose in audit['poses'].values() for s in pose.values()):
    raise SystemExit('Source triangle reversal')
if any(s['reversed'] for s in audit['added']['poses'].values()):
    raise SystemExit('Added triangle reversal')
if validation['glb']['errors'] or validation['glb']['warnings']:
    raise SystemExit('GLB validation failed')
with np.load(a.patch,allow_pickle=False) as data:
    summary = {'source_vertices':len(data['source_positions']),
               'added_vertices':len(data['vertices']),'added_triangles':len(data['triangles']),
               'expressions':len(data['key_names']),
               'iris_texture':list(data['iris_rgb'].shape),'face_texture':list(data['skin_rgb'].shape)}
print('HEAD_PACKAGE',json.dumps(summary))
if a.execute:
    a.output.mkdir(parents=True)
    for src,name in [(a.patch,'head-patch.npz'),(a.audit,'surface-audit.json'),
                     (a.validation,'validation.json'),*((a.review/v,v) for v in views)]:
        with src.open('rb') as inp,(a.output/name).open('xb') as out:
            shutil.copyfileobj(inp,out)
    (a.output/'README.txt').write_text(
        'V71 Iris 头部与眼部实验候选，基于 V68。\n'
        '补丁已包含 V69 头皮修正。请勿再次叠加 V69 或 V70。\n'
        '包含缩短颅顶、延长下脸、唇部体积、眼眶轮廓调整、耳廓、眼白与睫毛曲面、'
        '径向虹膜和面部贴图。保留 22 个表情名称。\n'
        '使用 tools/apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 '
        'apply_eye_patch_pmx.py，传入原始 V68 文件及 head-patch.npz。'
        '默认只检查，--execute 写入新文件。PMX 需要 MMD Tools 的 PMX 解析器，'
        '并在输出目录写入两张贴图；原有贴图仍引用 V68 目录。\n'
        '生成方法见 tools/prototype_lid_grid.py。参考来源见 '
        'source/makehuman-reference.json，原始 OBJ 必须匹配记录的 SHA-256。\n'
        '这是实验候选。眼眶和头侧仍有局部起伏，耳廓接缝及头颈连接需要继续修整。'
        '预览为 Blender 光照，原生 MMD 回放尚未验证。\n',encoding='utf-8')
    rows = []
    for f in sorted(a.output.iterdir()):
        with f.open('rb') as stream:
            digest = hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(f'{digest}  {f.name}')
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii')
