"""Build a local VRM and reference images from the V9 universal project."""
from pathlib import Path
import argparse
import hashlib
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
cli = argparse.ArgumentParser()
cli.add_argument('--blender', default='blender')
cli.add_argument('--author', default='@XinVxueYuan')
cli.add_argument('--addon', type=Path, required=True, help='VRM_Addon_for_Blender-4_10_6.zip')
args = cli.parse_args()
digest = 'feccbf309dcd193cb86f9b9042378718b9d00f90d694356aebc1405371aefa75'
if hashlib.sha256(args.addon.read_bytes()).hexdigest() != digest:
    cli.error('VRM add-on SHA-256 mismatch')
(root/'build').mkdir(exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix='avatar-', dir=root/'build'))
print('Avatar staging:', stage, flush=True)
with zipfile.ZipFile(args.addon) as archive:
    archive.extractall(stage/'work/vrm-addon')

def run(*cmd):
    subprocess.run(cmd, cwd=stage, check=True)

def blender(name):
    run(args.blender, '-b', '--factory-startup', '--python-exit-code', '1',
        '-P', root/'pipeline'/name)

blender('avatar_pose.py')
blender('avatar_views.py')
run('python', root/'pipeline/vrm.py', '--author', args.author)
blender('vrm_check.py')
run('node', root/'viewer/build.cjs', stage/'outputs/Iris-V10')
print('VRM and viewer:', stage/'outputs/Iris-V10')
