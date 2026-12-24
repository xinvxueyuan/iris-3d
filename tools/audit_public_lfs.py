"""Read-only scan of locally available Git LFS objects for sensitive markers."""
import pathlib
import re
import subprocess

def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()
base=pathlib.Path(git('rev-parse','--git-common-dir'))/'lfs'/'objects'
rules={
    'github_token':rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})',
    'aws_access_key':rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'private_key':rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',
    'credential_url':rb'https?://[^\s/:]+:[^\s/@]+@',
    'local_user_path':rb'[A-Za-z]:[/\\]+Users[/\\]+|/(?:home|Users)/',
}
patterns={k:re.compile(v,re.I) for k,v in rules.items()}
for row in git('lfs','ls-files','-l').splitlines():
    oid=row[:64]; name=row.split(' ',2)[2]
    path=base/oid[:2]/oid[2:4]/oid
    if not path.is_file():
        print('MISSING',name); continue
    found=set(); tail=b''
    with path.open('rb') as stream:
        while chunk:=stream.read(1024*1024):
            block=tail+chunk
            found.update(k for k,p in patterns.items() if p.search(block))
            tail=block[-256:]
    if found: print('LFS_MARKERS',name,sorted(found))
