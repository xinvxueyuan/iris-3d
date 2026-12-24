"""Compare aligned review renders with RGB error and local luminance SSIM."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
for name in ('baseline-dir', 'candidate-dir', 'output'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--execute', action='store_true')
parser.add_argument('--region', choices=('cloth', 'skin', 'head'), default='cloth')
args = parser.parse_args()
views = (('blouse', 'skirt', 'wide') if args.region == 'cloth' else
         ('front', 'quarter', 'profile', 'rear') if args.region == 'head' else
         ('face', 'neck', 'hand', 'wide'))
if args.output.exists() or not all((folder / f'{view}.png').is_file()
        for folder in (args.baseline_dir, args.candidate_dir) for view in views):
    raise SystemExit('Missing inputs or output already exists')

def box(a, size=7):
    padded = np.pad(a, size // 2, mode='reflect')
    integral = np.pad(padded, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return (integral[size:, size:] - integral[:-size, size:] -
            integral[size:, :-size] + integral[:-size, :-size]) / (size * size)

def read(path):
    with Image.open(path) as image:
        return np.asarray(image.convert('RGB'), np.float64) / 255

report = {'method': 'Aligned RGB MAE and 7x7 box-window luminance SSIM in sRGB',
          'limitations': 'Image similarity measures change, not aesthetic quality. Render noise affects scores.',
          'views': {}}
for view in views:
    a, b = read(args.baseline_dir / f'{view}.png'), read(args.candidate_dir / f'{view}.png')
    if a.shape != b.shape:
        raise SystemExit('Image dimensions differ')
    luma = np.array([.2126, .7152, .0722])
    x, y = a @ luma, b @ luma
    mx, my = box(x), box(y)
    vx, vy, cov = np.maximum(0, box(x*x) - mx*mx), np.maximum(0, box(y*y) - my*my), box(x*y) - mx*my
    ssim = ((2*mx*my + .01**2) * (2*cov + .03**2) /
            ((mx*mx + my*my + .01**2) * (vx + vy + .03**2)))
    report['views'][view] = {'size': list(a.shape[:2][::-1]),
        'rgb_mae_8bit': float(abs(a-b).mean() * 255), 'luminance_ssim': float(ssim.mean()),
        'luminance_highpass_rms_baseline': float(np.sqrt(np.mean((x - mx)**2))),
        'luminance_highpass_rms_candidate': float(np.sqrt(np.mean((y - my)**2)))}
print('RENDER_COMPARISON', json.dumps(report['views']))
if args.execute:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
