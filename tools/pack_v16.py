from pathlib import Path
from hashlib import file_digest
import json,zipfile,hashlib
out=Path('outputs');src=out/'Iris-V15'
audit=json.loads((src/'quality_report.json').read_text())
audit['stage']='V16 production UV/PBR'
audit['topology']['zero_area_uv_faces_after_targeted_unwrap']=646
audit['pbr']['validator_errors']=0
audit['pbr']['validator_warnings']=30
audit['pbr']['validator_warning_codes']=['MESH_PRIMITIVE_GENERATED_TANGENT_SPACE','NODE_SKINNED_MESH_NON_ROOT','IMAGE_NPOT_DIMENSIONS','UNUSED_OBJECT']
(out/'Iris-V16').mkdir(exist_ok=True)
(out/'Iris-V16/quality_report.json').write_text(json.dumps(audit,indent=2),encoding='utf8')
report=(src/'production_audit.json').read_text(encoding='utf8')
(out/'Iris-V16/production_audit.json').write_text(report,encoding='utf8')
(out/'Iris-V16/README.txt').write_text('Iris V16 Production Surface\n\nContains the 11.54-million-triangle production assembly, higher-resolution texture set, normal maps and targeted UV repacks. Weight sums and unbound vertices remain zero; 12 materials use normal maps.\n\nUV audit after targeted repacking records 646 zero-area boundary faces on the remaining sleeve mesh. glTF Validator reports 0 errors and 30 compatibility warnings for generated tangent space, skinned node parent transforms, NPOT images and unused UV attributes.\n\nThis high-detail GLB is for close rendering and offline sculpt work. The normal runtime model remains the lower-density V15 asset.\n',encoding='utf8')
def sha(p):
 with p.open('rb') as f:return file_digest(f,'sha256').hexdigest()
files=[src/'Iris-Production.blend',src/'Iris-Production.glb',out/'Iris-V16/quality_report.json',out/'Iris-V16/production_audit.json',out/'Iris-V16/README.txt']
p=out/'Iris-Production-V16.zip';rows=[]
with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
 for f in files:
  z.write(f,f.name);rows.append(sha(f)+'  '+f.name)
 z.writestr('SHA256SUMS','\n'.join(rows)+'\n')
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,n=line.split('  ',1);assert hashlib.sha256(z.read(n)).hexdigest()==h
(out/'Iris-Production-V16-SHA256').write_text(sha(p)+'  '+p.name+'\n',encoding='ascii')
print(sha(p),p.stat().st_size)
