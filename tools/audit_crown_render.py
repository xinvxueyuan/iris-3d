"""Measure the upper silhouette in fixed-camera crown review renders."""
import argparse
from pathlib import Path
from PIL import Image

parser=argparse.ArgumentParser()
parser.add_argument('images',type=Path,nargs='+')
args=parser.parse_args()
for path in args.images:
    image=Image.open(path).convert('RGB')
    if image.size != (600,800):
        raise SystemExit(f'Expected 600x800 review image: {path}')
    pixels=image.load()
    top={}
    for x in range(110,490):
        for y in range(270,420):
            r,g,b=pixels[x,y]
            if min(r,g,b)>110 and max(r,g,b)>130:
                top[x]=y
                break
    if not top:
        raise SystemExit(f'No crown pixels in {path}')
    peak=min(top.values())
    widths={str(n):sum(y<=peak+n for y in top.values()) for n in (1,3,5,10)}
    print(path, {'peak_row':peak,'columns_within_px':widths})
