model SingleZoneLab
  parameter Boolean useCDL = true "Use ASHRAE G36 control loops; false selects the simple thermostat baseline";
  parameter Real thermostatDeadband(unit="K", min=0.1, max=4)=1.0
    "Total thermostat hysteresis band; each on/off threshold is half this value from the setpoint";
  package Medium = Buildings.Media.Air;

  inner Buildings.ThermalZones.EnergyPlus_9_6_0.Building building(
    idfName="/audit/models/envelope-9.6.idf",
    epwName="/audit/models/weather.epw",
    weaName="/audit/models/weather.mos",
    computeWetBulbTemperature=false);
  Buildings.ThermalZones.EnergyPlus_9_6_0.ThermalZone zone(
    redeclare package Medium = Medium,
    zoneName="ZONE ONE",
    nPorts=0);
  Buildings.Controls.OBC.ASHRAE.G36.ThermalZones.ControlLoops referenceController;

  Buildings.Utilities.IO.SignalExchange.Overwrite oveHea(
    u(unit="K", min=283.15, max=303.15),
    description="Heating setpoint");
  Buildings.Utilities.IO.SignalExchange.Overwrite oveCoo(
    u(unit="K", min=288.15, max=308.15),
    description="Cooling setpoint");
  Buildings.Utilities.IO.SignalExchange.Overwrite oveHeaCmd(
    u(unit="1", min=0, max=1),
    description="Normalized heating request; defaults to selected internal controller");
  Buildings.Utilities.IO.SignalExchange.Overwrite oveCooCmd(
    u(unit="1", min=0, max=1),
    description="Normalized cooling request; defaults to selected internal controller");

  Buildings.Utilities.IO.SignalExchange.Read TZon(
    y(unit="K"),
    KPIs=Buildings.Utilities.IO.SignalExchange.SignalTypes.SignalsForKPIs.AirZoneTemperature,
    description="EnergyPlus zone air temperature");
  Buildings.Utilities.IO.SignalExchange.Read PGas(
    y(unit="W"),
    KPIs=Buildings.Utilities.IO.SignalExchange.SignalTypes.SignalsForKPIs.GasPower,
    description="Ideal gas heating input, efficiency 0.8");
  Buildings.Utilities.IO.SignalExchange.Read PEle(
    y(unit="W"),
    KPIs=Buildings.Utilities.IO.SignalExchange.SignalTypes.SignalsForKPIs.ElectricPower,
    description="Ideal DX cooling input COP 3 plus 300 W active fan");
  Buildings.Utilities.IO.SignalExchange.Read yHeaRef(y(unit="1"), description="Selected internal controller heating request");
  Buildings.Utilities.IO.SignalExchange.Read yCooRef(y(unit="1"), description="Selected internal controller cooling request");
  Buildings.Utilities.IO.SignalExchange.Read yHeaApplied(y(unit="1"), description="Applied normalized heating request");
  Buildings.Utilities.IO.SignalExchange.Read yCooApplied(y(unit="1"), description="Applied normalized cooling request");

  ThermostatHysteresis thermostat(deadband=thermostatDeadband);
  Modelica.Blocks.Continuous.Integrator gasEnergy;
  Modelica.Blocks.Continuous.Integrator electricEnergy;
  output Real EGas(unit="J") = gasEnergy.y;
  output Real EElec(unit="J") = electricEnergy.y;
  Real QHea(unit="W");
  Real QCoo(unit="W");
  Real yHeaInternal(unit="1");
  Real yCooInternal(unit="1");
equation
  oveHea.u = 293.15;
  oveCoo.u = 299.15;
  referenceController.TZon = zone.TAir;
  referenceController.THeaSet = oveHea.y;
  referenceController.TCooSet = oveCoo.y;
  thermostat.TZone = zone.TAir;
  thermostat.THeaSet = oveHea.y;
  thermostat.TCooSet = oveCoo.y;

  // Exactly one internal source owns the default requests. The G36 block may
  // calculate in baseline mode, but its outputs are not connected to actuators.
  yHeaInternal = if useCDL then referenceController.yHea else thermostat.yHea;
  yCooInternal = if useCDL then referenceController.yCoo else thermostat.yCoo;

  // Either external activation owns the combined supervisory layer. The
  // unactivated channel is held at zero instead of falling back to the
  // selected internal controller. Both inactive returns both channels to it.
  oveHeaCmd.u = if oveHeaCmd.activate.y or oveCooCmd.activate.y then 0 else yHeaInternal;
  oveCooCmd.u = if oveHeaCmd.activate.y or oveCooCmd.activate.y then 0 else yCooInternal;
  QHea = 15000*oveHeaCmd.y;
  QCoo = 20000*oveCooCmd.y;
  zone.qGai_flow = {0, (QHea - QCoo)/zone.AFlo, 0};

  TZon.u = zone.TAir;
  PGas.u = QHea/0.8;
  PEle.u = QCoo/3 + (if oveHeaCmd.y + oveCooCmd.y > 0.01 then 300 else 0);
  yHeaRef.u = yHeaInternal;
  yCooRef.u = yCooInternal;
  yHeaApplied.u = oveHeaCmd.y;
  yCooApplied.u = oveCooCmd.y;
  gasEnergy.u = PGas.y;
  electricEnergy.u = PEle.y;
end SingleZoneLab;
