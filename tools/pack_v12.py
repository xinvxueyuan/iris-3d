from pathlib import Path
from hashlib import file_digest
import zipfile,hashlib
out=Path('outputs');src=out/'Iris-V12'
def sha(p):
 with p.open('rb') as f:return file_digest(f,'sha256').hexdigest()
groups={
 'VRM':[src/'VRM'/x for x in ['Iris.vrm','Iris-T.blend','Iris-T.glb','Iris-VRM.blend','README.txt']],
 'MMD':[src/'MMD'/x for x in ['Iris.pmx','Iris_Physics.pmx','Check.vmd','Reach.vmd','Hands.vmd','README.txt','hands.png']],
 'Universal':[src/'Universal'/x for x in ['Iris.blend','Iris.glb','Iris.fbx','README.txt']],
}
rows=[]
for label,files in groups.items():
 p=out/f'Iris-{label}-V12.zip';manifest=[]
 with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for f in files:
   z.write(f,f.name);manifest.append(sha(f)+'  '+f.name)
  z.writestr('SHA256SUMS', '\n'.join(manifest)+'\n')
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  for line in z.read('SHA256SUMS').decode().splitlines():
   h,n=line.split('  ',1);assert hashlib.sha256(z.read(n)).hexdigest()==h
 rows.append(sha(p)+'  '+p.name)
(out/'Iris-V12-SHA256SUMS').write_text('\n'.join(rows)+'\n',encoding='ascii',newline='\n')
print(*rows,sep='\n')
