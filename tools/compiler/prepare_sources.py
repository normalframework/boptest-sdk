"""Fetch the exact upstream-pinned IBPSA source; do not download compiler binaries onto Windows."""
import hashlib
from pathlib import Path
import shutil
import urllib.request

ROOT = Path(__file__).resolve().parent
URL = 'https://codeload.github.com/ibpsa/modelica-ibpsa/tar.gz/a8b77f6d2820c52a63cd5964db6db9913a5f669d'
SHA256 = 'c575f06f897407e8b7bdb2ecafc5e9f3378aabae54c6141bf0be38273569512e'
target = ROOT / 'ibpsa.tar.gz'
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
if not target.exists() or digest(target) != SHA256:
    temporary = ROOT / 'ibpsa.download'
    with urllib.request.urlopen(URL, timeout=120) as response, temporary.open('wb') as stream:
        shutil.copyfileobj(response, stream)
    if digest(temporary) != SHA256:
        raise RuntimeError('IBPSA source hash mismatch; source was not accepted')
    temporary.replace(target)
print('Pinned IBPSA source verified:', SHA256)
