model WrappedSingleZone
  parameter Boolean useCDL = true "Use ASHRAE G36 control loops; false selects the simple thermostat baseline";
  input Real oveHea_u(unit="K", min=283.15, max=303.15)=293.15 "Heating setpoint";
  input Boolean oveHea_activate=false "Activate heating setpoint override";
  input Real oveCoo_u(unit="K", min=288.15, max=308.15)=299.15 "Cooling setpoint";
  input Boolean oveCoo_activate=false "Activate cooling setpoint override";
  input Real oveHeaCmd_u(unit="1", min=0, max=1)=0 "Normalized heating request";
  input Real oveCooCmd_u(unit="1", min=0, max=1)=0 "Normalized cooling request";
  input Boolean oveHeaCmd_activate=false "External heating request active";
  input Boolean oveCooCmd_activate=false "External cooling request active";

  output Real TZon_y(unit="K")=plant.TZon.y;
  output Real PGas_y(unit="W")=plant.PGas.y;
  output Real PEle_y(unit="W")=plant.PEle.y;
  output Real yHea_y(unit="1")=plant.yHeaRef.y;
  output Real yCoo_y(unit="1")=plant.yCooRef.y;
  output Real yHeaApplied_y(unit="1")=plant.yHeaApplied.y;
  output Real yCooApplied_y(unit="1")=plant.yCooApplied.y;
  output Real EGas_y(unit="J")=plant.EGas;
  output Real EElec_y(unit="J")=plant.EElec;
  output Real oveHea_y(unit="K")=plant.oveHea.y;
  output Real oveCoo_y(unit="K")=plant.oveCoo.y;
  output Real oveHeaCmd_y(unit="1")=plant.oveHeaCmd.y;
  output Real oveCooCmd_y(unit="1")=plant.oveCooCmd.y;
  output Real THeaApplied_y(unit="K")=plant.oveHea.y;
  output Real TCooApplied_y(unit="K")=plant.oveCoo.y;

  SingleZoneLab plant(
    useCDL=useCDL,
    oveHea(uExt(y=oveHea_u), activate(y=oveHea_activate)),
    oveCoo(uExt(y=oveCoo_u), activate(y=oveCoo_activate)),
    oveHeaCmd(uExt(y=oveHeaCmd_u), activate(y=oveHeaCmd_activate)),
    oveCooCmd(uExt(y=oveCooCmd_u), activate(y=oveCooCmd_activate)));
end WrappedSingleZone;
