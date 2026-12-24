"""Isolated V9 build. Requires Python 3.11+, git and Blender with NumPy."""
from pathlib import Path
import argparse
import os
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
cli.add_argument("--preview",action="store_true",help="render and encode the VMD preview with ffmpeg")
args = cli.parse_args()
if args.preview:
    os.environ["IRIS_FRAMES"]="1"
root = ROOT / "build"
root.mkdir(exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix="v9-",dir=root))
work = stage / "work"
work.mkdir()
print(f"Build directory: {stage}",flush=True)
def run(*cmd):
    subprocess.run(cmd, cwd=stage, check=True)

def blender(script, *inputs, motion=None):
    tail = ["--", motion] if motion else []
    run(args.blender,"-b","--factory-startup",*inputs,"--python-exit-code","1","-P",ROOT/"pipeline"/script,*tail)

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
for script in ("export_mmd.py","validate_mmd.py","export_universal.py","toon.py","checkgen.py","mmdproject.py"):
    blender(script)
for motion in ("Check","Reach"):
    for script in ("motion_check.py","bake_motion.py","test_motion.py"):
        blender(script, motion=motion)
blender("studio_motion.py")
dest=stage/"outputs/Iris-V9"
for name in ("MMD/README.txt","Universal/README.txt"):
    shutil.copyfile(ROOT/"assets/V9"/name,dest/name)
if args.preview:
    for name,pattern in (("Check","v9"),("Reach","portable"),("Toon","toon")):
        run("ffmpeg","-v","error","-framerate","10","-i",f"work/frames/{pattern}-%03d.png",
        "-c:v","libx264","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",dest/(name+".mp4"))
blender("pack.py")
print(f"Built and checked: {stage/'outputs'}")
