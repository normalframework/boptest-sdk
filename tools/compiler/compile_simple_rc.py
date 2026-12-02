from __future__ import print_function
import hashlib
import json
import os
import time
from parsing import parser

folder = '/audit/simple-rc'
if not os.path.isdir(folder):
    os.makedirs(folder)
os.chdir(folder)
started = time.time()
fmu, kpis = parser.export_fmu('SimpleRC', ['/opt/boptest/parsing/SimpleRC.mo'], tool='JModelica')
with open(fmu,'rb') as stream:
    digest = hashlib.sha256(stream.read()).hexdigest()
result = {'fmu': fmu, 'fmu_sha256': digest, 'kpis': kpis, 'elapsed_s': time.time()-started,
          'model': 'unchanged BOPTEST parsing/SimpleRC.mo', 'compiler': 'JModelica',
          'custom_site_case': False}
with open('compile.json','w') as stream:
    json.dump(result, stream, indent=2)
print(json.dumps(result))
