"""Build the four-weight V20 Core from versioned V19 assets."""
from pathlib import Path
import argparse,subprocess
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--blender',default='blender');parser.add_argument('--source',type=Path,default=root/'assets'/'V19'/'Core'/'Iris-Production-V19.blend');parser.add_argument('--output',type=Path,default=root/'build'/'production-v20');args=parser.parse_args()
source=args.source.resolve();output=args.output.resolve()
if output.exists():raise SystemExit(f'Refusing to overwrite existing output: {output}')
subprocess.run([args.blender,'-b','--factory-startup','--python-exit-code','1',
                '-P',str(root/'pipeline'/'normalize_weights_v20.py'),'--',
                '--source',str(source),'--output',str(output)],cwd=root.parent,check=True)
print('V20 Core candidate:',output)
