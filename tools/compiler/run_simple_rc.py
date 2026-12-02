"""Test newly compiled upstream model with modern PyFMI, not compiler-bundled runtime."""
import json
import math
import os
from pyfmi import load_fmu

os.chdir('/audit/simple-rc')
rows = {}
for label, heat in [('off',0),('heated',3000)]:
    fmu = load_fmu('wrapped.fmu')
    fmu.initialize(start_time=0, stop_time=4200)
    fmu.set('oveAct_u', heat)
    fmu.set('oveAct_activate', True)
    values=[]
    for i in range(60):
        status = fmu.do_step(current_t=i*60,step_size=60,new_step=True)
        value = {'time_s':(i+1)*60, 'temperature_k':float(fmu.get('TZone_y')[0]), 'power_w':float(fmu.get('PHeat_y')[0])}
        if status != 0 or not all(math.isfinite(v) for v in value.values()):
            raise RuntimeError('invalid model step')
        if abs(value['power_w']-heat/0.99)>1e-5:
            raise RuntimeError('override did not reach physical heat-flow/power path')
        values.append(value)
    fmu.set('oveAct_activate',False)
    for i in range(60,70):
        status=fmu.do_step(current_t=i*60,step_size=60,new_step=True)
        if status != 0:
            raise RuntimeError('release step failed')
    released_power=float(fmu.get('PHeat_y')[0])
    if label=='heated' and abs(released_power)>1e-5:
        raise RuntimeError('model controller did not resume after release')
    rows[label]={'rows':values,'released_power_w':released_power}
    fmu.terminate()
    del fmu

expected=3000*0.01*(1-math.exp(-3600/(1e6*0.01)))
actual=rows['heated']['rows'][-1]['temperature_k']-rows['off']['rows'][-1]['temperature_k']
if abs(actual-expected)>0.005:
    raise RuntimeError('thermal response disagrees with independent RC solution: %s versus %s'%(actual,expected))
result={'step_s':60,'steps_per_case':60,'release_steps_per_case':10,
        'expected_temperature_difference_k':expected,'observed_temperature_difference_k':actual,
        'abs_error_k':abs(actual-expected),'cases':rows,
        'qualification':'upstream RC compiler/export/runtime smoke only; not ACME, VAV, Spawn or dashboard acceptance'}
with open('runtime.json','w') as stream:
    json.dump(result,stream,indent=2)
print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
