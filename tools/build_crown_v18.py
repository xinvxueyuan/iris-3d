"""Build the reproducible V18 crown refinement from the repository inputs."""
from pathlib import Path
import argparse
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--blender', default='blender')
parser.add_argument('--lift', type=float, default=0.02)
args = parser.parse_args()
v17 = root / 'build' / 'production-v17'
out = root / 'build' / 'production-v18'
if out.exists():
    raise SystemExit(f'Refusing to overwrite existing output: {out}')
if not (v17 / 'Iris-Production.blend').is_file():
    subprocess.run([args.blender, '-b', '--factory-startup', '--python-exit-code', '1',
                    '-P', str(root / 'pipeline' / 'production_surface_v17.py'), '--',
                    '--source', str(root / 'assets' / 'V14' / 'Core' / 'Iris-UltraDetail.blend'),
                    '--textures', str(root / 'assets' / 'V15' / 'Textures'),
                    '--output', str(v17)], cwd=root.parent, check=True)
subprocess.run([args.blender, '-b', '--factory-startup', '--python-exit-code', '1',
                '-P', str(root / 'pipeline' / 'crown_volume_v18.py'), '--',
                '--source', str(v17 / 'Iris-Production.blend'), '--output', str(out),
                '--lift', str(args.lift)], cwd=root.parent, check=True)
print(f'Complete: {out / "Iris-Crown-V18.blend"}')
