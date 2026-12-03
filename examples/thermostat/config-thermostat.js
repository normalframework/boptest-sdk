// Fixed local example target; never supplied by untrusted query parameters.
window.BOPTEST_TESTCASE = {
  testcase: "single_zone_spawn_thermostat",
  label: "SINGLE-ZONE THERMOSTAT",
  controllerIdentity: "ThermostatHysteresis, 1 K total hysteresis band (configured variant)",
  controllerShortLabel: "Hysteresis",
  points: {
    zoneTemperature: "TZon_y",
    zoneTemperatureUnit: "K",
    heatingSetpoint: "oveHea_u",
    heatingActivation: "oveHea_activate",
    heatingSetpointUnit: "K",
    heatingAppliedSetpoint: "THeaApplied_y",
    heatingAppliedSetpointUnit: "K",
    coolingSetpoint: "oveCoo_u",
    coolingActivation: "oveCoo_activate",
    coolingSetpointUnit: "K",
    coolingAppliedSetpoint: "TCooApplied_y",
    coolingAppliedSetpointUnit: "K",
    deadbandK: 6.0,
    heatingPower: "yHeaApplied_y",
    heatingFeedbackExpectedUnit: "1",
    heatingActiveAbove: 0.001,
    coolingPower: "yCooApplied_y",
    coolingFeedbackExpectedUnit: "1",
    coolingActiveAbove: 0.001,
    internalHeatingRequest: "yHea_y",
    internalHeatingRequestUnit: "1",
    internalCoolingRequest: "yCoo_y",
    internalCoolingRequestUnit: "1"
  },
  echoToleranceK: 0.01,
  queueTimeoutMs: 180000
};
