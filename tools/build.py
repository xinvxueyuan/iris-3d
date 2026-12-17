"""Isolated V6 build. Requires Python 3.11+, git and Blender with NumPy."""
from pathlib import Path
import argparse
import subprocess
import hashlib
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "b0ba6ae12fcf4e827f679f2a858875f0a0a4905a"
WHEEL = "41b3b92943c7bed291f448e9c7fad4b577c8c2eae30fcfe5a74edf8818493aa6"
cli = argparse.ArgumentParser()
cli.add_argument("--blender",default="blender")
cli.add_argument("--mmd",type=Path,help="optional existing checkout of blender_mmd_tools")
args = cli.parse_args()
root = ROOT / "build"
root.mkdir(exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix="v6-",dir=root))
work = stage / "work"
work.mkdir()
print(f"Build directory: {stage}",flush=True)
def run(*cmd):
    subprocess.run(cmd, cwd=stage, check=True)

def blender(script, *inputs):
    run(args.blender,"-b","--factory-startup",*inputs,"--python-exit-code","1","-P",ROOT/"pipeline"/script)

repo = work/"mmd"
if args.mmd:
    run("git","clone","--no-local","--no-checkout",args.mmd.resolve(),repo)
else:
    run("git","init",repo)
    run("git","-C",repo,"fetch","--depth=1","https://github.com/MMD-Blender/blender_mmd_tools.git",COMMIT)
run("git","-C",repo,"checkout","--detach",COMMIT)
wheel = next((repo/"mmd_tools/wheels").glob("opencc*.whl"))
if hashlib.sha256(wheel.read_bytes()).hexdigest()!=WHEEL:
    raise RuntimeError("OpenCC wheel SHA-256 mismatch")
with zipfile.ZipFile(wheel) as z:
    z.extractall(work/"deps")
blender("geometry.py", ROOT/"source/Iris-V4.blend")
for script in ("export6.py","stat6.py","general6.py","checkgen.py","mmdproject.py","sim6.py"):
    blender(script)
dest=stage/"outputs/Iris-V6"
for name in ("Compare.png","MMD/README.txt","Universal/README.txt"):
    shutil.copyfile(ROOT/"assets/V6"/name,dest/name)
blender("pack6.py")
print(f"Built and checked: {stage/'outputs'}")
