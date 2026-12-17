from pathlib import Path
import zipfile
root=Path('outputs/Iris-V6')
for group,extra in [('Universal',['Universal-A','Neck','Compare']),('MMD',['MMD-A','Motion','Compare'])]:
 path=root.parent/('Iris-'+group+'-V6.zip')
 with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for f in (root/group).rglob('*'):
   if f.is_file():z.write(f,f.relative_to(root))
  for name in extra:z.write(root/(name+'.png'),group+'/Preview/'+name+'.png')
 with zipfile.ZipFile(path) as z:assert z.testzip() is None
 print(path,path.stat().st_size)
