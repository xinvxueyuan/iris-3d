"""Fetch and verify the pinned CC0 MakeHuman reference mesh."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import urllib.request

p=argparse.ArgumentParser()
p.add_argument('--output',type=Path,required=True)
p.add_argument('--execute',action='store_true')
a=p.parse_args()
root=Path(__file__).resolve().parents[1]
record=json.loads((root/'source/makehuman-reference.json').read_text(encoding='utf-8'))
if a.output.exists():raise SystemExit('Output already exists')
if not a.execute:
    print('Preview only:',record['commit'],record['sha256']);raise SystemExit(0)
url=('https://api.github.com/repos/makehumancommunity/makehuman/contents/'
     +record['asset']+'?ref='+record['commit'])
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Iris-reference','Accept':'application/vnd.github+json'})
    with urllib.request.urlopen(req,timeout=90) as r:return json.load(r)
meta=get(url)
blob=get('https://api.github.com/repos/makehumancommunity/makehuman/git/blobs/'+meta['sha'])
data=base64.b64decode(blob['content'])
if hashlib.sha256(data).hexdigest()!=record['sha256']:raise SystemExit('Reference checksum mismatch')
a.output.parent.mkdir(parents=True,exist_ok=True)
with a.output.open('xb') as f:f.write(data)
print('Verified',len(data),'bytes')
