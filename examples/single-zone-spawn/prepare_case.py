"""Create explicit BOPTEST resources for the small custom case. No borrowed weather or site data."""
from pathlib import Path
import csv
import json
import math
import zipfile

ROOT=Path(__file__).resolve().parent
case=ROOT/'case'
resources=case/'Resources'
resources.mkdir(exist_ok=True)
config={'name':'single_zone_spawn_g36','area':15.24**2,'start_time':0,'warmup_period':0,'step':60}
kpis={'AirZoneTemperature[1]':['TZon_y'],'GasPower':['PGas_y'],'ElectricPower':['PEle_y']}
days={'peak_heat_day':15,'peak_cool_day':196,'typical_heat_day':45,'typical_cool_day':196,'mix_day':100}
for name,value in [('config.json',config),('kpis.json',kpis),('days.json',days)]:
    (case/name).write_text(json.dumps(value,indent=2))
with (ROOT/'models/weather.epw').open() as stream:
    lines=list(csv.reader(stream))[8:]
if len(lines)!=8760:
    raise RuntimeError('Expected a non-leap 8760-hour EPW')
header=['time','TDryBul','TDewPoi','relHum','pAtm','HGloHor','HDirNor','HDifHor','winSpe','winDir',
    'LowerSetp[1]','UpperSetp[1]','UpperCO2[1]','Occupancy[1]',
    'PriceElectricPowerConstant','PriceElectricPowerDynamic','PriceElectricPowerHighlyDynamic','PriceGasPower',
    'EmissionsElectricPower','EmissionsGasPower']
with (resources/'data.csv').open('w',newline='') as stream:
    writer=csv.writer(stream);writer.writerow(header)
    for i in range(8761):
        r=lines[min(i,8759)]
        writer.writerow([i*3600,float(r[6])+273.15,float(r[7])+273.15,float(r[8])/100,float(r[9]),
            float(r[13]),float(r[14]),float(r[15]),float(r[21]),math.radians(float(r[20])),
            293.15,299.15,1000,0,0.15,0.15,0.15,0.05,0.4,0.2])
if (case/'wrapped.fmu').exists():
    replacement=case/'wrapped.packaging.tmp'
    replaced={'resources/config.json','resources/kpis.json','resources/days.json','resources/data.csv'}
    with zipfile.ZipFile(case/'wrapped.fmu') as original, zipfile.ZipFile(replacement,'w',zipfile.ZIP_DEFLATED) as archive:
        for item in original.infolist():
            if item.filename not in replaced:
                archive.writestr(item,original.read(item))
        for name in ('config.json','kpis.json','days.json'):
            archive.write(case/name,'resources/'+name)
        archive.write(resources/'data.csv','resources/data.csv')
    replacement.replace(case/'wrapped.fmu')
    print('Packaged BOPTEST resources into newly compiled FMU')
else:
    print('Resources ready; run again once compilation succeeds')
