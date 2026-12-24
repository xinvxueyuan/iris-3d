"""Scan reachable Git text blobs for common secrets and local paths.

Reports paths and rule names only. Git LFS pointer contents are checked as
text; the corresponding large objects require a separate review.
"""
import argparse
import re
import subprocess

parser=argparse.ArgumentParser()
parser.add_argument('--ref',default='HEAD')
args=parser.parse_args()
rules={
    'github_token':rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})',
    'aws_access_key':rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'private_key':rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',
    'credential_url':rb'https?://[^\s/:]+:[^\s/@]+@',
    'windows_user_path':rb'[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s"\x27]+',
    'unix_home_path':rb'/(?:home|Users)/[A-Za-z0-9_.-]+/',
}
patterns={k:re.compile(v,re.I) for k,v in rules.items()}
objects=subprocess.check_output(['git','rev-list','--objects',args.ref]).splitlines()
paths={}
for line in objects:
    oid,_,path=line.partition(b' ')
    paths.setdefault(oid,path.decode('utf-8','replace'))
check=subprocess.run(['git','cat-file','--batch-check=%(objectname) %(objecttype) %(objectsize)'],
    input=b'\n'.join(paths)+b'\n',capture_output=True,check=True).stdout.splitlines()
blobs=[line.split()[0] for line in check if line.split()[1]==b'blob' and int(line.split()[2])<=5_000_000]
proc=subprocess.Popen(['git','cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
findings=[]; scanned=0
for oid in blobs:
    proc.stdin.write(oid+b'\n'); proc.stdin.flush()
    header=proc.stdout.readline().split()
    size=int(header[2]); content=proc.stdout.read(size); proc.stdout.read(1)
    if b'\0' in content[:8192]: continue
    scanned+=1
    matches=[name for name,pattern in patterns.items() if pattern.search(content)]
    if matches: findings.append({'path':paths[oid],'rules':matches})
proc.stdin.close(); proc.wait()
print({'text_blobs_scanned':scanned,'findings':findings})
