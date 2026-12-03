block ThermostatHysteresis
  parameter Real deadband(unit="K", min=0.1, max=4)=1.0
    "Total hysteresis band; on/off thresholds are half a band from each setpoint";
  input Real TZone(unit="K");
  input Real THeaSet(unit="K");
  input Real TCooSet(unit="K");
  output Real yHea(unit="1");
  output Real yCoo(unit="1");
  discrete Boolean heaCall(start=false, fixed=false);
  discrete Boolean cooCall(start=false, fixed=false);
equation
  when {initial(), TZone < THeaSet - deadband/2, TZone > THeaSet + deadband/2} then
    heaCall = TZone < THeaSet - deadband/2;
  end when;
  when {initial(), TZone > TCooSet + deadband/2, TZone < TCooSet - deadband/2} then
    cooCall = TZone > TCooSet + deadband/2;
  end when;
  // Invalid/overlapping latch states fail off rather than energizing both coils.
  yHea = if heaCall and not cooCall then 1 else 0;
  yCoo = if cooCall and not heaCall then 1 else 0;
end ThermostatHysteresis;
