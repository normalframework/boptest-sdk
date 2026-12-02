from __future__ import print_function
import json
import math
import os
from pyfmi import load_fmu

os.chdir('/audit')
fmu = load_fmu('CompilerSmoke.fmu')
fmu.initialize(start_time=0, stop_time=3600)
fmu.set('u', 1)
rows = []
for i in range(60):
    status = fmu.do_step(current_t=i*60, step_size=60, new_step=True)
    y = float(fmu.get('y')[0])
    expected = 1-math.exp(-(i+1)*60/600.0)
    if status != 0 or not math.isfinite(y) or abs(y-expected) > 1e-4:
        raise RuntimeError('FMU failed analytical step-response check: %s %s %s' % (status,y,expected))
    rows.append({'time_s':(i+1)*60, 'y':y, 'analytical':expected, 'abs_error':abs(y-expected)})
fmu.terminate()
result = {'steps':len(rows), 'step_s':60, 'max_abs_error':max(r['abs_error'] for r in rows), 'rows':rows}
with open('runtime-smoke.json','w') as stream:
    json.dump(result, stream, indent=2)
print(json.dumps({k:result[k] for k in ('steps','step_s','max_abs_error')}))
