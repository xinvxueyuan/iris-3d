"""Verify a PMX hair-texture revision preserves geometry and physics."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

parser = argparse.ArgumentParser()
for name in ('baseline', 'candidate', 'parser'):
    parser.add_argument('--' + name, type=Path, required=True)
args = parser.parse_args()
if not all(p.is_file() for p in (args.baseline, args.candidate, args.parser)):
    raise SystemExit('Missing input')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
a = pmx.load(str(args.baseline.resolve())); b = pmx.load(str(args.candidate.resolve()))
def encode(value):
    return json.dumps(value, default=vars, sort_keys=True, ensure_ascii=True,
                      separators=(',', ':'), allow_nan=False).encode()
def digest(values):
    h = hashlib.sha256()
    for value in values:
        payload = encode(value)
        h.update(len(payload).to_bytes(8, 'little')); h.update(payload)
    return h.hexdigest()
sections = {}
for name in ('vertices', 'faces', 'bones', 'morphs', 'display', 'rigids', 'joints'):
    left, right = getattr(a, name), getattr(b, name)
    sections[name] = {'count': len(left), 'equal': len(left) == len(right) and digest(left) == digest(right)}
if len(a.materials) != len(b.materials):
    raise SystemExit('Material count changed')
material_equal = True
for x, y in zip(a.materials, b.materials):
    left, right = dict(vars(x)), dict(vars(y))
    if x.name_e == 'Hair_4':
        left.pop('texture'); right.pop('texture')
    material_equal &= encode(left) == encode(right)
hair = next(m for m in b.materials if m.name_e == 'Hair_4')
texture = Path(b.textures[hair.texture].path)
report = {'sections': sections, 'other_material_fields_equal': material_equal,
          'hair_texture_name': texture.name, 'hair_texture_exists': texture.is_file(),
          'texture_count_delta': len(b.textures) - len(a.textures)}
print('PMX_MATERIAL_PARITY', json.dumps(report))
if not all(s['equal'] for s in sections.values()) or not material_equal or not texture.is_file() \
        or texture.name != 'hair-fiber-diffuse.png' or len(b.textures) != len(a.textures) + 1:
    raise SystemExit(1)
