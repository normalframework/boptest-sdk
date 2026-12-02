from __future__ import print_function
import hashlib
import json
import os
import platform
import time
from pymodelica import compile_fmu

os.chdir('/audit')
started = time.time()
fmu = compile_fmu('CompilerSmoke', ['CompilerSmoke.mo'], target='cs', version='2.0')
with open(fmu, 'rb') as stream:
    digest = hashlib.sha256(stream.read()).hexdigest()
result = {'model': 'CompilerSmoke', 'compiler': 'JModelica from upstream BOPTEST testing base',
          'python': platform.python_version(), 'elapsed_s': time.time()-started,
          'fmu': fmu, 'fmu_sha256': digest, 'fmi_version': '2.0', 'target': 'cs'}
with open('compile-smoke.json', 'w') as stream:
    json.dump(result, stream, indent=2)
print(json.dumps(result))
