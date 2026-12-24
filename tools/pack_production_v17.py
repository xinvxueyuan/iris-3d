from pathlib import Path
from hashlib import file_digest
import zipfile,hashlib
out=Path('outputs')
src=out/'iris-3d/build/production-v17'
files=[src/'Iris-Production.blend',src/'Iris-Production.glb',src/'quality-report.json']
archive=out/'Iris-Production-V17.zip'; rows=[]
def digest(p):
 with p.open('rb') as f:return file_digest(f,'sha256').hexdigest()
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
 for p in files:
  z.write(p,p.name);rows.append(digest(p)+'  '+p.name)
 z.writestr('SHA256SUMS','\n'.join(rows)+'\n')
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 for row in z.read('SHA256SUMS').decode().splitlines():
  h,n=row.split('  ',1);assert hashlib.sha256(z.read(n)).hexdigest()==h
h=digest(archive);(out/'Iris-Production-V17-SHA256').write_text(h+'  '+archive.name+'\n',encoding='ascii')
print(h,archive.stat().st_size)
