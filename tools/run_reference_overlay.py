"""Run character-3d's reference-overlay routine for a pixel-registered review."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import shutil

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--guide',type=Path,required=True)
parser.add_argument('--image',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--samples',type=Path)
args=parser.parse_args()
source=root.parent.parent/'work'/'character-3d-reference_overlay.py'
if not source.is_file():raise SystemExit(f'character-3d reference overlay helper missing: {source}')
spec=importlib.util.spec_from_file_location('character3d_reference_overlay',str(source))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
guide=args.guide.resolve();image=args.image.resolve();output=args.out.resolve()
if not guide.is_file() or not image.is_file():raise SystemExit('Guide or saved model render is missing.')
if output.exists():raise SystemExit(f'Refusing to overwrite overlay: {output}')
class Options:pass
options=Options();options.guide=guide.name;options.samples=args.samples.name if args.samples else None;options.out=output.name
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
ffmpeg=shutil.which('ffmpeg')
if not ffmpeg:raise SystemExit('FFmpeg is required by the selected character-3d overlay helper.')
result=module.overlay(guide.parent,options,image,ffmpeg,digest)
(output.parent/(output.stem+'-report.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
