"""Package a reviewed anatomical head patch into a new version directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import zlib

import numpy as np


def copy_public_png(source, target):
    """Preserve image data and color profiles while dropping render metadata."""
    with source.open('rb') as inp, target.open('xb') as out:
        signature = inp.read(8)
        if signature != b'\x89PNG\r\n\x1a\n':
            raise ValueError('Invalid PNG signature')
        out.write(signature)
        while True:
            header = inp.read(8)
            if len(header) != 8:
                raise ValueError('Truncated PNG')
            length, kind = struct.unpack('>I4s', header)
            data, checksum = inp.read(length), inp.read(4)
            if len(data) != length or len(checksum) != 4:
                raise ValueError('Truncated PNG chunk')
            if struct.unpack('>I', checksum)[0] != zlib.crc32(kind+data):
                raise ValueError('PNG checksum mismatch')
            if kind not in (b'tEXt', b'zTXt', b'iTXt', b'eXIf', b'tIME'):
                out.write(header+data+checksum)
            if kind == b'IEND':
                if inp.read(1):
                    raise ValueError('Unexpected trailing PNG data')
                return

p = argparse.ArgumentParser()
for name in ('patch', 'audit', 'validation', 'review', 'body-review', 'output'):
    p.add_argument('--'+name, type=Path, required=True)
p.add_argument('--version', required=True)
p.add_argument('--execute', action='store_true')
a = p.parse_args()
views = ('quarter-open.png', 'side-open.png', 'front-half.png',
         'quarter-closed.png', 'quarter-wink-gaze.png')
if not a.version.isalnum() or a.output.exists():
    raise SystemExit('Invalid version or output already exists')
if not all(f.is_file() for f in (a.patch, a.audit, a.validation, a.body_review, *(a.review/v for v in views))):
    raise SystemExit('Missing input')
with a.patch.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
audit = json.loads(a.audit.read_text(encoding='utf-8-sig'))
validation = json.loads(a.validation.read_text(encoding='utf-8-sig'))
if audit['patch_sha256'] != digest or validation['patch_sha256'] != digest:
    raise SystemExit('Evidence belongs to a different patch')
if any(s['reversed'] for pose in audit['poses'].values() for s in pose.values()):
    raise SystemExit('Source triangle reversal')
if any(s['reversed'] for s in audit['added']['poses'].values()):
    raise SystemExit('Added triangle reversal')
if validation['glb']['errors'] or validation['glb']['warnings']:
    raise SystemExit('GLB validation failed')
if validation['blender']['verified_expression_drivers'] != 4:
    raise SystemExit('Missing Blender driver verification')
with np.load(a.patch, allow_pickle=False) as data:
    summary = {'vertices': len(data['vertices']), 'triangles': len(data['triangles']),
               'expressions': len(data['key_names'])}
files = [(a.patch, 'head-patch.npz'), (a.audit, 'surface-audit.json'),
         (a.validation, 'validation.json'), (a.body_review, 'body-quarter.png'),
         *((a.review/v, v) for v in views)]
print(json.dumps({'output': str(a.output), 'files': len(files)+2, **summary}))
if a.execute:
    a.output.mkdir(parents=True, exist_ok=False)
    for src, name in files:
        if src.suffix.lower() == '.png':
            copy_public_png(src, a.output/name)
            continue
        with src.open('rb') as inp, (a.output/name).open('xb') as out:
            shutil.copyfileobj(inp, out)
    (a.output/'README.txt').write_text(
        f'{a.version} Iris 解剖头部实验候选，基于 V68。\n'
        '包含独立眼睑环、光头颅形、头颈过渡、眉毛与嘴部调整及 22 个表情。\n'
        '使用 apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 apply_eye_patch_pmx.py。'
        '默认只检查，添加 --execute 写入新文件。PMX 需要 MMD Tools 解析器。\n'
        '参考来源和许可见 source/makehuman-reference.json。'
        '生成器为 tools/build_anatomical_head.py。\n'
        '表面审计检查各表情端点的面法线翻转。实际渲染采用 Blender 光照。'
        '原生 MMD 回放、完整动作与极端表情组合仍需验证。\n',
        encoding='utf-8')
    rows = []
    for file in sorted(a.output.iterdir()):
        with file.open('rb') as stream:
            rows.append(f'{hashlib.file_digest(stream, "sha256").hexdigest()}  {file.name}')
    (a.output/'SHA256SUMS').write_text('\n'.join(rows)+'\n', encoding='ascii')
