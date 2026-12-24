"""VRM 1.0 avatar export for the neutral Iris T-pose."""
from pathlib import Path
import argparse, json
from glb_io import read_glb, write_glb

cli=argparse.ArgumentParser()
cli.add_argument('--author',required=True)
author=cli.parse_args().author.strip()
assert author
base=Path('outputs/Iris-V11/VRM').resolve()
doc,blob=read_glb(base/'Iris-T.glb')
nodes=doc['nodes']
idx={node['name']:i for i,node in enumerate(nodes)}
for node in nodes:
    if 'scale' in node:
        assert max(abs(v-1) for v in node['scale'])<1e-5
        del node['scale']

human={}
def assign(slot,name):
    human[slot]={'node':idx[name]}
for name in ('Hips','Spine','Chest','Neck','Head'):
    assign(name.lower(),name)
for side,suffix in [('left','.L'),('right','.R')]:
    for name in ('Eye','Shoulder','UpperArm','LowerArm','Hand','UpperLeg','LowerLeg','Foot','Toes'):
        assign(side+name,name+suffix)
    for digit in ('Thumb','Index','Middle','Ring','Little'):
        segments=('Metacarpal','Proximal','Distal') if digit=='Thumb' else ('Proximal','Intermediate','Distal')
        for j,segment in enumerate(segments,1):
            assign(side+digit+segment,digit+str(j)+suffix)
assert len(human)==53
face=idx['Expressions']
targets=doc['meshes'][nodes[face]['mesh']]['extras']['targetNames']
assert len(targets)==22
def expression(**binds):
    return {'morphTargetBinds':[dict(node=face,index=targets.index(key),weight=value) for key,value in binds.items()]}
preset={
 'neutral':{},'happy':expression(Grin=.79,Brow_up=.17),
 'sad':expression(Concern=.9,Frown=.87,Half_lids=.23),
 'angry':expression(Brow_down=1,Frown=.74,Half_lids=.16),
 'relaxed':expression(Soft_smile=.79),'surprised':expression(Brow_up=1,O=.89),
 'aa':expression(A=1),'ih':expression(I=1),'ou':expression(U=1),
 'ee':expression(E=1),'oh':expression(O=1),
 'blink':expression(Blink=1),'blinkLeft':expression(Wink_L=1),'blinkRight':expression(Wink_R=1),
 'lookLeft':expression(Look_right=1),'lookRight':expression(Look_left=1),
 'lookUp':expression(Look_up=1),'lookDown':expression(Look_down=1)}
for key in ('happy','sad','angry','surprised'):
    preset[key]['overrideMouth']='blend'
for key in ('sad','angry','relaxed'):
    preset[key]['overrideBlink']='blend'
custom={key:expression(**{key:1}) for key in ['Smile','Purse','Half_lids','Happy','Brow_up','Brow_down','Concern']}
custom['HappyEyes']=custom.pop('Happy')
thumb=Path('outputs/Iris-V11/Toon-Face.png')
if not thumb.exists():thumb=Path(__file__).resolve().parents[1]/'assets/V11/Toon-Face.png'
img=thumb.read_bytes()
doc['bufferViews'].append(dict(buffer=0,byteOffset=len(blob),byteLength=len(img)))
doc['images'].append(dict(name='Portrait',mimeType='image/png',bufferView=len(doc['bufferViews'])-1))
blob.extend(img)
blob.extend(b'\0'*(-len(blob)%4))
doc['buffers'][0]['byteLength']=len(blob)
meta=dict(name='Iris',version='11.0',authors=[author],thumbnailImage=len(doc['images'])-1,
          licenseUrl='https://vrm.dev/licenses/1.0/',avatarPermission='onlyAuthor',
          creditNotation='required',commercialUsage='personalNonProfit',allowRedistribution=False,
          modification='prohibited',allowExcessivelyViolentUsage=False,allowExcessivelySexualUsage=False,
          allowPoliticalOrReligiousUsage=False,allowAntisocialOrHateUsage=False)
first=[{'node':i,'type':'thirdPersonOnly' if n['name'] in ('Expressions','Hair','Ornaments') else 'both'}
       for i,n in enumerate(nodes) if 'mesh' in n]
look={'type':'expression','offsetFromHeadBone':[0,.064,.078]}
for name in ('HorizontalInner','HorizontalOuter','VerticalDown','VerticalUp'):
    look['rangeMap'+name]=dict(inputMaxValue=38 if 'Horizontal' in name else 25,outputScale=.92)
vrm=dict(specVersion='1.0',meta=meta,humanoid=dict(humanBones=human),firstPerson=dict(meshAnnotations=first),
         lookAt=look,expressions=dict(preset=preset,custom=custom))

for mat in doc['materials']:
    kind=mat['name'].split('_')[0]
    hair=kind=='Hair'
    facepart=kind in ['Iris','Complexion','Face','Eyes','Mouth','Skin']
    shade=[.89,.70,.72] if facepart else ([.54,.51,.72] if hair else [.47,.48,.72])
    pbr=mat['pbrMetallicRoughness']
    shade_tex={'index':pbr['baseColorTexture']['index']}
    toon=dict(specVersion='1.0',shadeColorFactor=shade,shadeMultiplyTexture=shade_tex,
              shadingShiftFactor=-.14 if facepart else -.04,shadingToonyFactor=.67 if facepart else .86,
              giEqualizationFactor=.85,outlineWidthMode='none')
    if kind in ['Blouse','Hair','Sleeves','Skirt','Tights','Shoes'] and mat.get('alphaMode')!='BLEND':
        toon.update(outlineWidthMode='worldCoordinates',outlineWidthFactor=.00052 if hair else .00072,
                    outlineColorFactor=[.28,.235,.41],outlineLightingMixFactor=.33)
    if hair:
        toon.update(parametricRimColorFactor=[.125,.11,.14],parametricRimFresnelPowerFactor=2.6)
    if mat.get('alphaMode')=='BLEND':
        toon.update(transparentWithZWrite=False,renderQueueOffsetNumber=0)
    mat['extensions']={'VRMC_materials_mtoon':toon}

colliders=[]
def collider(bone,radius):
    colliders.append(dict(node=idx[bone],shape={'sphere':dict(offset=[0,0,0],radius=radius)}))
collider('Head',.091)
collider('Chest',.109)
collider('Spine',.094)
for side in ('.L','.R'):
    collider('UpperLeg'+side,.066)
    collider('LowerLeg'+side,.044)
    collider('UpperArm'+side,.043)
groups=[dict(name='Torso',colliders=[0,1,2,5,8]),dict(name='Thighs',colliders=[3,4,6,7])]
springs=[]
def chain(name,bones,group,stiffness,power,radius,drag):
    joints=[dict(node=idx[b],hitRadius=radius,stiffness=stiffness,gravityPower=power,
                 gravityDir=[0,-1,0],dragForce=drag) for b in bones]
    springs.append(dict(name=name,joints=joints,colliderGroups=[group],center=idx['Hips']))
for side in ('.L','.R'):
    chain('Hair'+side,['Locks'+str(i)+side for i in (1,2,3)]+['Locks3'+side+'_tip'],0,1.45,.15,.037,.68)
for i in range(12):
    name='Pleat'+str(i)
    chain(name,[name,name+'_tip'],1,2.85,.07,.026,.79)
spring=dict(specVersion='1.0',colliders=colliders,colliderGroups=groups,springs=springs)
doc['extensionsUsed']=['VRMC_vrm','VRMC_springBone','VRMC_materials_mtoon']
doc.pop('extensionsRequired',None)
doc['extensions']={'VRMC_vrm':vrm,'VRMC_springBone':spring}
write_glb(base/'Iris.vrm',doc,blob)
print('VRM',len(human),len(preset),len(custom),len(doc['materials']),len(springs),len(colliders))
