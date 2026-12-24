"""Plot the material IDs sampled by inspect_crown_layers.py."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageColor

parser = argparse.ArgumentParser()
parser.add_argument('--input', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
data = json.loads(args.input.read_text(encoding='utf-8'))
if args.output.exists():
    raise SystemExit(f'Refusing to overwrite {args.output}')
if not args.execute:
    print(f'Preview only: plot {args.input} into {args.output}. Pass --execute to create it.')
    raise SystemExit(0)
colors = {'Hair_2': '#548de0', 'Hair_3': '#e6a34e', 'Hair_4': '#63b88a',
          'Hair_7': '#b48ce2', 'Complexion_0': '#e57683',
          'Flowers_3': '#d4cf58', 'Ribbon_3': '#3559a0', None: '#20252c'}
grid = data['grid']
image = Image.new('RGB', (760, 390), '#20252c')
pixels = Image.new('RGB', (len(grid[0]), len(grid)))
pixels.putdata([ImageColor.getrgb(colors.get(mat, '#cccccc')) for row in grid for mat in row])
image.paste(pixels.resize((480, 320), Image.Resampling.NEAREST), (12, 40))
draw = ImageDraw.Draw(image)
draw.text((12, 12), 'Side view: visible PMX materials', fill='white')
for n, (name, color) in enumerate((k, v) for k, v in colors.items() if k):
    y = 48 + n * 31
    draw.rectangle((510, y, 528, y + 18), fill=color)
    draw.text((538, y + 3), name, fill='white')
draw.text((12, 365), 'Horizontal: PMX depth    Vertical: height', fill='white')
image.save(args.output)
