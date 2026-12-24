from pathlib import Path
import hashlib, zipfile
root=Path('outputs/Iris-V9')
def sha(path):
 with path.open('rb') as f:
  return hashlib.file_digest(f,'sha256').hexdigest()
archives=[]
for group,extra in [('Universal',['Universal-A','Neck','Back','Grin','Half_lids','Frown','Portable-Motion','Portable-Reach','Toon-A','Toon-Face','Toon-Wink','Toon-Reach','Toon-Detail']),('MMD',['MMD-A','Motion','Reach'])]:
 path=root.parent/('Iris-'+group+'-V9.zip')
 entries=[]
 with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  files=[(f,f.relative_to(root).as_posix()) for f in sorted((root/group).rglob('*')) if f.is_file() and not f.name.endswith('.blend1')]
  files.extend((root/(name+'.png'),group+'/Preview/'+name+'.png') for name in extra)
  for f,name in files:
   z.write(f,name)
   entries.append(sha(f)+'  '+name)
  for movie in (['Check.mp4','Reach.mp4','Toon.mp4'] if group=='Universal' else ['Check.mp4','Reach.mp4']):
   if (root/movie).is_file():
    dest=group+'/Preview/'+movie
    z.write(root/movie,dest)
    entries.append(sha(root/movie)+'  '+dest)
  z.writestr('SHA256SUMS','\n'.join(entries)+'\n')
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  for line in z.read('SHA256SUMS').decode().splitlines():
   digest,name=line.split('  ',1)
   assert hashlib.sha256(z.read(name)).hexdigest()==digest
 archives.append(sha(path)+'  '+path.name)
 print(path,path.stat().st_size)
(root.parent/'Iris-V9-SHA256SUMS').write_text('\n'.join(archives)+'\n',encoding='ascii',newline='\n')
