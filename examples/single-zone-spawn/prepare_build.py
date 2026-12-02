"""Download and verify pinned sources only when rebuilding the local compiler image."""
from pathlib import Path
import hashlib
import json
import shutil
import urllib.request

root=Path(__file__).resolve().parent
sources=json.loads((root/'provenance.json').read_text())['archives']
for name,entry in sources.items():
    path=root/name
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if path.exists() and digest(path)==entry['sha256']:
        continue
    temp=root/(name+'.download')
    with urllib.request.urlopen(entry['url'],timeout=120) as response,temp.open('wb') as stream:
        shutil.copyfileobj(response,stream)
    if digest(temp)!=entry['sha256']:
        raise RuntimeError('Source archive hash mismatch: '+name)
    temp.replace(path)
print('All compiler source archives verified')
