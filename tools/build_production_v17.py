from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1]
out=root/'build'/'production-v17'
if out.exists():raise SystemExit(f'Output already exists: {out}')
source=root/'assets/V14/Core/Iris-UltraDetail.blend'
cmd=['blender','-b','--factory-startup',str(source),'--python-exit-code','1','-P',str(root/'pipeline/production_surface_v17.py'),'--','--source',str(source),'--textures',str(root/'assets/V15/Textures'),'--output',str(out)]
print('Building into',out,flush=True)
subprocess.run(cmd,cwd=root.parent,check=True)
print('Complete:',out/'Iris-Production.glb')
