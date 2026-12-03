model ThermostatHysteresisCheck
  ThermostatHysteresis thermostat(deadband=1.0);
  output Real TZone(unit="K");
  output Real yHea(unit="1") = thermostat.yHea;
  output Real yCoo(unit="1") = thermostat.yCoo;
equation
  // Deliberate steps exercise heating/cooling on thresholds, hold bands, off
  // thresholds, and the no-simultaneous-output invariant in the Modelica block.
  TZone = if time < 10 then 293.15
    else if time < 20 then 292.4
    else if time < 30 then 292.8
    else if time < 40 then 293.7
    else if time < 50 then 299.7
    else if time < 60 then 299.3
    else 298.3;
  thermostat.TZone = TZone;
  thermostat.THeaSet = 293.15;
  thermostat.TCooSet = 299.15;
  when sample(11, 1000) then
    assert(yHea > 0.5 and yCoo < 0.5, "heating turns on below the lower threshold");
  end when;
  when sample(21, 1000) then
    assert(yHea > 0.5 and yCoo < 0.5, "heating remains on inside its hysteresis band");
  end when;
  when sample(31, 1000) then
    assert(yHea < 0.5 and yCoo < 0.5, "heating turns off above the upper threshold");
  end when;
  when sample(41, 1000) then
    assert(yCoo > 0.5 and yHea < 0.5, "cooling turns on above the upper threshold");
  end when;
  when sample(51, 1000) then
    assert(yCoo > 0.5 and yHea < 0.5, "cooling remains on inside its hysteresis band");
  end when;
  when sample(61, 1000) then
    assert(yCoo < 0.5 and yHea < 0.5, "cooling turns off below the lower threshold");
  end when;
end ThermostatHysteresisCheck;
