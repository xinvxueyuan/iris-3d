"""Build V19 semantic PBR materials from the versioned V18 universal asset."""
from pathlib import Path
import argparse,subprocess
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--blender',default='blender');args=parser.parse_args()
source=root/'assets'/'V18'/'Core'/'Iris-Crown-V18.blend'
textures=root/'assets'/'V15'/'Textures'
output=root/'build'/'production-v19'
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
if not source.is_file() or not textures.is_dir():raise SystemExit('Versioned V18 source or V15 textures are missing.')
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
                '-P',str(root/'pipeline'/'production_surface_v19.py'),'--',
                '--source',str(source),'--textures',str(textures),'--output',str(output)],
               cwd=root.parent,check=True)
print('V19 PBR candidate:',output)
