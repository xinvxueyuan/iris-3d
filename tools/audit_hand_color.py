"""Measure hand color changes at the recorded visible-surface UV samples."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('baseline', 'candidate', 'samples', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not all(p.is_file() for p in (args.baseline, args.candidate, args.samples)) or args.output.exists():
    raise SystemExit('Missing input or output already exists')
with Image.open(args.baseline) as image:
    a = np.asarray(image.convert('RGB'), np.float64)
with Image.open(args.candidate) as image:
    b = np.asarray(image.convert('RGB'), np.float64)
if a.shape != b.shape:
    raise SystemExit('Texture dimensions differ')
samples = json.loads(args.samples.read_text(encoding='utf-8'))
uv = np.array([s['uv'] for s in samples]); x = abs(np.array([s['position'][0] for s in samples]))
h, w = a.shape[:2]
ix = np.clip((uv[:,0]*w).astype(int), 0, w-1); iy = np.clip((uv[:,1]*h).astype(int), 0, h-1)
old, new = a[iy, ix], b[iy, ix]
report = {'samples': len(samples), 'regions': {}, 'dark_candidate_pixels': int((b.mean(2) < 100).sum()),
          'limitations': 'One camera view and nearest texel sampling. UV overlaps can affect other views.'}
for name, mask in [('wrist', x < .48), ('palm', (x >= .48) & (x < .54)), ('fingers', x >= .54)]:
    if not mask.any():
        continue
    r0 = old[mask, 0] - old[mask, 1]; r1 = new[mask, 0] - new[mask, 1]
    report['regions'][name] = {'samples': int(mask.sum()),
        'red_green_p50_p95_before': np.quantile(r0, [.5,.95]).tolist(),
        'red_green_p50_p95_after': np.quantile(r1, [.5,.95]).tolist(),
        'rgb_mae': float(abs(new[mask]-old[mask]).mean())}
with args.candidate.open('rb') as stream:
    report['candidate_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
print('HAND_COLOR_AUDIT', json.dumps(report))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
